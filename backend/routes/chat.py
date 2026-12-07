import os
import traceback
from flask import Blueprint, jsonify, request
from Get_ans import ask_kgp_with_got
from ask_wiki import index

chat_bp = Blueprint("chat", __name__)


@chat_bp.route("/health", methods=["GET"])
def health():
    try:
        stats = index.describe_index_stats()
        vector_count = stats.get("total_vector_count", 0)
    except Exception:
        vector_count = None

    return jsonify({
        "status": "ok",
        "model": os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
        "vectors": vector_count,
    })


@chat_bp.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    question = (data.get("message") or "").strip()

    if not question:
        return jsonify({"error": "Empty message"}), 400

    try:
        answer, audit = ask_kgp_with_got(question)

        return jsonify({
            "answer": answer,
            "status": audit.get("status", "UNKNOWN"),
            "reasoning_steps": audit.get("reasoning_steps", []),
            "paths": audit.get("paths", []),
            "graph": audit.get("graph", {}),
            "sources": audit.get("sources", []),
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({
            "error": str(e),
            "answer": "An internal error occurred. Please try again.",
            "status": "ERROR",
            "reasoning_steps": [],
            "paths": [],
            "graph": {},
            "sources": [],
        }), 500
