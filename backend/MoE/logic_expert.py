import os
from llm_client import call_json_llm

MODEL_NAME = os.getenv("LOGIC_EXPERT_MODEL", "openai/gpt-oss-120b")


def audit_logic(chunks, answer, client, question=""):
    """
    Role: Logic Expert
    Checks whether relationships, temporal context, and conclusions in the answer
    logically follow from the premises in the chunks.
    """
    context = "\n\n".join(
        [f"[Chunk {i}] ({c.get('page_id') or c.get('page', '')} - {c.get('title', '')}):\n{c['text'][:1200]}" for i, c in enumerate(chunks)]
    )

    prompt = f"""You are a Logic Expert. Audit whether the ANSWER logically follows from the CONTEXT and accurately answers the QUESTION.

QUESTION: {question}

CONTEXT:
{context}

ANSWER:
{answer}

Check for:
- Reversed relationships (e.g., A merged into B vs B merged into A)
- Temporal errors (e.g., calling 2018-19 governors "current" when 2025-26 is in CONTEXT)
- Contradictions or non-sequiturs

If the answer is logically sound and consistent with CONTEXT, set logic_valid=true.

Return JSON only:
{{
  "logic_valid": true,
  "fallacies": [],
  "confidence_score": 0.9,
  "reasoning": "1 short sentence"
}}"""

    return call_json_llm(client, prompt, primary_model=MODEL_NAME, temperature=0.0, max_tokens=300)
