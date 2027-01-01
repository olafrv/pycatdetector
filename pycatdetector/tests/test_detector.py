import os
import sys
from datetime import date, timedelta
from queue import Queue
from time import sleep, time
from PIL import Image
from pycatdetector.Detector import Detector


class CountingQueue(Queue):
    """Empty queue that counts how often it is polled."""

    polls = 0

    def empty(self):
        self.polls += 1
        return super().empty()


def test_detector_sleeps_while_queue_is_empty():
    images = CountingQueue()
    detector = Detector(
        images=images,
        screener_enabled=False,
        net=None,
        notify_min_score=0.9,
        encoder_folder="",
    )
    detector.start()
    sleep(0.5)
    detector.stop()
    detector.join(timeout=5)

    assert not detector.is_alive()
    # One poll per EMPTY_QUEUE_SLEEP_SECONDS (0.05s) is about 10; a busy loop does thousands
    assert 1 <= images.polls <= 20


def test_alert_picture_has_true_colours():
    blue_as_bgr = Image.new("RGB", (4, 4), (255, 0, 0))  # what a camera frame holds
    assert Detector._bgr_to_rgb(blue_as_bgr).getpixel((0, 0)) == (0, 0, 255)


def new_detector(folder, videos_keep_days=0):
    return Detector(
        images=Queue(),
        screener_enabled=False,
        net=None,
        notify_min_score=0.9,
        encoder_folder=str(folder),
        videos_keep_days=videos_keep_days,
    )


def add_file(folder, name, age_days):
    path = folder / name
    path.touch()
    modified = time() - age_days * 24 * 60 * 60
    os.utime(path, (modified, modified))


def test_only_old_videos_are_deleted(tmp_path):
    add_file(tmp_path, "output-old.avi", age_days=3.1)
    add_file(tmp_path, "output-recent.avi", age_days=2.9)
    add_file(tmp_path, "holiday.avi", age_days=100)

    new_detector(tmp_path, videos_keep_days=3).delete_old_videos()

    assert sorted(os.listdir(tmp_path)) == ["holiday.avi", "output-recent.avi"]


def test_videos_are_kept_by_default(tmp_path):
    add_file(tmp_path, "output-old.avi", age_days=100)

    new_detector(tmp_path).delete_old_videos()

    assert os.listdir(tmp_path) == ["output-old.avi"]


def test_new_video_when_the_day_changes(tmp_path, monkeypatch):
    events = []

    class FakeEncoder:
        def __init__(self, video_file):
            events.append("open")

        def close(self):
            events.append("close")

    # The package exports the class under the name of the module
    module = sys.modules[Detector.__module__]
    monkeypatch.setattr(module, "Encoder", FakeEncoder)
    detector = new_detector(tmp_path)
    detector.start()
    sleep(0.3)
    assert events == ["open"]

    detector.video_date = date.today() - timedelta(days=1)
    sleep(0.3)
    assert events == ["open", "close", "open"]

    detector.stop()
    detector.join(timeout=5)
    assert events == ["open", "close", "open", "close"]
