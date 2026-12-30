from __future__ import annotations

import pytest

from rizzscript.transcript import (
    SpeakerStats,
    Turn,
    format_clock,
    format_timestamp,
    render_text,
    speaker_stats,
    speakers_in,
)


def test_render_without_names(turns: list[Turn]) -> None:
    assert render_text(turns[:1], {}, timestamps=False) == "Speaker A: Morning, Lewis.\n"


def test_names_do_not_touch_the_speech(turns: list[Turn]) -> None:
    text = render_text(turns, {"A": "Dana", "B": " "}, timestamps=True)
    assert text == (
        "[00:00:01] Dana: Morning, Lewis.\n"
        "[00:00:04] Speaker B: Morning, Dana. Speaker A is an odd thing to say.\n"
        "[01:01:01] Dana: It is.\n"
    )


def test_speakers_and_stats(turns: list[Turn]) -> None:
    assert speakers_in(reversed(turns[:2])) == ["B", "A"]
    assert speaker_stats(turns) == {"A": SpeakerStats(2, 7_000), "B": SpeakerStats(1, 4_500)}


@pytest.mark.parametrize(
    ("ms", "stamp", "clock"),
    [(0, "00:00:00", "0:00"), (59_999, "00:00:59", "0:59"), (3_725_000, "01:02:05", "1:02:05")],
)
def test_time_formats(ms: int, stamp: str, clock: str) -> None:
    assert (format_timestamp(ms), format_clock(ms)) == (stamp, clock)
