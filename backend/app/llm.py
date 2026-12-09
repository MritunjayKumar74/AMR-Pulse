"""Local Gemma 4 E4B extraction client managed via llama-server."""

from __future__ import annotations

import os
import socket
import subprocess
import time
from collections import deque
from pathlib import Path
from typing import Any

import httpx

from app.schemas import LLMExtractionOutput

DEFAULT_LLAMA_SERVER_BIN = "/home/prtyksh/llama.cpp/build/bin/llama-server"
DEFAULT_LLM_MODEL = "/home/prtyksh/models/gemma-4-E4B-it-UD-Q4_K_XL.gguf"
_CUDA_LIB_PREFIX = "/home/prtyksh/llama.cpp/build/bin:/usr/local/lib/ollama/cuda_v12"

_SYSTEM_PROMPT = (
    "You are a clinical AMR surveillance extractor for Kannada, English, and code-mixed community reports. "
    "Extract strictly from the provided transcript. Rules:\n"
    "1) Never invent a drug name or prescription if not stated; if unknown or generic "
    "(e.g. 'antibiotic' / 'ಆಂಟಿಬಯೋಟಿಕ್' without a specific drug), set drug_name=null.\n"
    "2) Always extract specific named medicines into 'drug_name' as lowercase canonical English generic names, "
    "normalizing phonetic Kannada spellings (e.g. ಅಮೋಕ್ಸಿಸಿಲಿನ್ -> amoxicillin, "
    "ಆಝಿಥ್ರೋಮೈಸಿನ್ -> azithromycin, ಸಿಪ್ರೋಫ್ಲಾಕ್ಸೆಸಿನ್ -> ciprofloxacin, "
    "ಮೆಟ್‌ಫಾರ್ಮಿನ್ -> metformin, ಪ್ಯಾರಸೆಟಮೋಲ್ -> paracetamol).\n"
    "3) 'assertion_status' must be one of: 'reported' (antimicrobial use/misuse/disposal occurred), "
    "'denied' (explicitly negated, e.g. ತಗೊಂಡಿಲ್ಲ / ಬೇಡ / didn't take), "
    "'uncertain' (speaker unsure, e.g. ಬಹುಶಃ / ನೆನಪಿಲ್ಲ / maybe), or "
    "'unmentioned' (no antimicrobial referenced, e.g. only paracetamol or general symptoms).\n"
    "4) 'supporting_quote' MUST be an exact verbatim substring copied character-for-character from the transcript "
    "without translating or paraphrasing.\n"
    "5) Extract explicitly stated symptoms (lowercase English like 'cough', 'fever', 'sore throat', 'diarrhea'), "
    "dose_unit (or null), duration_days (number or null), and concise surveillance categories.\n"
    "6) Keep 'reasoning' to 1 concise sentence under 20 words."
)


def _strict_json_schema() -> dict[str, Any]:
    """Build a strict JSON Schema from LLMExtractionOutput with all fields required."""
    schema = LLMExtractionOutput.model_json_schema()
    props = schema.get("properties", {})
    for prop_schema in props.values():
        prop_schema.pop("default", None)
    schema["required"] = list(props.keys())
    schema["additionalProperties"] = False
    return schema


