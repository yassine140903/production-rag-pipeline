from types import SimpleNamespace
from unittest.mock import patch

import pytest

from pipelines.evaluation.v1_runner import writer_messages
from pipelines.query.generator import GDPRGenerator


def reply(text):
    return SimpleNamespace(text=text, model_error=None, finish_reason="stop")


@patch("pipelines.query.generator.call_llm")
def test_empty_context_skips_llm(llm):
    result = GDPRGenerator().generate("What is Article 17?", "")

    assert "cannot answer" in result.lower()
    llm.assert_not_called()


@patch("pipelines.query.generator.call_llm", return_value=reply("The right to erasure..."))
def test_writes_with_the_writer_role_and_v1s_prompt(llm):
    context = "[Source: Article 17] Right to erasure..."

    assert GDPRGenerator().generate("What is it?", context) == "The right to erasure..."
    llm.assert_called_once_with("writer", writer_messages("What is it?", context))


@patch("pipelines.query.generator.call_llm", return_value=reply(None))
def test_an_empty_reply_is_an_error(llm):
    with pytest.raises(RuntimeError, match="no text"):
        GDPRGenerator().generate("q", "context")
