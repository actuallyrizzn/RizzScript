"""Exercises the real OpenAI SDK against a fake HTTP server."""

from __future__ import annotations

import json
from typing import Any

import httpx
import openai
import pytest

from rizzscript import naming
from rizzscript.errors import UserFacingError
from rizzscript.naming import Suggestion, parse_candidates, parse_suggestions, suggest_names
from rizzscript.transcript import Turn


def reply(*speakers: tuple[str, str | None, str]) -> str:
    return json.dumps(
        {"speakers": [{"label": a, "name": b, "evidence": c} for a, b, c in speakers]}
    )


def serve(monkeypatch: pytest.MonkeyPatch, response: httpx.Response | Exception) -> list[Any]:
    bodies: list[Any] = []

    def handle(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        if isinstance(response, Exception):
            raise response
        return response

    real = openai.OpenAI
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(
        naming.openai,
        "OpenAI",
        lambda api_key: real(
            api_key=api_key, max_retries=0, http_client=httpx.Client(transport=transport)
        ),
    )
    return bodies


def test_asks_once_and_reads_the_answer(monkeypatch: pytest.MonkeyPatch, turns: list[Turn]) -> None:
    text = reply(("Speaker A", "Dana", "B greets Dana."), ("B", None, "Never named."))
    message = {
        "id": "m", "type": "message", "role": "assistant", "status": "completed",
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }  # fmt: skip
    body = {
        "id": "r", "object": "response", "created_at": 0, "model": "m", "output": [message],
        "parallel_tool_calls": False, "tool_choice": "auto", "tools": [],
    }  # fmt: skip
    sent = serve(monkeypatch, httpx.Response(200, json=body))
    result = suggest_names(turns, ["Dana", "Lewis"], api_key="k", model="model-x")
    assert result == {
        "A": Suggestion("Dana", "B greets Dana."),
        "B": Suggestion(None, "Never named."),
    }
    assert len(sent) == 1
    assert sent[0]["model"] == "model-x"
    assert sent[0]["store"] is False
    assert "Candidate names: Dana, Lewis" in sent[0]["input"]
    assert "Speaker A: Morning, Lewis." in sent[0]["input"]


@pytest.mark.parametrize(
    ("status", "words", "needs_settings"),
    [
        (401, "rejected the API key", True),
        (404, "“model-x”", True),
        (429, "out of credit", False),
        (500, "reported a problem", False),
    ],
)
def test_http_errors_say_what_to_do(
    monkeypatch: pytest.MonkeyPatch,
    turns: list[Turn],
    status: int,
    words: str,
    needs_settings: bool,
) -> None:
    serve(monkeypatch, httpx.Response(status, json={"error": {"message": "nope"}}))
    with pytest.raises(UserFacingError, match=words) as caught:
        suggest_names(turns, [], api_key="k", model="model-x")
    assert caught.value.needs_settings is needs_settings


def test_offline(monkeypatch: pytest.MonkeyPatch, turns: list[Turn]) -> None:
    serve(monkeypatch, httpx.ConnectError("no route"))
    with pytest.raises(UserFacingError, match="internet connection"):
        suggest_names(turns, [], api_key="k", model="m")


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"speakers": [{"label": "A"}]}'])
def test_unreadable_reply(text: str) -> None:
    with pytest.raises(UserFacingError, match="couldn't be read"):
        parse_suggestions(text, ["A"])


def test_invented_speakers_are_dropped() -> None:
    assert parse_suggestions(reply(("Z", "Zed", "x")), ["A"]) == {}


def test_candidates() -> None:
    assert parse_candidates(" Dana, ,Lewis ") == ["Dana", "Lewis"]