def _find_free_port() -> int:
    """Bind an ephemeral localhost TCP port and return its port number."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class LlamaServerClient:
    """Client managing a local llama-server subprocess or external OpenAI-compatible URL."""

    def __init__(
        self,
        server_bin: str | Path | None = None,
        model_path: str | Path | None = None,
        external_url: str | None = None,
        startup_timeout_s: float = 90.0,
    ) -> None:
        self.server_bin = str(server_bin or os.getenv("AMR_LLAMA_SERVER_BIN", DEFAULT_LLAMA_SERVER_BIN))
        self.model_path = str(model_path or os.getenv("AMR_LLM_MODEL", DEFAULT_LLM_MODEL))
        raw_url = external_url if external_url is not None else os.getenv("AMR_LLM_URL", "")
        self.external_url = raw_url.strip().rstrip("/") or None
        self.startup_timeout_s = startup_timeout_s

        self._proc: subprocess.Popen[str] | None = None
        self._port: int | None = None

    @property
    def base_url(self) -> str | None:
        """Return active HTTP base URL for llama-server, or None if not running."""
        if self.external_url:
            return self.external_url
        if self._proc is not None and self._proc.poll() is None and self._port is not None:
            return f"http://127.0.0.1:{self._port}"
        return None

    @property
    def is_running(self) -> bool:
        """Return True if an external URL is configured or managed llama-server is alive."""
        if self.external_url:
            return True
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> str:
        """Ensure llama-server is running and healthy, returning its base URL."""
        if self.external_url:
            return self.external_url

        if self._proc is not None and self._proc.poll() is None and self._port is not None:
            return f"http://127.0.0.1:{self._port}"

        if not Path(self.server_bin).exists():
            raise FileNotFoundError(f"llama-server binary not found: {self.server_bin}")
        if not Path(self.model_path).exists():
            raise FileNotFoundError(f"LLM GGUF model not found: {self.model_path}")

        port = _find_free_port()
        env = os.environ.copy()
        existing_ld = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = f"{_CUDA_LIB_PREFIX}:{existing_ld}".rstrip(":")

        cmd = [
            self.server_bin,
            "-m",
            self.model_path,
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "-ngl",
            "99",
            "-c",
            "1024",
            "-fa",
            "on",
            "--reasoning",
            "off",
            "--chat-template-kwargs",
            '{"enable_thinking":false}',
        ]
        self._proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        self._port = port
        base_url = f"http://127.0.0.1:{port}"
        self._wait_for_health(base_url)
        return base_url

    def _wait_for_health(self, base_url: str) -> None:
        """Poll llama-server /health until 200 OK or raise on exit/timeout."""
        deadline = time.monotonic() + self.startup_timeout_s
        while time.monotonic() < deadline:
            if self._proc is not None and self._proc.poll() is not None:
                stderr_tail = ""
                if self._proc.stderr is not None:
                    lines = deque(self._proc.stderr, maxlen=20)
                    stderr_tail = "".join(lines).strip()
                self._proc = None
                self._port = None
                raise RuntimeError(f"llama-server exited prematurely: {stderr_tail}")
            try:
                resp = httpx.get(f"{base_url}/health", timeout=2.0)
                if resp.status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.5)

        self.stop()
        raise TimeoutError(f"llama-server did not become healthy within {self.startup_timeout_s}s")

    def stop(self) -> None:
        """Terminate managed llama-server process cleanly to release GPU VRAM."""
        if self._proc is None:
            self._port = None
            return
        proc = self._proc
        self._proc = None
        self._port = None
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        if proc.stderr is not None:
            proc.stderr.close()

    def extract_structured_signal(
        self,
        transcript: str,
        domain_hint: str | None = None,
        language: str | None = None,
    ) -> LLMExtractionOutput:
        """Run constrained JSON Schema extraction on a transcript via llama-server."""
        base_url = self.start()
        hint_lines: list[str] = []
        if domain_hint:
            hint_lines.append(f"Reported surveillance domain hint: {domain_hint}")
        if language:
            hint_lines.append(f"Reported language: {language}")
        hints_block = ("\n".join(hint_lines) + "\n\n") if hint_lines else ""

        user_prompt = (
            f"{hints_block}"
            f'Primary transcript (copy supporting_quote verbatim from here):\n"{transcript}"\n\n'
            "Extract the AMR surveillance record as JSON matching the schema."
        )
        payload: dict[str, Any] = {
            "model": "gemma-4-E4B",
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.0,
            "max_tokens": 512,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "amr_signal",
                    "strict": True,
                    "schema": _strict_json_schema(),
                },
            },
        }
        resp = httpx.post(
            f"{base_url}/v1/chat/completions",
            json=payload,
            timeout=120.0,
        )
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        return LLMExtractionOutput.model_validate_json(content)
