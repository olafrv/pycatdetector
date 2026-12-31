"""Channel tests with fake HTTP calls: nothing is sent."""

import logging
import sys
import pytest
import requests
from pycatdetector.channels import BlinkstickSquare, DiscordWebhook, HaGoogleSpeak

# The package exports the classes under the same names as their modules
ha_module = sys.modules[HaGoogleSpeak.__module__]

SECRET_URL = "https://discord.com/api/webhooks/123/secret-token"


class FakeHomeAssistant:
    def __init__(self, state, attributes, fail_on=None):
        self.state = {"state": state, "attributes": attributes}
        self.fail_on = fail_on
        self.volumes = []
        self.timeouts = []

    def request(self, url, headers=None, json=None, timeout=None):
        self.timeouts.append(timeout)
        if self.fail_on and self.fail_on in url:
            raise requests.Timeout()
        if url.endswith("volume_set"):
            self.volumes.append(json["volume_level"])
        response = requests.Response()
        response.status_code = 200
        response.json = lambda: self.state
        return response


def speak(monkeypatch, fake):
    monkeypatch.setattr(ha_module, "get", fake.request)
    monkeypatch.setattr(ha_module, "post", fake.request)
    monkeypatch.setattr(ha_module, "sleep", lambda seconds: None)
    config = {
        "url": "http://unused",
        "token": "unused",
        "entity_id": "tts.unused",
        "media_player_entity_id": "media_player.unused",
        "volume_level": 0.8,
        "message": "test",
    }
    return HaGoogleSpeak(config).notify()


@pytest.mark.parametrize(
    "state, attributes, restored",
    [
        ("idle", {"volume_level": 0.23}, 0.23),
        ("playing", {"volume_level": 0.23}, 0.23),
        ("off", {}, HaGoogleSpeak.DEFAULT_VOLUME_LEVEL),
    ],
)
def test_speaker_volume_is_restored(monkeypatch, state, attributes, restored):
    fake = FakeHomeAssistant(state, attributes)
    assert speak(monkeypatch, fake)
    assert fake.volumes == [0.8, restored]
    assert all(fake.timeouts)


def test_speaker_failures(monkeypatch):
    unreachable = FakeHomeAssistant("idle", {}, fail_on="/api/states/")
    assert not speak(monkeypatch, unreachable)
    assert unreachable.volumes == []

    mute = FakeHomeAssistant("idle", {"volume_level": 0.23}, fail_on="tts/speak")
    assert not speak(monkeypatch, mute)
    assert mute.volumes == [0.8, 0.23]  # restored even if it couldn't speak


@pytest.mark.parametrize("fails", [False, True])
def test_discord_never_logs_the_url(monkeypatch, caplog, fails):
    caplog.set_level(logging.INFO)
    timeouts = []

    def fake_post(url, **kwargs):
        timeouts.append(kwargs.get("timeout"))
        if fails:
            raise requests.ConnectionError("Max retries exceeded with url: " + url)
        response = requests.Response()
        response.status_code = 200
        response._content = b"{}"
        return response

    monkeypatch.setattr(requests, "post", fake_post)
    channel = DiscordWebhook({"url": SECRET_URL, "message": "test"})
    content = {"image_data": b"jpeg", "image_name": "test.jpeg"}

    assert channel.notify(content) is not fails
    assert all(timeouts) and timeouts
    assert "secret-token" not in caplog.text


def test_blinkstick_timeout_comes_from_the_config():
    assert BlinkstickSquare({"timeout": 5}).timeout == 5
    assert BlinkstickSquare({}).timeout == BlinkstickSquare.DEFAULT_TIMEOUT_SECONDS
