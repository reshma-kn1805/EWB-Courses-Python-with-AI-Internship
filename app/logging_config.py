"""Logging setup formatted cleanly for console and systemd journalctl."""

import logging
import sys


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging with timestamps and component names."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
        stream=sys.stdout,
        force=True,
    )
