import logging
import time

from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

LOG_DIR = Path("src/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

# --- Formatters ---
formatter = logging.Formatter(
    fmt="%(asctime)s - %(levelname)s - %(name)s: %(message)s",
    datefmt="%d.%m.%Y  %H:%M:%S"
)
formatter.converter = time.localtime  # Use local time for log timestamps




def clear_load_log() -> None:
    """The admin page shows one run; earlier runs stay in liandrys_all.log, which the load logger propagates to."""
    (LOG_DIR / "load_current.log").write_text("", encoding="utf-8")



# --- Handlers ---
def _create_file_handler(filename: str, level=logging.DEBUG) -> logging.Handler:
    handler = TimedRotatingFileHandler(LOG_DIR / filename, when="W0", backupCount=7, encoding="utf-8")
    handler.setFormatter(formatter)
    handler.setLevel(level)
    return handler

def _create_console_handler(level=logging.WARNING) -> logging.Handler:
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    handler.setLevel(level)
    return handler




# --- Setup Loggers ---
LOGGER_NAMES = {"core": "liandrys", "patch": "liandrys.patch", "load": "liandrys.load", "alert": "liandrys.alert",
                "sim": "liandrys.sim", "debug": "liandrys.debug"}


def _append_handler(filename: str) -> logging.Handler:
    handler = logging.FileHandler(LOG_DIR / filename, mode="a", encoding="utf-8")
    handler.setFormatter(formatter)
    return handler


def setup_loggers() -> dict[str, logging.Logger]:
    loggers = {name: logging.getLogger(full_name) for name, full_name in LOGGER_NAMES.items()}
    if loggers["core"].handlers:
        return loggers  # loggers are global per name: a second setup would write every line twice

    levels = {"core": logging.INFO, "patch": logging.INFO, "load": logging.INFO, "alert": logging.WARNING,
              "sim": logging.INFO, "debug": logging.DEBUG}
    for name, level in levels.items():
        loggers[name].setLevel(level)

    # The sub-loggers propagate to the core logger, so liandrys_all.log gets every line.
    loggers["core"].addHandler(_create_console_handler(level=logging.CRITICAL))
    loggers["core"].addHandler(_create_file_handler("liandrys_all.log"))
    loggers["patch"].addHandler(_append_handler("patch_loader.log"))
    loggers["load"].addHandler(_append_handler("load_current.log"))
    loggers["alert"].addHandler(_create_file_handler("alerts.log"))
    loggers["sim"].addHandler(_create_file_handler("simulation.log"))
    loggers["debug"].addHandler(_append_handler("debug.log"))
    return loggers


loggers = setup_loggers()

core_logger = loggers["core"]
patch_logger = loggers["patch"]
load_logger = loggers["load"]
alert_logger = loggers["alert"]
sim_logger = loggers["sim"]
debug_logger = loggers["debug"]
