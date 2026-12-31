import cv2
import numpy as np
from pycatdetector.Recorder import Recorder


def test_full_queue_drops_the_oldest_frames():
    recorder = Recorder("rtsp://unused")
    images = recorder.get_images()
    limit = Recorder.MAX_QUEUED_FRAMES

    for frame in range(limit + 5):
        recorder._enqueue(frame)

    assert images.qsize() == limit
    assert [images.get() for _ in range(limit)] == list(range(5, limit + 5))


def test_reconnects_when_the_stream_stops(monkeypatch):
    recorder = Recorder("rtsp://unused")
    captures = []

    class FakeCapture:
        """Gives 20 frames and then fails; the third connection ends the test."""

        def __init__(self, url, api, params):
            self.params = dict(zip(params[::2], params[1::2]))
            self.reads = 0
            captures.append(self)
            if len(captures) == 3:
                recorder.stop()

        def isOpened(self):
            return True

        def set(self, prop, value):
            return True

        def get(self, prop):
            return 15.0

        def read(self):
            self.reads += 1
            if self.reads <= 20:
                return True, np.zeros((2, 2, 3), dtype=np.uint8)
            return False, None

        def release(self):
            pass

    monkeypatch.setattr(cv2, "VideoCapture", FakeCapture)
    recorder._record()

    assert len(captures) == 3
    assert captures[0].reads == 20 + Recorder.MAX_FAILED_READS
    assert (
        captures[0].params[cv2.CAP_PROP_READ_TIMEOUT_MSEC] == Recorder.READ_TIMEOUT_MSEC
    )
