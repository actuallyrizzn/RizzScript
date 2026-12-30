"""The transcript model and its plain-text form. No Qt and no network here."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Turn:
    """One uninterrupted stretch of speech by one speaker.

    ``speaker`` is the label from diarization ("A", "B", ...), never a name.
    Names live in a separate mapping, so renaming cannot damage the text.
    """

    speaker: str
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True)
class SpeakerStats:
    turns: int
    speaking_ms: int


def display_name(speaker: str, names: Mapping[str, str]) -> str:
    return names.get(speaker, "").strip() or f"Speaker {speaker}"


def speakers_in(turns: Iterable[Turn]) -> list[str]:
    """Labels in the order the speakers are first heard."""
    return list(dict.fromkeys(turn.speaker for turn in turns))


def speaker_stats(turns: Iterable[Turn]) -> dict[str, SpeakerStats]:
    stats: dict[str, SpeakerStats] = {}
    for turn in turns:
        seen = stats.get(turn.speaker, SpeakerStats(0, 0))
        stats[turn.speaker] = SpeakerStats(
            seen.turns + 1, seen.speaking_ms + turn.end_ms - turn.start_ms
        )
    return stats


def format_timestamp(ms: int) -> str:
    """``HH:MM:SS``, the form used in saved files."""
    seconds = ms // 1000
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def format_clock(ms: int) -> str:
    """``M:SS`` or ``H:MM:SS``, the shorter form used on screen."""
    hours, rest = divmod(ms // 1000, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def render_text(turns: Iterable[Turn], names: Mapping[str, str], *, timestamps: bool) -> str:
    """Render the transcript as it is saved, one turn per line."""
    lines = []
    for turn in turns:
        prefix = f"[{format_timestamp(turn.start_ms)}] " if timestamps else ""
        lines.append(f"{prefix}{display_name(turn.speaker, names)}: {turn.text}\n")
    return "".join(lines)
