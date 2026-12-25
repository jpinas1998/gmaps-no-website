"""Log to the console and to one file per day."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

_FORMAT = "%(asctime)s | %(levelname)-7s | %(message)s"


def get_logger() -> logging.Logger:
    return logging.getLogger("gmaps_no_website")


def setup_logging(log_dir: Path) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = get_logger()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logfile = log_dir / f"scraper_{datetime.now():%Y%m%d}.log"
    for handler in (logging.StreamHandler(), logging.FileHandler(logfile, encoding="utf-8")):
        handler.setFormatter(logging.Formatter(_FORMAT, datefmt="%H:%M:%S"))
        logger.addHandler(handler)
    return logger
