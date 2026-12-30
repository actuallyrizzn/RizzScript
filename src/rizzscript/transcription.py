"""Transcribe a recording with AssemblyAI."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from pathlib import Path
from threading import Event

import assemblyai as aai
import httpx

from .errors import Cancelled, UserFacingError
from .transcript import Turn

# In priority order: the second model covers languages the first does not.
SPEECH_MODELS = ["assemblyai-stt-3-7", "universal-2"]
POLL_SECONDS = 3.0

AUDIO_EXTENSIONS = (
    ".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".opus", ".wma", ".webm", ".mp4", ".mov",
)  # fmt: skip


class Stage(Enum):
    UPLOADING = "Uploading the recording"
    TRANSCRIBING = "Transcribing"


def transcribe(
    path: Path,
    api_key: str,
    *,
    on_stage: Callable[[Stage], None],
    cancelled: Event,
) -> list[Turn]:
    """Upload ``path`` and wait for its diarized transcript.

    Blocks, so call it from a worker thread. ``cancelled`` is checked between
    network calls. Raises ``Cancelled`` or ``UserFacingError``.
    """
    aai.settings.api_key = api_key
    try:
        on_stage(Stage.UPLOADING)
        transcriber = aai.Transcriber()
        url = transcriber.upload_file(str(path))
        _check(cancelled)

        on_stage(Stage.TRANSCRIBING)
        config = aai.TranscriptionConfig(
            speaker_labels=True, language_detection=True, speech_models=SPEECH_MODELS
        )
        job = transcriber.submit(url, config)
        while not _is_finished(job):
            if cancelled.wait(POLL_SECONDS):
                raise Cancelled
    except aai.types.AssemblyAIError as error:
        raise _explain(error) from error
    except httpx.HTTPError as error:
        raise UserFacingError(
            "Couldn't reach AssemblyAI. Check your internet connection, then try again."
        ) from error
    except OSError as error:
        raise UserFacingError(f"Couldn't read {path.name}: {error.strerror or error}") from error

    if job.status == aai.TranscriptStatus.error:
        raise UserFacingError(f"AssemblyAI couldn't transcribe {path.name}: {job.error}")

    turns = [
        Turn(u.speaker or "A", u.start, u.end, u.text.strip())
        for u in job.utterances or []
        if u.text.strip()
    ]
    if not turns:
        raise UserFacingError(f"No speech was found in {path.name}.")
    return turns


def _check(cancelled: Event) -> None:
    if cancelled.is_set():
        raise Cancelled


def _is_finished(job: aai.Transcript) -> bool:
    """Poll once.

    With a zero timeout the SDK fetches the status a single time and raises if
    the job is still running. Only HTTP failures carry a status code.
    """
    try:
        job.wait_for_completion(poll_timeout=0)
    except aai.types.TranscriptError as error:
        if error.status_code is not None:
            raise
        return False
    return True


def _explain(error: aai.types.AssemblyAIError) -> UserFacingError:
    if error.status_code in (401, 403):
        return UserFacingError(
            "AssemblyAI rejected the API key. Check it in Settings.", needs_settings=True
        )
    if error.status_code == 429:
        return UserFacingError("AssemblyAI is limiting requests. Wait a minute, then try again.")
    return UserFacingError(f"AssemblyAI reported a problem: {error}")
