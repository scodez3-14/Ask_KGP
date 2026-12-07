import os
from llm_client import call_json_llm

MODEL_NAME = os.getenv("HALLUCINATION_EXPERT_MODEL", "openai/gpt-oss-20b")


def detect_hallucinations(chunks, answer, client):
    """
    Role: Hallucination Hunter
    Hunts for invented names, dates, numbers, titles, or external facts not in the chunks.
    """
    context = "\n\n".join(
        [f"[Chunk {i}] ({c.get('page_id') or c.get('page', '')} - {c.get('title', '')}):\n{c['text'][:1200]}" for i, c in enumerate(chunks)]
    )

    prompt = f"""You are a Hallucination Hunter. Compare every person name, date, year, number, role, and factual detail in the ANSWER against the MetaKGP CONTEXT.

CONTEXT:
{context}

ANSWER:
{answer}

RULES:
- Flag hallucinations_found=true if ANSWER introduces ANY name, year, number, event, or fact not present in CONTEXT.
- Referring to IIT Kharagpur or MetaKGP wiki pages shown in CONTEXT headers is NOT a hallucination.
- Accurate paraphrasing of facts in CONTEXT is NOT a hallucination.

Return JSON only:
{{
  "hallucinations_found": false,
  "invented_details": [],
  "severity": "none",
  "reasoning": "1 short sentence"
}}"""

    return call_json_llm(client, prompt, primary_model=MODEL_NAME, temperature=0.0, max_tokens=300)
