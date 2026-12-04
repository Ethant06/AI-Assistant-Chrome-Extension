"""Unit tests for the in-memory retrieval helpers used by instant chat."""

import math
from types import SimpleNamespace

import pytest

from app.services.chat import (
  build_context,
  cosine_similarity,
  generate_answer_from_context,
  generate_answer_stream,
  retrieve_from_text,
)
from tests.conftest import BREAD_TEXT, VOLCANO_TEXT


@pytest.mark.parametrize(
  ("a", "b", "expected"),
  [
    ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 1.0),
    ([1.0, 0.0], [0.0, 1.0], 0.0),
    ([1.0, 0.0], [-1.0, 0.0], -1.0),
    ([3.0, 4.0], [6.0, 8.0], 1.0),
  ],
)
def test_cosine_similarity(a, b, expected):
  assert math.isclose(cosine_similarity(a, b), expected, abs_tol=1e-9)


def test_cosine_similarity_with_zero_vector_is_zero():
  assert cosine_similarity([0.0, 0.0], [1.0, 2.0]) == 0.0


def test_build_context_numbers_sources_in_rank_order():
  chunks = [SimpleNamespace(chunk_text="first"), SimpleNamespace(chunk_text="second")]
  assert build_context(chunks) == "[Source 1]: first\n\n[Source 2]: second"


def test_retrieve_from_text_ranks_relevant_chunks_first():
  page = VOLCANO_TEXT + BREAD_TEXT
  top = retrieve_from_text("How does yeast make bread dough rise?", page, top_k=2)
  assert len(top) == 2
  assert "yeast" in top[0].lower()


def test_retrieve_from_text_on_empty_page():
  assert retrieve_from_text("anything?", "   ") == []


def test_no_chunks_means_no_llm_call(fake_openai):
  answer = "".join(generate_answer_stream("What is lava?", []))
  assert "don't have enough information" in answer
  assert fake_openai.chat.completions.calls == []


def test_answer_stream_grounds_prompt_in_sources(fake_openai):
  chunks = [SimpleNamespace(chunk_text="Lava is magma at the surface.")]
  answer = "".join(generate_answer_stream("What is lava?", chunks))

  assert answer == fake_openai.chat.completions.reply
  call = fake_openai.chat.completions.calls[0]
  assert call["stream"] is True
  assert "[Source 1]: Lava is magma at the surface." in call["messages"][0]["content"]
  assert call["messages"][1] == {"role": "user", "content": "What is lava?"}


def test_page_answer_names_the_page(fake_openai):
  list(generate_answer_from_context("Q?", ["some content"], page_title="My Page"))
  system_prompt = fake_openai.chat.completions.calls[0]["messages"][0]["content"]
  assert 'the page "My Page"' in system_prompt
