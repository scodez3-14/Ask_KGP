import os
from llm_client import call_json_llm

MODEL_NAME = os.getenv("SOURCE_EXPERT_MODEL", "qwen/qwen3.8-27b")


def verify_grounding(question, chunks, answer, client):
    """
    Role: Source Matcher
    Checks if every claim in the answer is strictly supported by the cited chunks
    and whether the answer addresses the user's question.
    """
    context = "\n\n".join(
        [f"[Chunk {i}] ({c.get('page_id') or c.get('page', 'Unknown')} - {c.get('title', '')}):\n{c['text'][:1200]}" for i, c in enumerate(chunks)]
    )

    prompt = f"""You are a Source Matcher expert. Verify whether the ANSWER is strictly supported by the CHUNKS from wiki.metakgp.org.

QUESTION: {question}

CHUNKS:
{context}

ANSWER:
{answer}

RULES:
- Mark grounded=true if every factual claim in ANSWER is supported by CHUNKS and it addresses QUESTION.
- Mark grounded=false if any claim is unsupported, or if ANSWER says information is unavailable.

Return JSON only:
{{
  "grounded": true,
  "unsupported_claims": [],
  "reasoning": "1 short sentence"
}}"""

    return call_json_llm(client, prompt, primary_model=MODEL_NAME, temperature=0.0, max_tokens=220)
