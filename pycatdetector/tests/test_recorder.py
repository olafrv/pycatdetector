from pycatdetector.Recorder import Recorder


def test_full_queue_drops_the_oldest_frames():
    recorder = Recorder("rtsp://unused")
    images = recorder.get_images()
    limit = Recorder.MAX_QUEUED_FRAMES

    for frame in range(limit + 5):
        recorder._enqueue(frame)

    assert images.qsize() == limit
    assert [images.get() for _ in range(limit)] == list(range(5, limit + 5))
