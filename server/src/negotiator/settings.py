"""Configuration read from the environment."""

import os

PORT_VARIABLE = "NEGOTIATOR_PORT"
DEFAULT_PORT = 8080


def port() -> int:
    """The port of the service, which is also where the agent finds the MCP server."""
    return int(os.environ.get(PORT_VARIABLE, DEFAULT_PORT))
