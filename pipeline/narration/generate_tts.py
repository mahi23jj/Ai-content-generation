"""Gemini TTS Narration Generation Module for 'The Two Medicines'.

Extracts Amharic narration lines from storyboard.json and generates audio
using the Google Gemini TTS API, with caching by content hash, multi-key rotation
on 429 quota exhaustion, and exponential backoff retry.
Never logs or exposes API keys.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import logging
import os
import random
import sys
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import httpx

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from pipeline.common import log_call
from pipeline.validate import validate_or_exit

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-2.5-flash-preview-tts"
DEFAULT_VOICE = "Charon"
DEFAULT_LANG = "am-ET"
DEFAULT_SAMPLE_RATE = 24000
DEFAULT_STYLE = "calm, warm, unhurried, historical documentary narration"

GEMINI_PREBUILT_VOICES = {
    "aoede", "autonoe", "callirrhoe", "charon", "despina", "enceladus",
    "erinome", "fenrir", "gacrux", "iapetus", "kore", "laomedeia",
    "leda", "orus", "puck", "rasalgethi", "sadachbia", "sadaltager",
    "schedar", "umbriel", "zephyr"
}


def compute_cache_key(
    text: str,
    model: str,
    voice: str,
    style_instruction: str,
) -> str:
    """Calculate deterministic SHA-256 cache key from generation parameters."""
    normalized = f"{text.strip()}|{model.strip()}|{voice.strip()}|{style_instruction.strip()}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def resolve_voice_name(voice_name: str) -> str:
    """Resolve input voice name to a supported Gemini prebuilt voice."""
    clean = voice_name.strip()
    if clean.lower() in GEMINI_PREBUILT_VOICES:
        return clean.capitalize()
    logger.info("Voice identifier '%s' mapped to Gemini prebuilt voice 'Charon'", clean)
    return "Charon"


def get_api_key() -> str:
    """Retrieve primary GEMINI_API_KEY without logging or exposing it."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise ValueError("GEMINI_API_KEY environment variable is not set")
    return key


def get_api_keys() -> List[str]:
    """Retrieve all configured Gemini API keys without logging or exposing them.

    Checks GEMINI_API_KEY, GEMINI_API_KEY_2, GEMINI_API_KEY_3, etc.
    """
    keys: List[str] = []
    primary = os.environ.get("GEMINI_API_KEY", "").strip()
    if primary:
        keys.append(primary)

    # Check numbered alternates
    idx = 2
    while True:
        alt_key = os.environ.get(f"GEMINI_API_KEY_{idx}", "").strip()
        if not alt_key:
            break
        keys.append(alt_key)
        idx += 1

    return keys


