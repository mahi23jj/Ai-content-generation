"""Character and Style Prompt Builder for AI-Content Generation keyframes.

Module: pipeline/image_generation/prompt_builder.py

Builds deterministic, structured visual prompts adhering to the project contract:
    final_prompt = style_block + character_description + image_prompt

Guarantees:
- Never includes text, captions, subtitles, logos, or titles in generated images.
- Selects only the characters visible in the current shot.
- Supports shots with zero visible characters.
- Prevents redundant/duplicate character descriptions.
- Ensures center-weighted safe area composition for both 9:16 vertical and 16:9 widescreen crops.
- Deterministic output ordering.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# Standardized negative framing / negative constraints appended to keep images clean
COMPOSITION_SAFE_AREA_INSTRUCTION = (
    "Center-weighted composition, essential subjects kept strictly within the central vertical safe area "
    "suitable for both 16:9 widescreen and 9:16 vertical cropping."
)
NO_TEXT_INSTRUCTION = "No text, no watermarks, no subtitles, no captions, no logos, no typography, no labels."


class PromptBuilder:
    """Builds structured keyframe prompts from storyboard visual style, characters, and shot prompts."""

    def __init__(
        self,
        storyboard_or_path: Optional[Union[Dict[str, Any], Path, str]] = None,
        style_config_path: Optional[Union[Path, str]] = None,
    ):
        if storyboard_or_path is None:
            storyboard_path = PROJECT_ROOT / "storyboard.json"
            with open(storyboard_path, "r", encoding="utf-8") as f:
                self.storyboard = json.load(f)
        elif isinstance(storyboard_or_path, (str, Path)):
            with open(storyboard_or_path, "r", encoding="utf-8") as f:
                self.storyboard = json.load(f)
        else:
            self.storyboard = storyboard_or_path

        # Load locked character and style configuration if requested or when using the production storyboard
        self.locked_config = {}
        if style_config_path:
            cfg_file = Path(style_config_path)
            if cfg_file.exists():
                try:
                    with open(cfg_file, "r", encoding="utf-8") as f:
                        self.locked_config = json.load(f)
                except Exception:
                    pass
        elif storyboard_or_path is None or (
            isinstance(storyboard_or_path, (str, Path))
            and Path(storyboard_or_path).resolve() == (PROJECT_ROOT / "storyboard.json").resolve()
        ):
            cfg_file = PROJECT_ROOT / "config" / "character_and_style.json"
            if cfg_file.exists():
                try:
                    with open(cfg_file, "r", encoding="utf-8") as f:
                        self.locked_config = json.load(f)
                except Exception:
                    pass

        self.visual_style = self.locked_config.get("visual_style") or self.storyboard.get("visual_style", {})
        self.characters = self.locked_config.get("characters") or self.storyboard.get("characters", {})

    def build_style_block(self) -> str:
        """Construct the reusable visual style block from visual_style configuration or storyboard."""
        if self.visual_style.get("style_block"):
            return self.visual_style["style_block"].strip()

        direction = self.visual_style.get("visual_direction", "").strip()
        setting = self.visual_style.get("setting", "").strip()
        genre = self.visual_style.get("genre", "").strip()
        moods = ", ".join(self.visual_style.get("mood", []))

        parts = []
        if genre and setting:
            parts.append(f"{genre} set in {setting}.")
        elif direction:
            parts.append(direction)

        if moods:
            parts.append(f"Mood: {moods}.")

        if direction and direction not in parts:
            parts.append(direction)

        # Append composition safe area
        parts.append(COMPOSITION_SAFE_AREA_INSTRUCTION)

        return " ".join(parts).strip()

    def build_character_description(self, character_ids: List[str]) -> str:
        """Construct character description text strictly for characters visible in the shot.

        Args:
            character_ids: List of character identifiers (e.g. ['father', 'child']).

        Returns:
            Concatenated, non-repeating character visual descriptions, or empty string.
        """
        if not character_ids:
            return ""

        seen_descriptions = set()
        char_parts = []

        # Deterministic sorting of character keys
        for char_id in sorted(character_ids):
            char_data = self.characters.get(char_id)
            if not char_data:
                continue

            # Prefer prompt_description from locked config if present, otherwise description
            desc = (char_data.get("prompt_description") or char_data.get("description", "")).strip()
            if desc and desc not in seen_descriptions:
                seen_descriptions.add(desc)
                char_parts.append(f"Character ({char_id}): {desc}")

        return " ".join(char_parts).strip()

    def build_shot_prompt(
        self,
        image_prompt: str,
        characters_visible: Optional[List[str]] = None,
        include_style: bool = True,
        include_characters: bool = True,
        include_no_text_constraint: bool = True,
    ) -> str:
        """Construct the complete deterministic final prompt in the required order:

            final_prompt = style_block + character_description + image_prompt

        Args:
            image_prompt: Specific shot image prompt.
            characters_visible: Optional list of character IDs visible in this shot.
            include_style: Whether to include the style block (default: True).
            include_characters: Whether to include character descriptions (default: True).
            include_no_text_constraint: Whether to append the no-text negative instruction.

        Returns:
            Assembled prompt string.
        """
        components: List[str] = []

        # 1. Style block
        if include_style:
            style_block = self.build_style_block()
            if style_block:
                components.append(style_block)

        # 2. Character descriptions
        if include_characters and characters_visible:
            char_block = self.build_character_description(characters_visible)
            if char_block:
                components.append(char_block)

        # 3. Shot-specific image prompt
        clean_prompt = image_prompt.strip()
        if clean_prompt:
            components.append(clean_prompt)

        # 4. Mandatory no-text constraint
        if include_no_text_constraint:
            components.append(NO_TEXT_INSTRUCTION)

        return " ".join(components).strip()

    def build_prompt_for_shot_id(self, shot_id: str) -> Dict[str, Any]:
        """Look up shot by id or shot_id and build its complete prompt dictionary.

        Args:
            shot_id: Scene ID (e.g. 'scene_01') or shot ID (e.g. 'shot_01').

        Returns:
            Dictionary containing shot metadata, individual blocks, and final_prompt.
        """
        shots = self.storyboard.get("shots", [])
        target_shot = None

        for s in shots:
            if s.get("id") == shot_id or s.get("shot_id") == shot_id:
                target_shot = s
                break

        if not target_shot:
            raise ValueError(f"Shot '{shot_id}' not found in storyboard shots.")

        visible_chars = target_shot.get("characters_visible", [])
        base_prompt = target_shot.get("image_prompt", "")
        style_block = self.build_style_block()
        char_block = self.build_character_description(visible_chars)
        final_prompt = self.build_shot_prompt(base_prompt, visible_chars)

        return {
            "id": target_shot.get("id"),
            "shot_id": target_shot.get("shot_id", target_shot.get("id")),
            "seed": target_shot.get("seed"),
            "style_block": style_block,
            "character_description": char_block,
            "image_prompt": base_prompt,
            "final_prompt": final_prompt,
            "characters_visible": visible_chars,
            "composition": target_shot.get("composition", {}),
        }
