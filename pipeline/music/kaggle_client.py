"""Kaggle Client Wrapper for ACE-Step Music Pipeline.

Module: pipeline/music/kaggle_client.py
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

logger = logging.getLogger("pipeline.music.kaggle_client")


def redact_secrets(text: str) -> str:
    """Redact credentials from command lines, logs, and outputs."""
    if not text:
        return text
    for key in ("KAGGLE_KEY", "KAGGLE_API_TOKEN", "CLOUDFLARE_API_TOKEN", "GEMINI_API_KEY"):
        val = os.environ.get(key)
        if val and len(val) >= 6:
            text = text.replace(val, "[REDACTED_SECRET]")
    return text


class KaggleMusicClient:
    """Subprocess client for Kaggle CLI operations with secret redaction and mock runner support."""

    def __init__(
        self,
        config: Optional[Any] = None,
        runner: Optional[Callable[[List[str], Optional[Dict[str, str]]], Tuple[int, str, str]]] = None,
    ):
        self.config = config
        self._runner = runner or self._default_runner
        self._cli_base_cmd = self._resolve_cli_command()

    def _default_runner(
        self,
        cmd: List[str],
        env: Optional[Dict[str, str]] = None,
    ) -> Tuple[int, str, str]:
        full_env = os.environ.copy()
        if env:
            full_env.update(env)

        # Map KAGGLE_API_TOKEN to Kaggle CLI expectations if needed
        api_token = full_env.get("KAGGLE_API_TOKEN")
        if api_token and not full_env.get("KAGGLE_KEY"):
            if ":" in api_token:
                u, k = api_token.split(":", 1)
                full_env["KAGGLE_USERNAME"] = u.strip()
                full_env["KAGGLE_KEY"] = k.strip()
            else:
                full_env["KAGGLE_KEY"] = api_token.strip()

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, env=full_env, check=False)
            stdout = redact_secrets(res.stdout or "")
            stderr = redact_secrets(res.stderr or "")
            return res.returncode, stdout, stderr
        except FileNotFoundError as e:
            return 127, "", f"Kaggle executable not found: {e}"
        except Exception as e:
            return 1, "", f"Command failed: {redact_secrets(str(e))}"

    def _resolve_cli_command(self) -> List[str]:
        if shutil.which("kaggle"):
            return ["kaggle"]
        return [sys.executable, "-m", "kaggle"]

    def check_credentials(self) -> bool:
        """Check if Kaggle credentials exist in environment or kaggle.json."""
        if self.config and hasattr(self.config, "has_credentials"):
            return self.config.has_credentials()
        token = os.environ.get("KAGGLE_API_TOKEN")
        user = os.environ.get("KAGGLE_USERNAME")
        key = os.environ.get("KAGGLE_KEY")
        json_file = (Path.home() / ".kaggle" / "kaggle.json").exists()
        return bool(token or (user and key) or json_file)

    def is_installed(self) -> Tuple[bool, str]:
        code, out, _ = self._runner(self._cli_base_cmd + ["--version"], None)
        if code == 0:
            return True, out.strip() or "Installed"
        alt = [sys.executable, "-m", "kaggle", "--version"]
        c2, out2, _ = self._runner(alt, None)
        if c2 == 0:
            self._cli_base_cmd = [sys.executable, "-m", "kaggle"]
            return True, out2.strip() or "Installed"
        return False, "Kaggle CLI not installed. Run: pip install kaggle"

    def pull_notebook(
        self,
        kernel_id: Optional[str] = None,
        dest_dir: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """Pull notebook and metadata from Kaggle."""
        target_kernel = kernel_id or (self.config.notebook if self.config else None)
        if not target_kernel:
            raise ValueError("No kernel_id specified")

        target_dest = Path(dest_dir) if dest_dir else (
            self.config.kaggle_dir / "remote" if self.config else Path("kaggle_remote")
        )
        target_dest.mkdir(parents=True, exist_ok=True)

        cmd = self._cli_base_cmd + ["kernels", "pull", target_kernel, "-p", str(target_dest), "-m"]
        code, out, err = self._runner(cmd, None)
        if code == 0:
            return {
                "status": "success",
                "kernel_id": target_kernel,
                "dest_dir": str(target_dest),
                "output": out.strip(),
            }
        return {
            "status": "error",
            "kernel_id": target_kernel,
            "error": redact_secrets(err or out),
        }

    def push_notebook(
        self,
        notebook_dir: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """Push notebook to Kaggle for GPU execution."""
        target_dir = Path(notebook_dir) if notebook_dir else (
            self.config.kaggle_dir if self.config else Path("pipeline/music/kaggle")
        )
        if not target_dir.exists():
            return {"status": "error", "error": f"Notebook directory not found: {target_dir}"}

        cmd = self._cli_base_cmd + ["kernels", "push", "-p", str(target_dir)]
        code, out, err = self._runner(cmd, None)
        kernel_url = f"https://www.kaggle.com/code/{self.config.notebook}" if self.config else ""
        if code == 0:
            return {
                "status": "success",
                "url": kernel_url,
                "output": out.strip(),
            }
        return {
            "status": "error",
            "error": redact_secrets(err or out),
        }

    def get_status(
        self,
        kernel_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Query kernel execution status."""
        target_kernel = kernel_id or (self.config.notebook if self.config else None)
        if not target_kernel:
            raise ValueError("No kernel_id specified")

        cmd = self._cli_base_cmd + ["kernels", "status", target_kernel]
        code, out, err = self._runner(cmd, None)
        if code != 0:
            return {
                "status": "error",
                "kernel_id": target_kernel,
                "error": redact_secrets(err or out),
            }

        output = out.strip()
        st = "unknown"
        for candidate in ("queued", "running", "complete", "error", "cancelacknowledged"):
            if candidate in output.lower():
                st = candidate
                break
        return {
            "status": st,
            "kernel_id": target_kernel,
            "raw_output": output,
        }

    def get_logs(
        self,
        kernel_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Retrieve recent notebook execution logs."""
        target_kernel = kernel_id or (self.config.notebook if self.config else None)
        if not target_kernel:
            raise ValueError("No kernel_id specified")

        cmd = self._cli_base_cmd + ["kernels", "logs", target_kernel]
        code, out, err = self._runner(cmd, None)
        if code == 0:
            return {
                "status": "success",
                "kernel_id": target_kernel,
                "logs": out.strip(),
            }
        return {
            "status": "error",
            "kernel_id": target_kernel,
            "error": redact_secrets(err or out),
        }

    def download_output(
        self,
        kernel_id: Optional[str] = None,
        dest_dir: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """Download generated outputs from Kaggle."""
        target_kernel = kernel_id or (self.config.notebook if self.config else None)
        if not target_kernel:
            raise ValueError("No kernel_id specified")

        target_dest = Path(dest_dir) if dest_dir else (
            self.config.downloads_dir if self.config else Path("downloads")
        )
        target_dest.mkdir(parents=True, exist_ok=True)

        cmd = self._cli_base_cmd + ["kernels", "output", target_kernel, "-p", str(target_dest)]
        code, out, err = self._runner(cmd, None)
        if code == 0:
            return {
                "status": "success",
                "kernel_id": target_kernel,
                "dest_dir": str(target_dest),
                "output": out.strip(),
            }
        return {
            "status": "error",
            "kernel_id": target_kernel,
            "error": redact_secrets(err or out),
        }
