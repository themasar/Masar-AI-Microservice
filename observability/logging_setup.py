import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FILE_PATH = Path("logs/ai-microservice.log")
MAXIMUM_LOG_FILE_BYTES = 1_000_000
BACKUP_LOG_FILE_COUNT = 3


def configure_logging(log_file_path: Path = LOG_FILE_PATH) -> None:
    log_file_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        log_file_path,
        maxBytes=MAXIMUM_LOG_FILE_BYTES,
        backupCount=BACKUP_LOG_FILE_COUNT,
        encoding="utf-8",
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[file_handler],
    )
