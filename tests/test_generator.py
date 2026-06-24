from unittest.mock import patch, MagicMock
from pipelines.query.generator import GDPRGenerator


@patch("pipelines.query.generator.client")
def test_empty_context_skips_llm(mock_client):
    gen = GDPRGenerator()
    result = gen.generate("What is Article 17?", "")

    assert "cannot answer" in result.lower()
    mock_client.chat.completions.create.assert_not_called()


@patch("pipelines.query.generator.client")
def test_prompt_formatting(mock_client):
    mock_response = MagicMock()
    mock_response.choices[0].message.content = "LLM response"
    mock_client.chat.completions.create.return_value = mock_response

    gen = GDPRGenerator()
    context = "[Source: Article 17] Right to erasure..."
    question = "What is the right to erasure?"

    gen.generate(question, context)

    call_args = mock_client.chat.completions.create.call_args
    messages = call_args.kwargs["messages"]
    user_message = messages[1]["content"]
    assert question in user_message
    assert context in user_message


@patch("pipelines.query.generator.client")
def test_returns_llm_response(mock_client):
    mock_response = MagicMock()
    mock_response.choices[0].message.content = "The right to erasure..."
    mock_client.chat.completions.create.return_value = mock_response

    gen = GDPRGenerator()
    result = gen.generate("question", "some context")

    assert result == "The right to erasure..."