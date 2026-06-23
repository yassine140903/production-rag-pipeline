from unittest.mock import patch, MagicMock
from pipelines.query.generator import GDPRGenerator, SYSTEM_PROMPT, USER_TEMPLATE


@patch("pipelines.query.generator.client")
def test_empty_context_skips_llm(mock_client):
    gen = GDPRGenerator()
    result = gen.generate("What is Article 17?", "")

    assert "cannot answer" in result.lower()
    mock_client.models.generate_content.assert_not_called()


@patch("pipelines.query.generator.client")
def test_prompt_formatting(mock_client):
    mock_client.models.generate_content.return_value = MagicMock(text="LLM response")

    gen = GDPRGenerator()
    context = "[Source: Article 17] Right to erasure..."
    question = "What is the right to erasure?"

    gen.generate(question, context)

    call_args = mock_client.models.generate_content.call_args
    assert question in call_args.kwargs["contents"]
    assert context in call_args.kwargs["contents"]


@patch("pipelines.query.generator.client")
def test_returns_llm_response(mock_client):
    mock_client.models.generate_content.return_value = MagicMock(text="The right to erasure...")

    gen = GDPRGenerator()
    result = gen.generate("question", "some context")

    assert result == "The right to erasure..."