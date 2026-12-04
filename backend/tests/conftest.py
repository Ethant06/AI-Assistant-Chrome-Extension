"""
Shared test setup.

Environment variables are set before anything from `app` is imported, so the
tests never read backend/.env: they can't reach a real database or spend
OpenAI credits by accident.

Tests that need PostgreSQL use the `client` fixture. It runs the real Alembic
migrations against TEST_DATABASE_URL (a pgvector Postgres), and every test
starts from empty tables. Without a reachable database those tests are
skipped locally and fail in CI.

Every test talks to a fake OpenAI client (see FakeOpenAI below).
"""

import hashlib
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

TEST_DATABASE_URL = os.environ.get(
  "TEST_DATABASE_URL",
  "postgresql+psycopg2://postgres:postgres@localhost:5432/pagepilot_test",
)

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["AUTH_SECRET_KEY"] = "test-secret-key-for-ci-only-0123456789abcdef"
os.environ["AUTH_ALGORITHM"] = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "30"
os.environ["OPENAI_API_KEY"] = "sk-test-not-a-real-key"
os.environ["ENVIRONMENT"] = "test"

BACKEND_DIR = Path(__file__).resolve().parent.parent
EMBEDDING_DIM = 1536


# ---------------------------------------------------------------------------
# Fake OpenAI
# ---------------------------------------------------------------------------

def fake_embedding(text: str) -> list[float]:
  """
  Deterministic bag-of-words vector: each word adds 1.0 to one hashed slot.

  Texts that share words point in similar directions, so cosine-distance
  ranking in pgvector behaves like it would with real embeddings.
  """
  vector = [0.0] * EMBEDDING_DIM
  for word in re.findall(r"[a-z0-9]+", text.lower()):
    slot = int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBEDDING_DIM
    vector[slot] += 1.0
  if not any(vector):
    vector[0] = 1.0
  return vector


class FakeEmbeddings:
  def __init__(self):
    self.calls: list[list[str]] = []

  def create(self, input, model):
    texts = [input] if isinstance(input, str) else list(input)
    self.calls.append(texts)
    return SimpleNamespace(
      data=[SimpleNamespace(embedding=fake_embedding(t)) for t in texts]
    )


class FakeCompletions:
  def __init__(self):
    self.calls: list[dict] = []
    self.reply = "Volcanoes erupt when pressure from magma builds up."

  def create(self, model, messages, stream=False, **kwargs):
    self.calls.append({"model": model, "messages": messages, "stream": stream})
    tokens = re.findall(r"\S+\s*", self.reply)
    return iter(
      SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=t))])
      for t in tokens
    )


class FakeOpenAI:
  def __init__(self):
    self.embeddings = FakeEmbeddings()
    self.chat = SimpleNamespace(completions=FakeCompletions())


@pytest.fixture(autouse=True)
def fake_openai(monkeypatch):
  """Replaces the OpenAI client in both services for every test."""
  import app.services.chat as chat_service
  import app.services.ingestion as ingestion_service

  fake = FakeOpenAI()
  monkeypatch.setattr(chat_service, "client", fake)
  monkeypatch.setattr(ingestion_service, "client", fake)
  return fake


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def _alembic_config():
  from alembic.config import Config

  return Config(str(BACKEND_DIR / "alembic.ini"))


@pytest.fixture(scope="session")
def migrated_db():
  """Creates the test database if needed and migrates it to head once."""
  from alembic import command
  from sqlalchemy import create_engine, text
  from sqlalchemy.engine import make_url
  from sqlalchemy.exc import OperationalError

  url = make_url(TEST_DATABASE_URL)
  admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
  try:
    with admin.connect() as conn:
      exists = conn.execute(
        text("SELECT 1 FROM pg_database WHERE datname = :name"),
        {"name": url.database},
      ).scalar()
      if not exists:
        conn.execute(text(f'CREATE DATABASE "{url.database}"'))
  except OperationalError as exc:
    if os.environ.get("CI"):
      raise
    pytest.skip(
      f"PostgreSQL not reachable at {url.render_as_string(hide_password=True)} "
      f"({exc.orig}). Start one with: docker run -d -p 5432:5432 "
      "-e POSTGRES_PASSWORD=postgres pgvector/pgvector:pg16"
    )
  finally:
    admin.dispose()

  command.upgrade(_alembic_config(), "head")
  yield


@pytest.fixture
def alembic_config():
  return _alembic_config()


@pytest.fixture
def clean_db(migrated_db):
  """Empties every table before the test."""
  from sqlalchemy import text

  from app.database import engine

  with engine.begin() as conn:
    conn.execute(text(
      "TRUNCATE message_sources, messages, conversations, document_chunks, "
      "documents, users RESTART IDENTITY CASCADE"
    ))
  yield


@pytest.fixture
def client(clean_db):
  from fastapi.testclient import TestClient

  from app.main import app

  with TestClient(app) as test_client:
    yield test_client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PASSWORD = "correct-horse-battery-staple"


def register(client, email: str, password: str = PASSWORD):
  return client.post("/auth/register", json={"email": email, "password": password})


def bearer_headers(client, email: str, password: str = PASSWORD) -> dict:
  """Registers a user and logs in the way the Chrome extension does."""
  register(client, email, password)
  response = client.post("/auth/login/token", json={"username": email, "password": password})
  assert response.status_code == 200, response.text
  return {"Authorization": f"Bearer {response.json()['access_token']}"}


VOLCANO_TEXT = (
  "Volcanoes erupt when magma rises through the crust and pressure builds up. "
  "Magma that reaches the surface is called lava, and eruptions can release ash and gas. "
) * 15

BREAD_TEXT = (
  "Baking bread needs flour, water, yeast and salt kneaded into a dough. "
  "The dough rises as yeast ferments sugars, then it is shaped and baked in an oven. "
) * 15
