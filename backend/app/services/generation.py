"""Stages 2-4: segment text into concepts, then generate the 7-part learning
block (with a Mermaid diagram) for each concept.

Per the architecture's core decision: structural visuals are emitted as
Mermaid CODE (rendered deterministically in the browser), NOT image-gen.
"""
from __future__ import annotations

from typing import Any

from app.config import settings
from app.providers.llm import LLMProvider, get_llm

# Bound cost/time for the local minimal version.
MAX_CONCEPTS = 8
MAX_INPUT_CHARS = 24_000

# ---- JSON schemas (force structured output via tool-use) --------------------

_SEGMENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concepts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Concept name"},
                    "source_excerpt": {
                        "type": "string",
                        "description": "The most relevant passage from the source for this concept.",
                    },
                },
                "required": ["title", "source_excerpt"],
            },
        }
    },
    "required": ["concepts"],
}

_BLOCK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "simplified_explanation": {"type": "string"},
        "real_life_analogy": {"type": "string"},
        "memory_aid": {"type": "string"},
        "revision_summary": {"type": "string", "description": "1-3 lines"},
        "visual_kind": {
            "type": "string",
            "enum": [
                "flowchart",
                "sequence",
                "concept_map",
                "timeline",
                "class_diagram",
                "state_diagram",
                "none",
            ],
        },
        "mermaid": {
            "type": "string",
            "description": "Valid Mermaid.js source for the chosen visual_kind, or empty string if visual_kind is 'none'.",
        },
        "alt_text": {"type": "string", "description": "Accessibility description of the visual."},
        "quiz": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ["mcq", "short", "conceptual"]},
                    "question": {"type": "string"},
                    "options": {"type": "array", "items": {"type": "string"}},
                    "answer": {"type": "string"},
                    "explanation": {"type": "string"},
                },
                "required": ["type", "question", "answer"],
            },
        },
    },
    "required": [
        "simplified_explanation",
        "real_life_analogy",
        "memory_aid",
        "revision_summary",
        "visual_kind",
        "alt_text",
        "quiz",
    ],
}

_SEGMENT_SYSTEM = (
    "You are an expert curriculum designer for engineering and college students. "
    "Given study material, identify the distinct teachable CONCEPTS worth visualizing "
    "and learning. Prefer fewer, high-value concepts over many trivial ones. "
    f"Return at most {MAX_CONCEPTS} concepts."
)

_BLOCK_SYSTEM = (
    "You are an intelligent visual teacher. For the given concept you produce a complete "
    "learning block. Rules:\n"
    "- simplified_explanation: rewrite in easy language but PRESERVE correctness.\n"
    "- real_life_analogy: a concrete everyday analogy (e.g. semaphore -> traffic signal).\n"
    "- memory_aid: a short punchy mnemonic or phrase.\n"
    "- revision_summary: 1-3 lines.\n"
    "- visual_kind + mermaid: choose the diagram type that best aids understanding and "
    "emit VALID Mermaid.js source. Use 'flowchart' for processes, 'sequence' for "
    "interactions, 'concept_map'/flowchart for relationships, 'timeline' for ordered "
    "events, 'class_diagram' for OOP structures, 'state_diagram' for state machines. "
    "If no visual genuinely helps, set visual_kind='none' and mermaid=''.\n"
    "- Keep Mermaid SIMPLE and syntactically valid (avoid exotic syntax).\n"
    "- quiz: 1 mcq (with 4 options), 1 short, 1 conceptual question, each with an answer."
)


def segment(text: str, llm: LLMProvider | None = None) -> list[dict[str, str]]:
    llm = llm or get_llm()
    snippet = text[:MAX_INPUT_CHARS]
    result = llm.complete_structured(
        system=_SEGMENT_SYSTEM,
        user=f"Identify the key concepts to teach from this material:\n\n{snippet}",
        schema=_SEGMENT_SCHEMA,
        model=settings.segment_model,
        max_tokens=2048,
    )
    return result.get("concepts", [])[:MAX_CONCEPTS]


def generate_block(concept: dict[str, str], llm: LLMProvider | None = None) -> dict[str, Any]:
    llm = llm or get_llm()
    user = (
        f"Concept: {concept['title']}\n\n"
        f"Source material:\n{concept.get('source_excerpt', '')}"
    )
    return llm.complete_structured(
        system=_BLOCK_SYSTEM,
        user=user,
        schema=_BLOCK_SCHEMA,
        model=settings.generate_model,
        max_tokens=3072,
    )
