import logging
import os
from datetime import datetime, timedelta
import pytest
import main
from pycatdetector.Config import Config


@pytest.fixture
def root_logger():
    """Gives the root logger back to pytest as it was."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    root.handlers = []  # basicConfig(force=True) would close pytest's handlers
    yield root
    for handler in root.handlers:
        handler.close()
    root.handlers, root.level = handlers, level


def new_config(tmp_path, extra=""):
    config_file = tmp_path / "config.yaml"
    config_file.write_text(
        f"log_dir: '{tmp_path}'\nlog_level: info\nlog_tty: false\n{extra}"
    )
    return Config(str(config_file))


def test_log_of_yesterday_is_renamed(tmp_path, root_logger):
    yesterday = datetime.now() - timedelta(days=1)
    log = tmp_path / "detector.log"
    log.write_text("old line\n")
    os.utime(log, (yesterday.timestamp(), yesterday.timestamp()))

    main.enable_logging(new_config(tmp_path))
    logging.getLogger("test").info("new line")

    renamed = tmp_path / f"detector.log.{yesterday:%Y-%m-%d}"
    assert renamed.read_text() == "old line\n"
    assert "INFO test - new line" in log.read_text()


@pytest.mark.parametrize("extra, kept", [("", 14), ("log_keep_days: 2", 2)])
def test_only_the_newest_logs_are_kept(tmp_path, root_logger, extra, kept):
    for day in range(1, 21):
        (tmp_path / f"detector.log.2026-01-{day:02}").touch()

    main.enable_logging(new_config(tmp_path, extra))
    handler = root_logger.handlers[0]
    handler.doRollover()

    assert len(list(tmp_path.glob("detector.log.*"))) == kept
