# core/llm_client.py
import time
from openai import OpenAI


def call_with_retry(client: OpenAI, max_retries: int = 3, wait: int = 31, **kwargs) -> str: 
    """Call OpenAI-compatible API with retry on rate limits.
    
    Args:
        client: OpenAI client instance.
        max_retries: Number of retry attempts.
        wait: Seconds to wait between retries.
        **kwargs: Passed directly to client.chat.completions.create().
    
    Returns:
        The response message content.
    """
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(**kwargs)
            return response.choices[0].message.content
        except Exception as e:
            if "429" in str(e) and attempt < max_retries - 1:
                print(f"  Rate limited, waiting {wait}s (attempt {attempt + 1}/{max_retries})...")
                time.sleep(wait)
            else:
                raise