"""Spike: validate the AI pipeline end-to-end with NO web/DB.

Usage:
    python spike.py path/to/notes.pdf        # or .txt / .docx
    python spike.py                          # uses sample_notes.txt

Proves the core premise: text -> good 7-part learning blocks + Mermaid.
"""
from __future__ import annotations

import sys
from pathlib import Path

from app.services.generation import generate_block, segment
from app.services.ingestion import extract_text


def main() -> None:
    target = sys.argv[1] if len(sys.argv) > 1 else "sample_notes.txt"
    if not Path(target).exists():
        print(f"File not found: {target}")
        sys.exit(1)

    print(f"\n=== Extracting: {target} ===")
    text = extract_text(target)
    print(f"Extracted {len(text)} chars.\n")

    print("=== Segmenting into concepts (Haiku) ===")
    concepts = segment(text)
    for i, c in enumerate(concepts, 1):
        print(f"  {i}. {c['title']}")
    print()

    for c in concepts:
        print("=" * 70)
        print(f"CONCEPT: {c['title']}")
        print("=" * 70)
        block = generate_block(c)
        print(f"\n[Simplified]\n{block['simplified_explanation']}")
        print(f"\n[Analogy]\n{block['real_life_analogy']}")
        print(f"\n[Memory aid]\n{block['memory_aid']}")
        print(f"\n[Revision]\n{block['revision_summary']}")
        print(f"\n[Visual: {block['visual_kind']}]")
        if block.get("mermaid"):
            print(block["mermaid"])
        print(f"\n[Alt text] {block['alt_text']}")
        print("\n[Quiz]")
        for q in block["quiz"]:
            print(f"  ({q['type']}) {q['question']}")
            if q.get("options"):
                for opt in q["options"]:
                    print(f"      - {opt}")
            print(f"      => {q['answer']}")
        print()


if __name__ == "__main__":
    main()