def validate_wav_audio(file_path: Path) -> Tuple[bool, float, Dict[str, Any]]:
    """Validate that a WAV audio file exists, is non-empty, and decodable."""
    if not file_path.exists():
        return False, 0.0, {"error": "File does not exist"}
    if file_path.stat().st_size == 0:
        return False, 0.0, {"error": "File is empty"}

    try:
        with wave.open(str(file_path), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            nframes = wf.getnframes()
            duration = round(nframes / float(framerate), 3) if framerate > 0 else 0.0
            return (
                True,
                duration,
                {
                    "channels": channels,
                    "sample_width_bytes": sampwidth,
                    "sample_rate_hertz": framerate,
                    "frame_count": nframes,
                    "duration_seconds": duration,
                    "size_bytes": file_path.stat().st_size,
                },
            )
    except Exception as e:
        return False, 0.0, {"error": f"Invalid or undecodable WAV file: {e}"}


def extract_narration_segments(storyboard: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract all 7 Amharic narration segments from storyboard.json.

    Returns 6 scenes from 'shots' and 1 closing segment from 'end_card'.
    Preserves exact Amharic text strings without alteration.
    """
    segments: List[Dict[str, Any]] = []
    shots = storyboard.get("shots", [])

    for idx, shot in enumerate(shots, start=1):
        scene_id = shot.get("id", f"scene_{idx:02d}")
        narration_raw = shot.get("narration", "")
        if isinstance(narration_raw, dict):
            amharic_text = narration_raw.get("amharic", "")
        else:
            amharic_text = str(narration_raw)

        segments.append({
            "scene_id": scene_id,
            "index": idx,
            "filename": f"scene_{idx:02d}.wav",
            "amharic_text": amharic_text,
            "planned_duration": shot.get("duration_s", 0),
            "seed": shot.get("seed", 42000 + idx),
            "is_end_card": False,
        })

    end_card = storyboard.get("end_card", {})
    if isinstance(end_card, dict):
        end_amharic = end_card.get("text_amharic") or end_card.get("message_am", "")
        if end_amharic:
            idx = len(segments) + 1
            segments.append({
                "scene_id": f"scene_{idx:02d}",
                "alias_id": "end_card",
                "index": idx,
                "filename": f"scene_{idx:02d}.wav",
                "amharic_text": str(end_amharic),
                "planned_duration": end_card.get("duration_s", 4),
                "seed": 42000 + idx,
                "is_end_card": True,
            })

    return segments


def call_gemini_tts_api(
    text: str,
    api_key: str,
    model: str = DEFAULT_MODEL,
    voice_name: str = DEFAULT_VOICE,
    style_instruction: str = DEFAULT_STYLE,
    language_code: str = DEFAULT_LANG,
    sample_rate_hertz: int = DEFAULT_SAMPLE_RATE,
    client: Optional[httpx.Client] = None,
    timeout_seconds: float = 30.0,
) -> bytes:
    """Send text to Gemini TTS API and return audio WAV bytes. Never logs the api_key."""
    if not text.strip():
        raise ValueError("Cannot synthesize audio for empty text string.")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }

    resolved_voice = resolve_voice_name(voice_name) if voice_name else "Charon"

    generation_config: Dict[str, Any] = {
        "responseModalities": ["AUDIO"],
        "speechConfig": {
            "voiceConfig": {
                "prebuiltVoiceConfig": {
                    "voiceName": resolved_voice
                }
            }
        }
    }

    # Include style instruction if provided
    prompt_text = text
    if style_instruction:
        prompt_text = f"[{style_instruction}] {text}"

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt_text}
                ]
            }
        ],
        "generationConfig": generation_config,
    }

    own_client = False
    if client is None:
        client = httpx.Client(timeout=timeout_seconds)
        own_client = True

    try:
        response = client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as e:
        raise TimeoutError(f"Gemini TTS API request timed out after {timeout_seconds}s: {e}") from e
    except Exception as e:
        raise RuntimeError(f"Gemini TTS network request failed: {e}") from e
    finally:
        if own_client:
            client.close()

    if response.status_code != 200:
        clean_err = response.text[:400].replace(api_key, "[REDACTED]") if api_key else response.text[:400]
        if response.status_code == 429 or "RESOURCE_EXHAUSTED" in clean_err:
            raise RuntimeError(f"RESOURCE_EXHAUSTED (status 429): {clean_err}")
        raise RuntimeError(f"Gemini TTS API returned status {response.status_code}: {clean_err}")

    content_type = response.headers.get("content-type", "")
    if "audio" in content_type:
        return response.content

    try:
        data = response.json()
    except Exception as e:
        raise RuntimeError(f"Failed to parse Gemini TTS JSON response: {e}") from e

    audio_bytes: Optional[bytes] = None
    rate = sample_rate_hertz
    try:
        candidates = data.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            for part in parts:
                if "inlineData" in part:
                    inline = part["inlineData"]
                    mime_type = inline.get("mimeType", "")
                    b64_data = inline.get("data", "")
                    audio_bytes = base64.b64decode(b64_data)

                    if "rate=" in mime_type:
                        try:
                            rate_str = mime_type.split("rate=")[-1].split(";")[0].split()[0]
                            rate = int(rate_str)
                        except Exception:
                            pass
                    break
        elif "audioContent" in data:
            audio_bytes = base64.b64decode(data["audioContent"])
    except Exception as e:
        raise RuntimeError(f"Failed to extract audio bytes from Gemini TTS response: {e}") from e

    if not audio_bytes:
        raise RuntimeError("No audio data found in Gemini TTS response payload.")

    if not audio_bytes.startswith(b"RIFF"):
        import io
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(audio_bytes)
        audio_bytes = buf.getvalue()

    return audio_bytes


def generate_narration(
    storyboard_path: Path | str,
    output_dir: Optional[Path | str] = None,
    scene_filter: Optional[str] = None,
    force: bool = False,
    api_key: Optional[str] = None,
    model: str = DEFAULT_MODEL,
    voice_name: str = DEFAULT_VOICE,
    style_instruction: str = DEFAULT_STYLE,
    language_code: str = DEFAULT_LANG,
    sample_rate_hertz: int = DEFAULT_SAMPLE_RATE,
    runs_log_path: Optional[Path | str] = None,
    max_retries: int = 3,
    validate: bool = True,
    client: Optional[httpx.Client] = None,
) -> Dict[str, Any]:
    """Generate narration audio for all scenes or a filtered scene.

    Skips existing valid files unless force=True or cache key changed.
    Rotates keys on quota exhaustion (429) and logs all events via common.log_call.
    """
    storyboard_file = Path(storyboard_path)
    if validate and storyboard_file.resolve() == (PROJECT_ROOT / "storyboard.json").resolve():
        validate_or_exit(storyboard_file)

    # Use outputs/narration/ as primary output directory
    project_root = storyboard_file.parent
    primary_out = Path(output_dir) if output_dir else project_root / "outputs" / "narration"
    primary_out.mkdir(parents=True, exist_ok=True)

    # Secondary mirror directory for assets
    mirror_out = project_root / "assets" / "audio" / "narration"
    mirror_out.mkdir(parents=True, exist_ok=True)

    manifest_file = primary_out / ".cache_manifest.json"
    manifest: Dict[str, Any] = {}
    if manifest_file.exists():
        try:
            with open(manifest_file, "r", encoding="utf-8") as mf:
                manifest = json.load(mf)
        except Exception:
            manifest = {}

    with open(storyboard_file, "r", encoding="utf-8") as f:
        storyboard = json.load(f)

    # Extract storyboard meta voice & model if specified
    meta = storyboard.get("meta", {})
    if meta.get("tts_model"):
        model = meta["tts_model"]
    if meta.get("voice"):
        voice_name = meta["voice"]

    segments = extract_narration_segments(storyboard)
    results: Dict[str, Any] = {
        "total_segments": len(segments),
        "generated": [],
        "cached": [],
        "failed": [],
    }

    # Discover keys
    available_keys = [api_key] if api_key else get_api_keys()
    key_idx = 0

    for seg in segments:
        scene_id = seg["scene_id"]
        alias_id = seg.get("alias_id")
        filename = seg["filename"]
        target_path = primary_out / filename
        mirror_path = mirror_out / filename
        amharic_text = seg["amharic_text"]
        seed = seg.get("seed", 42)

        # Filter check
        if scene_filter:
            matches_filter = (
                scene_filter in (scene_id, alias_id, filename, str(seg["index"]), f"scene_{seg['index']}")
            )
            if not matches_filter:
                continue

        cache_key = compute_cache_key(amharic_text, model, voice_name, style_instruction)

        # Check manifest cache hit or existing valid audio file
        stored_entry = manifest.get(filename, {})
        has_cached_key = stored_entry.get("cache_key") == cache_key
        # If manifest has matching key OR file exists and was already validly written
        should_check_cache = not force and target_path.exists() and (has_cached_key or not stored_entry)
        if should_check_cache:
            is_valid, duration, meta_wav = validate_wav_audio(target_path)
            if is_valid:
                logger.info("[CACHE HIT] %s already valid (%0.2fs, key=%s). Skipping.", filename, duration, cache_key[:8])
                # Ensure mirror exists
                if not mirror_path.exists():
                    import shutil
                    shutil.copy2(target_path, mirror_path)

                results["cached"].append({
                    "scene_id": scene_id,
                    "filename": filename,
                    "path": str(target_path),
                    "duration_seconds": duration,
                    "cache_key": cache_key,
                })
                # Log cached event
                log_call(
                    stage="narration",
                    model=model,
                    params={
                        "scene_id": scene_id,
                        "filename": filename,
                        "voice": voice_name,
                        "lang": language_code,
                        "duration_s": duration,
                        "cache_key": cache_key,
                    },
                    seed=seed,
                    latency_s=0.0,
                    cost_usd=0.0,
                    status="cached",
                    runs_file=runs_log_path,
                )
                continue

        # If we need generation, check available keys
        if not available_keys:
            err = (
                "GEMINI_API_KEY environment variable is not set. "
                "Please configure GEMINI_API_KEY before generating narration."
            )
            logger.error("[ERROR] %s", err)
            results["failed"].append({"scene_id": scene_id, "error": err})
            log_call(
                stage="narration",
                model=model,
                params={"scene_id": scene_id, "filename": filename},
                seed=seed,
                latency_s=0.0,
                cost_usd=0.0,
                status="failed",
                error=err,
                runs_file=runs_log_path,
            )
            continue

        # Generation with backoff and key rotation
        success = False
        attempt = 0
        last_error = None
        while attempt < max_retries and not success:
            attempt += 1
            current_key = available_keys[key_idx % len(available_keys)]
            start_perf = time.perf_counter()
            try:
                logger.info(
                    "[GENERATING] %s (Attempt %d/%d, key_idx=%d, Text: %s...)",
                    filename, attempt, max_retries, key_idx, amharic_text[:25]
                )
                audio_bytes = call_gemini_tts_api(
                    text=amharic_text,
                    api_key=current_key,
                    model=model,
                    voice_name=voice_name,
                    style_instruction=style_instruction,
                    language_code=language_code,
                    sample_rate_hertz=sample_rate_hertz,
                    client=client,
                )

                with open(target_path, "wb") as f_out:
                    f_out.write(audio_bytes)
                with open(mirror_path, "wb") as f_out:
                    f_out.write(audio_bytes)

                is_valid, duration, meta_wav = validate_wav_audio(target_path)
                if not is_valid:
                    raise RuntimeError(f"Generated WAV validation failed: {meta_wav.get('error')}")

                latency = round(time.perf_counter() - start_perf, 3)
                logger.info("[SUCCESS] Generated %s (%0.2fs audio in %0.2fs)", filename, duration, latency)

                manifest[filename] = {
                    "cache_key": cache_key,
                    "model": model,
                    "voice": voice_name,
                    "duration_seconds": duration,
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                }
                with open(manifest_file, "w", encoding="utf-8") as mf:
                    json.dump(manifest, mf, indent=2)

                results["generated"].append({
                    "scene_id": scene_id,
                    "filename": filename,
                    "duration_seconds": duration,
                    "latency_s": latency,
                })

                log_call(
                    stage="narration",
                    model=model,
                    params={
                        "scene_id": scene_id,
                        "filename": filename,
                        "voice": voice_name,
                        "lang": language_code,
                        "duration_s": duration,
                        "cache_key": cache_key,
                    },
                    seed=seed,
                    latency_s=latency,
                    cost_usd=0.0,
                    status="success",
                    runs_file=runs_log_path,
                )
                success = True

            except Exception as e:
                latency = round(time.perf_counter() - start_perf, 3)
                err_msg = str(e)
                last_error = err_msg
                logger.error("[ERROR] Attempt %d failed for %s: %s", attempt, filename, err_msg[:200])

                # Check for 429 quota exhaustion and rotate key
                if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
                    if len(available_keys) > 1:
                        key_idx += 1
                        next_idx = key_idx % len(available_keys)
                        logger.warning(
                            "[KEY ROTATION] 429 Quota exhausted for key; rotating to key index %d",
                            next_idx
                        )
                        log_call(
                            stage="narration",
                            model=model,
                            params={"scene_id": scene_id, "event": "key_rotation", "next_key_idx": next_idx},
                            seed=seed,
                            latency_s=latency,
                            cost_usd=0.0,
                            status="rotated_key",
                            error=err_msg[:250],
                            runs_file=runs_log_path,
                        )
                    else:
                        log_call(
                            stage="narration",
                            model=model,
                            params={"scene_id": scene_id, "event": "quota_exhausted_single_key"},
                            seed=seed,
                            latency_s=latency,
                            cost_usd=0.0,
                            status="failed",
                            error=err_msg[:250],
                            runs_file=runs_log_path,
                        )

                # Exponential backoff delay with jitter
                if attempt >= max_retries:
                    logger.error("No retries remain for %s; skipping backoff.", filename)
                    break
                delay = min(15.0, (1.5 ** attempt) + random.uniform(0.1, 0.6))
                logger.info("Backing off for %0.2fs before retry...", delay)
                time.sleep(delay)

        if not success:
            fail_err = last_error or "Exhausted retries"
            results["failed"].append({"scene_id": scene_id, "filename": filename, "error": fail_err})
            log_call(
                stage="narration",
                model=model,
                params={"scene_id": scene_id, "filename": filename},
                seed=seed,
                latency_s=None,
                cost_usd=0.0,
                status="failed",
                error=fail_err,
                runs_file=runs_log_path,
            )

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Amharic TTS narration for The Two Medicines")
    parser.add_argument("--storyboard", default=None, help="Path to storyboard.json")
    parser.add_argument("--output-dir", default=None, help="Directory to save generated audio files")
    parser.add_argument("--scene", default=None, help="Optional scene ID to generate exclusively")
    parser.add_argument("--force", action="store_true", help="Force regeneration even if file exists")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Gemini TTS model (default: {DEFAULT_MODEL})")
    parser.add_argument("--voice", default=DEFAULT_VOICE, help=f"Gemini prebuilt voice (default: {DEFAULT_VOICE})")
    parser.add_argument("--style", default=DEFAULT_STYLE, help="Style instruction prompt for voice synthesis")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent.parent
    storyboard_path = Path(args.storyboard) if args.storyboard else project_root / "storyboard.json"
    output_dir = Path(args.output_dir) if args.output_dir else project_root / "outputs" / "narration"

    try:
        res = generate_narration(
            storyboard_path=storyboard_path,
            output_dir=output_dir,
            scene_filter=args.scene,
            force=args.force,
            model=args.model,
            voice_name=args.voice,
            style_instruction=args.style,
        )
    except KeyboardInterrupt:
        logger.warning("Narration generation interrupted; completed files were kept.")
        return 130

    print("\n=== Gemini TTS Generation Summary ===")
    print(f"Total Segments: {res['total_segments']}")
    print(f"Generated:      {len(res['generated'])}")
    print(f"Cached (Valid): {len(res['cached'])}")
    print(f"Failed:         {len(res['failed'])}")

    return 1 if res["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
