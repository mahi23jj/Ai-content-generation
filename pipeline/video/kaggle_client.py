"""Kaggle CLI and API interaction client.

Module: pipeline/video/kaggle_client.py

Wraps the official Kaggle CLI and API with:
- Strict secret redaction on all commands, outputs, and logs.
- Environment token configuration (supports KAGGLE_API_TOKEN, KAGGLE_USERNAME, KAGGLE_KEY).
- Safe authentication verification without triggering GPU operations.
- Dataset creation and versioning.
- Kernel push, status polling, and output downloading.
- Dependency injection for unit testing without network or CLI requirements.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("pipeline.video.kaggle_client")

# Regex to match potential tokens or hex keys in output
TOKEN_PATTERN = re.compile(r"([0-9a-fA-F]{24,64}|KG_[A-Za-z0-9_\-]{20,})")


def redact_secrets(text: str) -> str:
    """Redact sensitive tokens, keys, and passwords from strings."""
    if not text:
        return text

    # Redact known environment values if present
    for key in ("KAGGLE_KEY", "KAGGLE_API_TOKEN", "CLOUDFLARE_API_TOKEN", "GEMINI_API_KEY"):
        val = os.environ.get(key)
        if val and len(val) >= 6:
            text = text.replace(val, "[REDACTED_SECRET]")

    # Redact generic high-entropy hex/token patterns
    def repl(m: re.Match) -> str:
        s = m.group(0)
        # Avoid redacting standard short hashes or words
        if len(s) >= 32 and not s.startswith("scene_") and not s.startswith("shot_"):
            return f"{s[:4]}...[REDACTED]...{s[-4:]}"
        return s

    return TOKEN_PATTERN.sub(repl, text)


class KaggleCLIClient:
    """Wrapper around Kaggle CLI with secret sanitization and dependency injection."""

    def __init__(
        self,
        runner: Optional[Callable[[List[str], Optional[Dict[str, str]]], Tuple[int, str, str]]] = None,
    ):
        """Initialize Kaggle client with optional custom runner for testing."""
        self._runner = runner or self._default_runner
        self._cli_base_cmd = self._resolve_cli_command()

    def _default_runner(
        self,
        cmd: List[str],
        env: Optional[Dict[str, str]] = None,
    ) -> Tuple[int, str, str]:
        """Default subprocess execution runner."""
        full_env = os.environ.copy()
        if env:
            full_env.update(env)

        # Set up Kaggle credentials environment if KAGGLE_API_TOKEN is provided
        api_token = full_env.get("KAGGLE_API_TOKEN")
        if api_token and not full_env.get("KAGGLE_KEY"):
            # Kaggle CLI expects KAGGLE_USERNAME and KAGGLE_KEY, or ~/.kaggle/kaggle.json
            # Modern API tokens format: username:token or token alone
            if ":" in api_token:
                u, k = api_token.split(":", 1)
                full_env["KAGGLE_USERNAME"] = u.strip()
                full_env["KAGGLE_KEY"] = k.strip()
            else:
                full_env["KAGGLE_KEY"] = api_token.strip()

        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                env=full_env,
                check=False,
            )
            stdout = redact_secrets(res.stdout or "")
            stderr = redact_secrets(res.stderr or "")
            return res.returncode, stdout, stderr
        except FileNotFoundError as e:
            return 127, "", f"Executable not found: {e}"
        except Exception as e:
            return 1, "", f"Command failed: {redact_secrets(str(e))}"

    def _resolve_cli_command(self) -> List[str]:
        """Determine whether 'kaggle' binary or 'python -m kaggle' is available."""
        if shutil.which("kaggle"):
            return ["kaggle"]
        return [sys.executable, "-m", "kaggle"]

    def is_cli_installed(self) -> Tuple[bool, str]:
        """Check if Kaggle CLI is installed and return its version."""
        code, stdout, stderr = self._runner(self._cli_base_cmd + ["--version"], None)
        if code == 0:
            version_str = stdout.strip() or "Installed"
            return True, version_str
        # Check alternative
        alt_cmd = [sys.executable, "-m", "kaggle", "--version"]
        code2, stdout2, _ = self._runner(alt_cmd, None)
        if code2 == 0:
            self._cli_base_cmd = [sys.executable, "-m", "kaggle"]
            return True, stdout2.strip() or "Installed"
        return False, "Kaggle CLI is not installed. Install with: pip install kaggle"

    def validate_auth(self) -> Tuple[bool, str]:
        """Verify Kaggle authentication without starting any GPU run or writing data."""
        installed, ver = self.is_cli_installed()
        if not installed:
            return False, ver

        # Try read-only validation: kaggle config view or listing datasets
        cmd = self._cli_base_cmd + ["config", "view"]
        code, stdout, stderr = self._runner(cmd, None)
        if code == 0:
            return True, "Kaggle authentication verified successfully via config."

        # Fallback check: query datasets list for current user
        cmd = self._cli_base_cmd + ["datasets", "list", "--mine", "--page-size", "1"]
        code, stdout, stderr = self._runner(cmd, None)
        if code == 0:
            return True, "Kaggle authentication verified successfully."

        err_msg = stderr.strip() or stdout.strip() or "Unauthorized (401/403)"
        return False, f"Kaggle authentication failed: {redact_secrets(err_msg)}"

    def create_or_update_dataset(
        self,
        dataset_dir: Path,
        dataset_id: str,
        title: str,
        is_new: bool = False,
        version_notes: str = "Update keyframes and manifest",
    ) -> Tuple[bool, str]:
        """Create or version a private Kaggle dataset using dataset-metadata.json."""
        if not dataset_dir.exists():
            return False, f"Dataset folder does not exist: {dataset_dir}"

        # Write or update dataset-metadata.json in the folder
        metadata_file = dataset_dir / "dataset-metadata.json"
        meta = {
            "title": title,
            "id": dataset_id,
            "licenses": [{"name": "CC0-1.0"}],
            "isPrivate": True,
        }
        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)

        if is_new:
            cmd = self._cli_base_cmd + ["datasets", "create", "-p", str(dataset_dir), "-r", "zip"]
        else:
            # First attempt version update; if not exists, create
            cmd = self._cli_base_cmd + ["datasets", "version", "-p", str(dataset_dir), "-m", version_notes, "-r", "zip"]

        code, stdout, stderr = self._runner(cmd, None)
        if code == 0:
            action = "created" if is_new else "versioned"
            return True, f"Dataset {dataset_id} successfully {action}."

        # If versioning failed because dataset does not exist, retry with create
        if not is_new and ("not found" in stderr.lower() or "404" in stderr or "not find" in stderr.lower()):
            logger.info("Dataset %s not found. Creating new private dataset...", dataset_id)
            cmd_create = self._cli_base_cmd + ["datasets", "create", "-p", str(dataset_dir), "-r", "zip"]
            c_code, c_out, c_err = self._runner(cmd_create, None)
            if c_code == 0:
                return True, f"Dataset {dataset_id} successfully created."
            return False, f"Failed creating dataset: {redact_secrets(c_err or c_out)}"

        return False, f"Dataset operation failed: {redact_secrets(stderr or stdout)}"

    def push_kernel(
        self,
        notebook_dir: Path,
        kernel_metadata: Dict[str, Any],
    ) -> Tuple[bool, str]:
        """Push notebook to Kaggle using kernel-metadata.json."""
        if not notebook_dir.exists():
            return False, f"Notebook directory not found: {notebook_dir}"

        meta_path = notebook_dir / "kernel-metadata.json"
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(kernel_metadata, f, indent=2)

        cmd = self._cli_base_cmd + ["kernels", "push", "-p", str(notebook_dir)]
        code, stdout, stderr = self._runner(cmd, None)
        if code == 0:
            return True, f"Kernel {kernel_metadata.get('id')} pushed successfully. Output: {stdout.strip()}"
        return False, f"Kernel push failed: {redact_secrets(stderr or stdout)}"

    def get_kernel_status(self, kernel_id: str) -> Tuple[bool, str, Dict[str, Any]]:
        """Get Kaggle kernel execution status without consuming GPU quota."""
        cmd = self._cli_base_cmd + ["kernels", "status", kernel_id]
        code, stdout, stderr = self._runner(cmd, None)
        if code != 0:
            return False, f"Could not retrieve status: {redact_secrets(stderr or stdout)}", {}

        output = stdout.strip()
        status_match = "unknown"
        for st in ("running", "complete", "error", "queued", "cancelAcknowledged"):
            if st in output.lower():
                status_match = st
                break

        return True, output, {"raw_output": output, "status": status_match}

    def download_kernel_output(
        self,
        kernel_id: str,
        download_dir: Path,
    ) -> Tuple[bool, str]:
        """Download generated outputs from a completed Kaggle kernel."""
        download_dir.mkdir(parents=True, exist_ok=True)
        cmd = self._cli_base_cmd + ["kernels", "output", kernel_id, "-p", str(download_dir)]
        code, stdout, stderr = self._runner(cmd, None)
        if code == 0:
            return True, f"Output downloaded to {download_dir}. Output: {stdout.strip()}"
        return False, f"Failed downloading output: {redact_secrets(stderr or stdout)}"
