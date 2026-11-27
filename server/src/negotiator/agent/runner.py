"""Launches the agent: an existing product (OpenCode), headless and unmodified."""

import asyncio
import os
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol

from negotiator.settings import PORT_VARIABLE, port

CONFIG_DIR = Path(__file__).parent / "opencode"
DEFAULT_MODEL = "cdo-ai/claude-cdo-gp-t-6-luna"
MAX_LINE_BYTES = 10 * 1024 * 1024


class AgentRunner(Protocol):
    def run(self, prompt: str) -> AsyncIterator[str]:
        """Start the agent on a prompt and yield its raw output lines as they arrive."""
        ...


class OpenCodeRunner:
    """Runs `opencode run` with an isolated config: only the negotiator MCP tools, no global AGENTS.md,
    no shell, no file or web access."""

    def __init__(self, model: str | None = None) -> None:
        self._model = model or os.environ.get("NEGOTIATOR_MODEL", DEFAULT_MODEL)

    async def run(self, prompt: str) -> AsyncIterator[str]:
        env = {
            **os.environ,
            PORT_VARIABLE: str(port()),  # the MCP url of opencode.json reads it
            "OPENCODE_CONFIG_DIR": str(CONFIG_DIR),
            "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
            "OPENCODE_DISABLE_CLAUDE_CODE": "1",
        }
        command = ["opencode", "run", "--standalone", "--format", "json", "--auto", "--archived"]
        with tempfile.TemporaryDirectory(prefix="negotiator-agent-") as workdir:
            process = await asyncio.create_subprocess_exec(
                *command, "-m", self._model, prompt,
                cwd=workdir, env=env, stdout=asyncio.subprocess.PIPE, limit=MAX_LINE_BYTES,
            )
            try:
                assert process.stdout is not None
                async for raw_line in process.stdout:
                    yield raw_line.decode()
                if await process.wait() != 0:
                    raise RuntimeError(f"opencode exited with code {process.returncode}")
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
