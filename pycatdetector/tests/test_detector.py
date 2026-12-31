from queue import SimpleQueue
from time import sleep
from pycatdetector.Detector import Detector


class CountingQueue(SimpleQueue):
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
