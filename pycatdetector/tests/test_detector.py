from queue import Queue
from time import sleep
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
