"""Exercises the real AssemblyAI SDK against a fake HTTP server, so SDK changes show up."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any

import assemblyai as aai
import httpx
import pytest

from rizzscript import transcription
from rizzscript.errors import Cancelled, UserFacingError
from rizzscript.transcript import Turn
from rizzscript.transcription import Stage, transcribe

Handler = Callable[[httpx.Request], httpx.Response]
UTTERANCES = [
    {"speaker": "A", "start": 10, "end": 900, "text": " Hello. ", "confidence": 1, "words": []},
    {"speaker": "B", "start": 950, "end": 990, "text": " ", "confidence": 1, "words": []},
]


def job(status: str, **extra: Any) -> httpx.Response:
    body = {"id": "t1", "status": status, "audio_url": "https://cdn/x", **extra}
    return httpx.Response(200, json=body)


class FakeServer:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.upload = httpx.Response(200, json={"upload_url": "https://cdn/x"})
        self.polls = [job("processing"), job("completed", utterances=UTTERANCES)]
        self.failure: Exception | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        if self.failure:
            raise self.failure
        if request.url.path == "/v2/upload":
            return self.upload
        if request.method == "POST":
            return job("queued")
        return self.polls.pop(0)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> FakeServer:
    fake = FakeServer()
    real = httpx.Client

    def client(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(fake)
        return real(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    monkeypatch.setattr(aai.Client, "_default", None)
    monkeypatch.setattr(transcription, "POLL_SECONDS", 0.0)
    return fake


@pytest.fixture
def audio(tmp_path: Path) -> Path:
    path = tmp_path / "call.mp3"
    path.write_bytes(b"audio")
    return path


def run(path: Path, cancelled: Event | None = None) -> tuple[list[Turn], list[Stage]]:
    stages: list[Stage] = []
    turns = transcribe(path, "key-1", on_stage=stages.append, cancelled=cancelled or Event())
    return turns, stages


def test_uploads_submits_and_polls(server: FakeServer, audio: Path) -> None:
    turns, stages = run(audio)
    assert turns == [Turn("A", 10, 900, "Hello.")]
    assert stages == [Stage.UPLOADING, Stage.TRANSCRIBING]
    upload, submit, *polls = server.requests
    assert upload.headers["authorization"] == "key-1"
    assert len(polls) == 2
    body = json.loads(submit.content)
    assert body["speaker_labels"] is True
    assert body["speech_models"] == transcription.SPEECH_MODELS


def test_cancel_after_upload_starts_no_paid_job(server: FakeServer, audio: Path) -> None:
    cancelled = Event()
    cancelled.set()
    with pytest.raises(Cancelled):
        run(audio, cancelled)
    assert [r.url.path for r in server.requests] == ["/v2/upload"]


def test_cancel_while_waiting(
    server: FakeServer, audio: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    event = Event()
    monkeypatch.setattr(event, "wait", lambda _seconds: True)
    with pytest.raises(Cancelled):
        run(audio, event)


@pytest.mark.parametrize(
    ("status", "words", "needs_settings"),
    [(401, "rejected the API key", True), (429, "limiting", False), (500, "problem", False)],
)
def test_http_errors_say_what_to_do(
    server: FakeServer, audio: Path, status: int, words: str, needs_settings: bool
) -> None:
    server.polls = [httpx.Response(status, json={"error": "nope"})]
    with pytest.raises(UserFacingError, match=words) as caught:
        run(audio)
    assert caught.value.needs_settings is needs_settings


def test_offline(server: FakeServer, audio: Path) -> None:
    server.failure = httpx.ConnectError("no route")
    with pytest.raises(UserFacingError, match="internet connection"):
        run(audio)


def test_failed_job(server: FakeServer, audio: Path) -> None:
    server.polls = [job("error", error="File has no audio")]
    with pytest.raises(UserFacingError, match="File has no audio"):
        run(audio)


def test_silence(server: FakeServer, audio: Path) -> None:
    server.polls = [job("completed", utterances=[])]
    with pytest.raises(UserFacingError, match="No speech"):
        run(audio)


def test_missing_file(server: FakeServer, tmp_path: Path) -> None:
    with pytest.raises(UserFacingError, match=r"Couldn't read gone\.mp3"):
        run(tmp_path / "gone.mp3")
