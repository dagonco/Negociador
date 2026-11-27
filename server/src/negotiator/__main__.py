"""Start the agent service: `uv run python -m negotiator`. The port is `NEGOTIATOR_PORT` (default 8080)."""

import logging

import uvicorn

from negotiator.app import create_app
from negotiator.settings import port

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(create_app(), host="127.0.0.1", port=port(), timeout_graceful_shutdown=1)
