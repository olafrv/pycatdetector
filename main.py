from asyncio.log import logger
import os
import sys
import signal
import logging
import logging.handlers
import time
import colorlog
import json
import pycatdetector.channels
from pycatdetector.Config import Config
from pycatdetector.Recorder import Recorder
from pycatdetector.NeuralNetPyTorch import NeuralNetPyTorch
from pycatdetector.Detector import Detector
from pycatdetector.Notifier import Notifier
from pycatdetector.Screener import Screener

recorder: Recorder | None = None
detector: Detector | None = None
notifier: Notifier | None = None
screener: Screener | None = None
logger: logging.Logger

# Used if log_keep_days is not in config.yaml
DEFAULT_LOG_KEEP_DAYS = 14
# Used if videos_keep_days is not in config.yaml (0 = never delete videos)
DEFAULT_VIDEOS_KEEP_DAYS = 0


def main():
    global recorder, detector, notifier, screener, logger

    config = Config()

    if len(sys.argv) > 1:
        if "--check-config" in sys.argv:
            print(config.to_json())
            exit(0)

    enable_logging(config)
    logger = logging.getLogger(__name__)
    logger.info("PATH: " + os.environ["PATH"])
    logger.info("Python Sys Prefix: " + sys.prefix)

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)  # docker stop

    recorder = Recorder(config.get_str("rtsp_url"))

    screener_enabled = not config.get_bool("headless")
    net_model_name = config.get_str("net_model_name")
    net = NeuralNetPyTorch(net_model_name)
    notify_min_score = config.get_float("notify_min_score")

    videos_folder = config.get_str("videos_folder")
    videos_keep_days = DEFAULT_VIDEOS_KEEP_DAYS
    if config.has_key("videos_keep_days"):
        videos_keep_days = config.get_int("videos_keep_days")

    detector = Detector(
        images=recorder.get_images(),
        screener_enabled=screener_enabled,
        net=net,
        notify_min_score=notify_min_score,
        encoder_folder=videos_folder,
        videos_keep_days=videos_keep_days,
    )

    notifier = Notifier(detector.get_detections())
    load_channels(config, notifier)

    detector.set_labels(notifier.get_labels())

    logger.info("Threads starting...")
    recorder.start()
    detector.start()
    notifier.start()

    if screener_enabled:
        screener = Screener(detector.get_images())
        screener.show()
        detector.disable_screener()

    logger.info("Threads joining...")
    notifier.join()
    recorder.join()
    detector.join()


def handler(signum, frame):
    global recorder, detector, notifier, screener
    if signum in (signal.SIGINT, signal.SIGTERM):  # CTRL + C, docker stop
        if screener is not None:
            screener.close()
        if notifier is not None:
            notifier.stop()
        if recorder is not None:
            recorder.stop()
        if detector is not None:
            detector.stop()


def models_preload():
    global logger
    logger.info("Preloading PyTorch models...")
    NeuralNetPyTorch("FasterRCNN_MobileNet_V3_Large_FPN")
    NeuralNetPyTorch("FasterRCNN_MobileNet_V3_Large_320_FPN")
    logger.info("Preloading: Done.")


def load_channels(config: Config, notifier: Notifier):

    for channel_name, settings in config.get_dict("notifiers").items():

        # Check if channel is enabled
        enabled = "enabled" in settings and settings.get("enabled")
        logger.debug("Channel: " + channel_name + ", enabled: " + str(enabled))
        if not enabled:
            continue

        # Load channel class and add it to notifier
        class_name = Config.snake_to_camel(channel_name)  # e.g. MyChannel
        channel_config = config.get_dict("notifiers." + channel_name)
        channel = eval("pycatdetector.channels." + class_name)(channel_config)
        notifier.add_channel(
            channel, config.get_list("notifiers." + channel_name + ".objects")
        )

        # Get channel notification window names
        windows = config.get_dict("notifiers." + channel_name + ".notify_window")
        for window, schedule in windows.items():
            notifier.add_notify_window(channel, window, schedule)
            logger.info(
                "Added notify window '"
                + window
                + "' for channel '"
                + channel_name
                + "' for schedule: "
                + json.dumps(schedule)
            )


def enable_logging(config: Config):

    tz = time.strftime("%z")

    # https://docs.python.org/3/howto/logging.html#changing-the-format-of-displayed-messages
    if config.get_str("log_level").upper() == "DEBUG":
        logFormat = "[%(asctime)s " + tz + "] p%(process)s %(threadName)s"
        logFormat += " {%(filename)s:%(lineno)d} %(levelname)s - %(message)s"
    else:
        logFormat = "[%(asctime)s " + tz + "] %(levelname)s %(name)s - %(message)s"

    log_keep_days = DEFAULT_LOG_KEEP_DAYS
    if config.has_key("log_keep_days"):
        log_keep_days = config.get_int("log_keep_days")

    # Starts a new file at midnight and renames the old one to
    # detector.log.YYYY-MM-DD. backupCount=0 keeps all files.
    # https://docs.python.org/3/library/logging.handlers.html#timedrotatingfilehandler
    fileHandler = logging.handlers.TimedRotatingFileHandler(
        filename=os.path.join(config.get_str("log_dir"), "detector.log"),
        when="midnight",
        backupCount=log_keep_days,
        encoding="utf-8",
    )

    # https://docs.python.org/3/library/logging.html#logging.basicConfig
    logging.basicConfig(
        format=logFormat,
        handlers=[fileHandler],
        level=eval("logging." + config.get_str("log_level").upper()),
        force=True,
    )
    logging.Formatter.default_msec_format = "%s.%03d"

    # https://pypi.org/project/colorlog/
    if config.get_bool("log_tty"):
        colorHandler = colorlog.StreamHandler()
        colorHandler.setFormatter(
            colorlog.ColoredFormatter("%(log_color)s" + logFormat)
        )
        logging.getLogger().addHandler(colorHandler)
    else:
        logging.StreamHandler(stream=None)


if __name__ == "__main__":
    main()
