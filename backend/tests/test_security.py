"""Unit tests for password hashing and JWT creation."""

from datetime import datetime, timezone

import jwt

from app.config import ALGORITHM, EXPIRE_MIN, SECRET_KEY
from app.routers.auth import create_access_token, hash_password, verify_password


def test_password_hash_round_trip():
  hashed = hash_password("s3cret-pass")
  assert hashed != "s3cret-pass"
  assert hashed.startswith("$argon2")
  assert verify_password("s3cret-pass", hashed)
  assert not verify_password("wrong-pass", hashed)


def test_same_password_hashes_differently():
  assert hash_password("same") != hash_password("same")


def test_access_token_claims():
  token = create_access_token("ada@example.com", 7)
  payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

  assert payload["sub"] == "ada@example.com"
  assert payload["id"] == 7
  minutes_left = (payload["exp"] - datetime.now(timezone.utc).timestamp()) / 60
  assert EXPIRE_MIN - 1 < minutes_left <= EXPIRE_MIN
