"""Unit tests for the ingestion chunker and batched embedding."""

from app.services.ingestion import EMBED_BATCH_SIZE, chunk_text, embed_texts


def test_empty_and_whitespace_text_produce_no_chunks():
  assert chunk_text("") == []
  assert chunk_text("   \n\t  ") == []


def test_short_text_is_one_chunk():
  assert chunk_text("A short note.") == ["A short note."]


def test_chunks_respect_size_limit():
  text = "This is a sentence about something. " * 200
  chunks = chunk_text(text, chunk_size=300, overlap=50)
  assert len(chunks) > 1
  assert all(len(chunk) <= 300 for chunk in chunks)


def test_chunks_split_on_sentence_boundaries():
  text = "Sentence number one is here. " * 100
  for chunk in chunk_text(text, chunk_size=200, overlap=30)[:-1]:
    assert chunk.endswith(".")


def test_consecutive_chunks_overlap():
  text = " ".join(f"word{i}" for i in range(500))
  chunks = chunk_text(text, chunk_size=200, overlap=50)
  for first, second in zip(chunks, chunks[1:]):
    tail_words = first.split()[-3:]
    assert " ".join(tail_words) in second


def test_every_word_is_kept():
  words = [f"token{i}" for i in range(400)]
  chunks = chunk_text(" ".join(words), chunk_size=150, overlap=20)
  joined = " ".join(chunks)
  assert all(word in joined for word in words)


def test_text_without_whitespace_terminates():
  # Regression: a boundary at the current start used to loop forever.
  text = "x" * 5000
  chunks = chunk_text(text, chunk_size=1000, overlap=150)
  assert chunks
  assert all(len(chunk) <= 1000 for chunk in chunks)


def test_overlap_larger_than_progress_still_terminates():
  text = ". " + "a" * 3000
  assert chunk_text(text, chunk_size=100, overlap=99)


def test_embed_texts_batches_requests(fake_openai):
  texts = [f"chunk {i}" for i in range(EMBED_BATCH_SIZE * 2 + 2)]
  vectors = embed_texts(texts)

  assert len(vectors) == len(texts)
  assert [len(batch) for batch in fake_openai.embeddings.calls] == [
    EMBED_BATCH_SIZE,
    EMBED_BATCH_SIZE,
    2,
  ]


def test_embed_texts_with_nothing_makes_no_calls(fake_openai):
  assert embed_texts([]) == []
  assert fake_openai.embeddings.calls == []
