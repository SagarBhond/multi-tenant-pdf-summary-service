import os
import openai

def summarize_text(text: str, max_tokens: int = 300) -> str:
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        # fallback simple summary
        return text[:800] + "..." if len(text) > 800 else text
    openai.api_key = key
    prompt = f"Summarize the following document:\n{text[:15000]}"
    resp = openai.ChatCompletion.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens
    )
    return resp.choices[0].message.content.strip()
