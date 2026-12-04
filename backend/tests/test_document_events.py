"""Unit tests for the in-process pub/sub behind the Library's live updates."""

import asyncio

from app.services.document_events import publish_document_event, subscribe, unsubscribe


def test_subscriber_receives_event():
  async def scenario():
    queue = subscribe(1)
    try:
      publish_document_event(1, "deleted", document_id=42)
      return await asyncio.wait_for(queue.get(), timeout=1)
    finally:
      unsubscribe(1, queue)

  assert asyncio.run(scenario()) == {"type": "deleted", "id": 42, "document": None}


def test_event_published_from_worker_thread_is_delivered():
  # Ingestion runs in a thread and publishes from there.
  async def scenario():
    queue = subscribe(2)
    try:
      await asyncio.to_thread(publish_document_event, 2, "deleted", None, 9)
      return await asyncio.wait_for(queue.get(), timeout=1)
    finally:
      unsubscribe(2, queue)

  assert asyncio.run(scenario())["id"] == 9


def test_events_are_scoped_to_their_user():
  async def scenario():
    other_user = subscribe(3)
    try:
      publish_document_event(4, "deleted", document_id=1)
      await asyncio.sleep(0.05)
      return other_user.empty()
    finally:
      unsubscribe(3, other_user)

  assert asyncio.run(scenario())


def test_unsubscribed_queue_gets_nothing():
  async def scenario():
    queue = subscribe(5)
    unsubscribe(5, queue)
    publish_document_event(5, "deleted", document_id=1)
    await asyncio.sleep(0.05)
    return queue.empty()

  assert asyncio.run(scenario())
