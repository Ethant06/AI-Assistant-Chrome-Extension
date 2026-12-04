"""API tests for the document library and the ingestion pipeline."""

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models.tables import DocumentChunk
from tests.conftest import VOLCANO_TEXT, bearer_headers


def create_document(client, headers, title="Volcanoes", content=VOLCANO_TEXT, url=None):
  response = client.post(
    "/documents/",
    json={"title": title, "raw_content": content, "source_url": url},
    headers=headers,
  )
  assert response.status_code == 200, response.text
  return response.json()


def test_create_returns_processing_then_ingests(client):
  headers = bearer_headers(client, "ada@example.com")
  created = create_document(client, headers, url="https://example.com/volcanoes")

  assert created["status"] == "processing"
  assert created["word_count"] == len(VOLCANO_TEXT.split())
  assert created["excerpt"] == VOLCANO_TEXT.strip()[:200]
  assert "raw_content" not in created

  # TestClient runs background tasks before returning, so ingestion is done.
  document = client.get(f"/documents/{created['id']}", headers=headers).json()
  assert document["status"] == "ready"
  assert document["chunk_count"] > 1

  with SessionLocal() as db:
    stored = db.scalar(
      select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == created["id"])
    )
    embedding = db.scalars(select(DocumentChunk.embedding).limit(1)).first()
  assert stored == document["chunk_count"]
  assert len(embedding) == 1536


def test_blank_document_is_marked_failed(client):
  headers = bearer_headers(client, "ada@example.com")
  created = create_document(client, headers, content="   ")
  document = client.get(f"/documents/{created['id']}", headers=headers).json()
  assert document["status"] == "failed"
  assert document["chunk_count"] == 0


def test_embedding_outage_marks_document_failed(client, fake_openai):
  def broken(**kwargs):
    raise RuntimeError("OpenAI is down")

  fake_openai.embeddings.create = broken
  headers = bearer_headers(client, "ada@example.com")
  created = create_document(client, headers)
  assert client.get(f"/documents/{created['id']}", headers=headers).json()["status"] == "failed"


def test_list_is_paginated_newest_first(client):
  headers = bearer_headers(client, "ada@example.com")
  for i in range(3):
    create_document(client, headers, title=f"Doc {i}", content=f"Content number {i}.")

  page1 = client.get("/documents/?page=1&page_size=2", headers=headers).json()
  page2 = client.get("/documents/?page=2&page_size=2", headers=headers).json()

  assert page1["total"] == 3
  assert len(page1["documents"]) == 2
  assert len(page2["documents"]) == 1
  ids = [d["id"] for d in page1["documents"] + page2["documents"]]
  assert ids == sorted(ids, reverse=True)


def test_rename_document(client):
  headers = bearer_headers(client, "ada@example.com")
  created = create_document(client, headers)
  response = client.patch(f"/documents/{created['id']}", json={"title": "Renamed"}, headers=headers)
  assert response.status_code == 200
  assert response.json()["title"] == "Renamed"


def test_delete_document_removes_chunks(client):
  headers = bearer_headers(client, "ada@example.com")
  created = create_document(client, headers)

  assert client.delete(f"/documents/{created['id']}", headers=headers).status_code == 204
  assert client.get(f"/documents/{created['id']}", headers=headers).status_code == 404
  with SessionLocal() as db:
    assert db.scalar(select(func.count()).select_from(DocumentChunk)) == 0


def test_missing_document_is_404(client):
  headers = bearer_headers(client, "ada@example.com")
  assert client.get("/documents/999", headers=headers).status_code == 404
  assert client.patch("/documents/999", json={"title": "x"}, headers=headers).status_code == 404
  assert client.delete("/documents/999", headers=headers).status_code == 404


def test_users_cannot_touch_each_others_documents(client):
  owner = bearer_headers(client, "owner@example.com")
  intruder = bearer_headers(client, "intruder@example.com")
  doc_id = create_document(client, owner)["id"]

  assert client.get(f"/documents/{doc_id}", headers=intruder).status_code == 404
  assert client.patch(f"/documents/{doc_id}", json={"title": "pwned"}, headers=intruder).status_code == 404
  assert client.delete(f"/documents/{doc_id}", headers=intruder).status_code == 404
  assert client.get("/documents/", headers=intruder).json()["total"] == 0

  assert client.get(f"/documents/{doc_id}", headers=owner).json()["title"] == "Volcanoes"
