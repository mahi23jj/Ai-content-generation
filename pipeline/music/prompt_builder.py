"""Prompt builder for ACE-Step 1.5 music candidates.

Module: pipeline/music/prompt_builder.py
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List


DEFAULT_BASE_PROMPT = (
    "A slow, emotional cinematic instrumental score inspired by traditional Ethiopian acoustic music. "
    "Warm traditional string textures, gentle pentatonic melodic phrases, subtle atmospheric percussion, "
    "and soft orchestral layers. Nostalgic and reflective, expressing family, memory, and the importance of education. "
    "Gradually builds emotional depth without becoming dramatic or overwhelming. Instrumental only, no vocals, no lyrics."
)


CANDIDATE_VARIATIONS: List[Dict[str, str]] = [
    {
        "candidate_id": "candidate_01",
        "variation_title": "Traditional Acoustic Strings",
        "variation_desc": "More traditional acoustic strings (krar and masenqo inspired textures), minimal orchestral layers, intimate and raw.",
        "prompt_suffix": "Dominant warm traditional acoustic string textures, intimate solo krar-style plucking, minimal subtle strings, quiet background atmosphere.",
        "seed": 71001,
    },
    {
        "candidate_id": "candidate_02",
        "variation_title": "Balanced Cinematic & Traditional",
        "variation_desc": "Balanced traditional acoustic and cinematic orchestral textures, gentle emotional swell, reflective cello and krar harmony.",
        "prompt_suffix": "Balanced harmony between traditional Ethiopian acoustic strings and gentle cinematic cello layers, soft pentatonic melodic rise, reflective and dignified.",
        "seed": 71002,
    },
    {
        "candidate_id": "candidate_03",
        "variation_title": "Atmospheric & Reflective",
        "variation_desc": "More atmospheric and reflective, softer percussion, subtle ambient drone, somber and deeply poignant.",
        "prompt_suffix": "Deeply reflective and somber atmosphere, gentle ambient pad drone, delicate whispered acoustic strings, sparse subtle percussion, thoughtful restraint.",
        "seed": 71003,
    },
]


def load_base_prompt(prompt_file_path: Path) -> str:
    """Read the base prompt from file or fall back to standard soundtrack brief."""
    if prompt_file_path.exists():
        try:
            content = prompt_file_path.read_text(encoding="utf-8").strip()
            if content:
                return content
        except Exception:
            pass
    return DEFAULT_BASE_PROMPT


def build_candidate_prompts(prompt_file_path: Path) -> List[Dict[str, str]]:
    """Construct prompt specifications for all three music candidates."""
    base = load_base_prompt(prompt_file_path)
    result = []
    for var in CANDIDATE_VARIATIONS:
        full_prompt = f"{base} {var['prompt_suffix']}".strip()
        result.append({
            "candidate_id": var["candidate_id"],
            "variation_title": var["variation_title"],
            "variation_desc": var["variation_desc"],
            "base_prompt": base,
            "prompt_suffix": var["prompt_suffix"],
            "full_prompt": full_prompt,
            "seed": var["seed"],
        })
    return result
