"""API tests for registration, both login flows, and token checks."""

from datetime import datetime, timedelta, timezone

import jwt

from app.config import ALGORITHM, SECRET_KEY
from tests.conftest import PASSWORD, bearer_headers, register


def test_health(client):
  assert client.get("/health").json() == {"status": "ok"}


def test_register_returns_user_without_password(client):
  response = register(client, "ada@example.com")
  assert response.status_code == 201
  body = response.json()
  assert body["email"] == "ada@example.com"
  assert set(body) == {"id", "email"}


def test_register_rejects_duplicate_email(client):
  register(client, "ada@example.com")
  response = register(client, "ada@example.com")
  assert response.status_code == 400
  assert response.json()["detail"] == "Email already registered"


def test_register_rejects_invalid_email(client):
  assert register(client, "not-an-email").status_code == 422


def test_cookie_login_flow(client):
  """Web app: httpOnly cookie in, /auth/me works, logout clears it."""
  register(client, "ada@example.com")
  response = client.post("/auth/login", json={"username": "ada@example.com", "password": PASSWORD})

  assert response.status_code == 200
  assert "access_token" not in response.json()
  set_cookie = response.headers["set-cookie"].lower()
  assert "access_token=" in set_cookie
  assert "httponly" in set_cookie
  assert "samesite=lax" in set_cookie

  assert client.get("/auth/me").json()["email"] == "ada@example.com"

  client.post("/auth/logout")
  assert client.get("/auth/me").status_code == 401


def test_bearer_login_flow(client):
  """Chrome extension: token in the body, sent back as a Bearer header."""
  headers = bearer_headers(client, "ada@example.com")
  assert client.get("/auth/me", headers=headers).json()["email"] == "ada@example.com"


def test_wrong_password_is_rejected(client):
  register(client, "ada@example.com")
  for path in ("/auth/login", "/auth/login/token"):
    response = client.post(path, json={"username": "ada@example.com", "password": "nope"})
    assert response.status_code == 401


def test_unknown_user_is_rejected(client):
  response = client.post("/auth/login/token", json={"username": "ghost@example.com", "password": PASSWORD})
  assert response.status_code == 401


def test_protected_route_requires_token(client):
  assert client.get("/auth/me").status_code == 401
  assert client.get("/documents/").status_code == 401
  assert client.get("/chat/conversations/").status_code == 401


def test_tampered_token_is_rejected(client):
  headers = bearer_headers(client, "ada@example.com")
  forged = headers["Authorization"][:-4] + "abcd"
  assert client.get("/auth/me", headers={"Authorization": forged}).status_code == 401


def test_token_signed_with_other_key_is_rejected(client):
  register(client, "ada@example.com")
  token = jwt.encode({"sub": "ada@example.com", "id": 1}, "some-other-secret-key-0123456789abcdef", algorithm="HS256")
  assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_expired_token_is_rejected(client):
  register(client, "ada@example.com")
  expired = datetime.now(timezone.utc) - timedelta(minutes=1)
  token = jwt.encode({"sub": "ada@example.com", "id": 1, "exp": expired}, SECRET_KEY, algorithm=ALGORITHM)
  assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_token_for_deleted_user_is_rejected(client):
  token = jwt.encode({"sub": "gone@example.com", "id": 99}, SECRET_KEY, algorithm=ALGORITHM)
  response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
  assert response.status_code == 401
  assert response.json()["detail"] == "User not found"
