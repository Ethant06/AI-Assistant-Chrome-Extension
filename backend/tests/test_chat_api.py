"""API tests for RAG chat, saved conversations, and instant page chat."""

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models.tables import Document
from app.routers.chat import MAX_INSTANT_CHARS
from tests.conftest import BREAD_TEXT, VOLCANO_TEXT, bearer_headers


def save(client, headers, title, content):
  response = client.post("/documents/", json={"title": title, "raw_content": content}, headers=headers)
  assert response.status_code == 200, response.text
  return response.json()["id"]


def test_chat_streams_answer_and_saves_conversation(client, fake_openai):
  headers = bearer_headers(client, "ada@example.com")
  volcano_id = save(client, headers, "Volcanoes", VOLCANO_TEXT)
  save(client, headers, "Bread", BREAD_TEXT)

  response = client.post("/chat/", json={"question": "Why do volcanoes erupt magma?"}, headers=headers)

  assert response.status_code == 200
  assert response.text == fake_openai.chat.completions.reply
  conversation_id = int(response.headers["x-conversation-id"])

  # pgvector ranked the volcano chunk as the closest match.
  system_prompt = fake_openai.chat.completions.calls[0]["messages"][0]["content"]
  source_1 = system_prompt.split("[Source 1]:")[1].split("[Source 2]")[0]
  assert "magma" in source_1

  conversation = client.get(f"/chat/conversations/{conversation_id}", headers=headers).json()
  assert conversation["title"] == "Why do volcanoes erupt magma?"
  user_msg, assistant_msg = conversation["messages"]
  assert user_msg["role"] == "user" and user_msg["sources"] == []
  assert assistant_msg["content"] == fake_openai.chat.completions.reply
  cited = [s["document_id"] for s in assistant_msg["sources"]]
  assert volcano_id in cited
  assert len(cited) == len(set(cited)), "each document is cited once"


def test_follow_up_question_continues_conversation(client):
  headers = bearer_headers(client, "ada@example.com")
  save(client, headers, "Volcanoes", VOLCANO_TEXT)

  first = client.post("/chat/", json={"question": "What is lava?"}, headers=headers)
  conversation_id = int(first.headers["x-conversation-id"])
  second = client.post(
    "/chat/",
    json={"question": "What about ash?", "conversation_id": conversation_id},
    headers=headers,
  )

  assert int(second.headers["x-conversation-id"]) == conversation_id
  messages = client.get(f"/chat/conversations/{conversation_id}", headers=headers).json()["messages"]
  assert len(messages) == 4


def test_chat_without_documents_does_not_call_llm(client, fake_openai):
  headers = bearer_headers(client, "ada@example.com")
  response = client.post("/chat/", json={"question": "What is lava?"}, headers=headers)

  assert "don't have enough information" in response.text
  assert fake_openai.chat.completions.calls == []
  conversation_id = response.headers["x-conversation-id"]
  messages = client.get(f"/chat/conversations/{conversation_id}", headers=headers).json()["messages"]
  assert messages[1]["sources"] == []


def test_chat_never_retrieves_another_users_documents(client, fake_openai):
  owner = bearer_headers(client, "owner@example.com")
  save(client, owner, "Volcanoes", VOLCANO_TEXT)
  other = bearer_headers(client, "other@example.com")

  response = client.post("/chat/", json={"question": "Why do volcanoes erupt?"}, headers=other)

  assert "don't have enough information" in response.text
  assert fake_openai.chat.completions.calls == []


def test_conversation_survives_deleting_its_source_document(client):
  # Regression: a citation whose chunk was deleted used to cause a 500.
  headers = bearer_headers(client, "ada@example.com")
  doc_id = save(client, headers, "Volcanoes", VOLCANO_TEXT)
  conversation_id = client.post("/chat/", json={"question": "What is lava?"}, headers=headers).headers[
    "x-conversation-id"
  ]

  client.delete(f"/documents/{doc_id}", headers=headers)
  response = client.get(f"/chat/conversations/{conversation_id}", headers=headers)

  assert response.status_code == 200
  assert response.json()["messages"][1]["sources"] == []


def test_list_and_delete_conversations(client):
  headers = bearer_headers(client, "ada@example.com")
  for question in ("First?", "Second?"):
    client.post("/chat/", json={"question": question}, headers=headers)

  listing = client.get("/chat/conversations/", headers=headers).json()
  assert listing["total"] == 2
  assert [c["title"] for c in listing["conversations"]] == ["Second?", "First?"]

  conversation_id = listing["conversations"][0]["id"]
  assert client.delete(f"/chat/conversations/{conversation_id}", headers=headers).status_code == 204
  assert client.get(f"/chat/conversations/{conversation_id}", headers=headers).status_code == 404
  assert client.get("/chat/conversations/", headers=headers).json()["total"] == 1


def test_conversations_are_private(client):
  owner = bearer_headers(client, "owner@example.com")
  intruder = bearer_headers(client, "intruder@example.com")
  conversation_id = client.post("/chat/", json={"question": "Secret?"}, headers=owner).headers[
    "x-conversation-id"
  ]

  assert client.get(f"/chat/conversations/{conversation_id}", headers=intruder).status_code == 404
  assert client.delete(f"/chat/conversations/{conversation_id}", headers=intruder).status_code == 404
  assert client.get("/chat/conversations/", headers=intruder).json()["total"] == 0


def test_long_question_title_is_truncated(client):
  headers = bearer_headers(client, "ada@example.com")
  question = "why " * 60
  conversation_id = client.post("/chat/", json={"question": question}, headers=headers).headers[
    "x-conversation-id"
  ]
  title = client.get(f"/chat/conversations/{conversation_id}", headers=headers).json()["title"]
  assert title == question[:100] + "..."


# --- Instant page chat (Chrome extension "Ask now") ---------------------------

def test_instant_chat_answers_without_saving(client, fake_openai):
  headers = bearer_headers(client, "ada@example.com")
  response = client.post(
    "/chat/instant",
    json={
      "question": "How does dough rise?",
      "page_content": BREAD_TEXT,
      "page_title": "Bread 101",
      "page_url": "https://example.com/bread",
    },
    headers=headers,
  )

  assert response.status_code == 200
  assert response.text == fake_openai.chat.completions.reply
  assert 'the page "Bread 101"' in fake_openai.chat.completions.calls[0]["messages"][0]["content"]
  with SessionLocal() as db:
    assert db.scalar(select(func.count()).select_from(Document)) == 0
  assert client.get("/chat/conversations/", headers=headers).json()["total"] == 0


def test_instant_chat_rejects_tiny_page(client):
  headers = bearer_headers(client, "ada@example.com")
  response = client.post("/chat/instant", json={"question": "?", "page_content": "too short"}, headers=headers)
  assert response.status_code == 400


def test_instant_chat_rejects_huge_page(client):
  headers = bearer_headers(client, "ada@example.com")
  response = client.post(
    "/chat/instant",
    json={"question": "?", "page_content": "a" * (MAX_INSTANT_CHARS + 1)},
    headers=headers,
  )
  assert response.status_code == 413


def test_instant_chat_requires_login(client):
  response = client.post("/chat/instant", json={"question": "?", "page_content": BREAD_TEXT})
  assert response.status_code == 401
