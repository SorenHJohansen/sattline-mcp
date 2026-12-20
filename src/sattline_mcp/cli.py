"""Command-line entry point for the stdio server."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from .__version__ import __version__
from .config import default_config_path, load_config
from .errors import ConfigError
from .server import serve_stdio


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sattline-mcp", description=__doc__)
    parser.add_argument("--config", help="path to config.toml (default: SATTLINE_MCP_CONFIG or XDG config)")
    parser.add_argument("--project", help="override the configured default project for this process")
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="stderr log level",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    logging.basicConfig(
        stream=sys.stderr,
        level=getattr(logging, args.log_level),
        format="sattline-mcp: %(levelname)s %(message)s",
    )
    config_path = args.config or default_config_path()
    try:
        config = load_config(config_path, default_project=args.project)
    except ConfigError as exc:
        print(f"sattline-mcp: configuration error: {exc}", file=sys.stderr)
        return 2
    try:
        asyncio.run(serve_stdio(config))
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
