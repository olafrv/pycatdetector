from queue import SimpleQueue
from PIL import Image
from pycatdetector.Notifier import Notifier


class FakeChannel:
    def __init__(self, results):
        self.results = results
        self.calls = 0

    def get_name(self):
        return "FakeChannel"

    def notify(self, custom_content=None):
        self.calls += 1
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def test_failed_notification_is_reported_and_retried(monkeypatch, caplog):
    notifier = Notifier(SimpleQueue())
    channel = FakeChannel([False, RuntimeError("broken"), True])
    image = Image.new("RGB", (4, 4))

    assert not notifier.notify(channel, image)
    assert "Notification failed on channel 'FakeChannel'" in caplog.text
    assert not notifier.notify(channel, image)  # too soon to retry
    assert channel.calls == 1

    monkeypatch.setattr(Notifier, "RETRY_DELAY", 0)
    notifier.next_notification.clear()
    assert not notifier.notify(channel, image)  # an exception is a failure too
    assert notifier.notify(channel, image)
    assert channel.calls == 3
    assert not notifier.notify(channel, image)  # sent, so NOTIFY_DELAY applies
    assert channel.calls == 3
