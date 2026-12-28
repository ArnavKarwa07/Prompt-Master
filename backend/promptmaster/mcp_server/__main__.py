"""Entry point for running the Prompt Master MCP server via stdio or Streamable HTTP."""
import argparse
import logging
import os

import uvicorn

from promptmaster.core.config import load_env_file
from promptmaster.mcp_server.server import build_http_app, create_mcp_server

logger = logging.getLogger(__name__)


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Run the Prompt Master MCP server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=os.getenv("MCP_TRANSPORT", "stdio"),
        help="Transport protocol (default: stdio).",
    )
    parser.add_argument(
        "--host",
        default=os.getenv("MCP_HOST", "127.0.0.1"),
        help="Bind host for streamable-http transport (default: 127.0.0.1; set 0.0.0.0 with MCP_AUTH_TOKEN for containers).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("MCP_PORT", os.getenv("PORT", "8001"))),
        help="Bind port for streamable-http transport (default: 8001).",
    )
    parser.add_argument(
        "--path",
        default=os.getenv("MCP_PATH", "/mcp"),
        help="Endpoint path for streamable-http transport (default: /mcp).",
    )
    args = parser.parse_args()

    if args.transport == "stdio":
        server = create_mcp_server()
        server.run(transport="stdio")
    else:
        if args.host in ("0.0.0.0", "::") and not os.getenv("MCP_AUTH_TOKEN"):
            logger.warning(
                "Starting MCP server on %s:%s WITHOUT MCP_AUTH_TOKEN.",
                args.host,
                args.port,
            )
        app = build_http_app(host=args.host, streamable_http_path=args.path)
        uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
