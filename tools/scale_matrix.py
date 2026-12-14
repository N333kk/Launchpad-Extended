"""Offline compatibility matrix and encoding utilities for Ableton Live 13 scales.

LIVE13_SCALES contains the exact 35 ordered (name, intervals) definitions
extracted from Ableton Live 13 Beta (13.0b26) via Live.Song.get_all_scales_ordered().
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'Launchpad_Extended'))
from protocol import SCALES as NATIVE_SCALES  # noqa: E402

# Ordered list matching Live.Song.get_all_scales_ordered() in Live 13.0b26.
LIVE13_SCALES: tuple[tuple[str, tuple[int, ...]], ...] = (
    ('Major', (0, 2, 4, 5, 7, 9, 11)),
    ('Minor', (0, 2, 3, 5, 7, 8, 10)),
    ('Dorian', (0, 2, 3, 5, 7, 9, 10)),
    ('Mixolydian', (0, 2, 4, 5, 7, 9, 10)),
    ('Lydian', (0, 2, 4, 6, 7, 9, 11)),
    ('Phrygian', (0, 1, 3, 5, 7, 8, 10)),
    ('Locrian', (0, 1, 3, 5, 6, 8, 10)),
    ('Whole Tone', (0, 2, 4, 6, 8, 10)),
    ('Half-whole Dim.', (0, 1, 3, 4, 6, 7, 9, 10)),
    ('Whole-half Dim.', (0, 2, 3, 5, 6, 8, 9, 11)),
    ('Minor Blues', (0, 3, 5, 6, 7, 10)),
    ('Minor Pentatonic', (0, 3, 5, 7, 10)),
    ('Major Pentatonic', (0, 2, 4, 7, 9)),
    ('Harmonic Minor', (0, 2, 3, 5, 7, 8, 11)),
    ('Harmonic Major', (0, 2, 4, 5, 7, 8, 11)),
    ('Dorian #4', (0, 2, 3, 6, 7, 9, 10)),
    ('Phrygian Dominant', (0, 1, 4, 5, 7, 8, 10)),
    ('Melodic Minor', (0, 2, 3, 5, 7, 9, 11)),
    ('Lydian Augmented', (0, 2, 4, 6, 8, 9, 11)),
    ('Lydian Dominant', (0, 2, 4, 6, 7, 9, 10)),
    ('Super Locrian', (0, 1, 3, 4, 6, 8, 10)),
    ('8-Tone Spanish', (0, 1, 3, 4, 5, 6, 8, 10)),
    ('Bhairav', (0, 1, 4, 5, 7, 8, 11)),
    ('Hungarian Minor', (0, 2, 3, 6, 7, 8, 11)),
    ('Hirajoshi', (0, 2, 3, 7, 8)),
    ('In-Sen', (0, 1, 5, 7, 10)),
    ('Iwato', (0, 1, 5, 6, 10)),
    ('Kumoi', (0, 2, 3, 7, 9)),
    ('Pelog Selisir', (0, 1, 3, 7, 8)),
    ('Pelog Tembung', (0, 1, 5, 7, 8)),
    ('Messiaen 3', (0, 2, 3, 4, 6, 7, 8, 10, 11)),
    ('Messiaen 4', (0, 1, 2, 5, 6, 7, 8, 11)),
    ('Messiaen 5', (0, 1, 5, 6, 7, 11)),
    ('Messiaen 6', (0, 2, 4, 5, 6, 8, 10, 11)),
    ('Messiaen 7', (0, 1, 2, 3, 5, 6, 7, 8, 9, 11)),
)

# Native indices physically confirmed on hardware with Ableton Live 13.0b26.
PHYSICALLY_VERIFIED_NATIVE_INDICES: frozenset[int] = frozenset({0, 1, 2})

LPP3_ONLY_NOTES: dict[int, str] = {
    7: 'Build 483 anomaly: 7-note pattern (documented elsewhere as 8-note Bebop Dorian)',
    12: 'Marva (no matching scale in Live 13 built-in list)',
    13: 'Todi (no matching scale in Live 13 built-in list)',
}


@dataclass(frozen=True)
class MatrixRow:
    live_index: int
    name: str
    intervals: tuple[int, ...]
    note_count: int
    max_gap: int
    mask13: int
    scaler_word: int
    native_index: int | None
    status: str


def validate_intervals(intervals: tuple[int, ...]) -> tuple[int, ...]:
    steps = tuple(intervals)
    if not steps or steps[0] != 0 or any(not isinstance(s, int) or not 0 <= s < 12 for s in steps):
        raise ValueError(f'Invalid scale intervals: {intervals!r}')
    if tuple(sorted(set(steps))) != steps:
        raise ValueError(f'Intervals must be strictly increasing: {intervals!r}')
    return steps


def intervals_to_mask13(intervals: tuple[int, ...]) -> int:
    """Return the 13-bit mask used by Launchpad Pro MK3 views (bits 0..11 + octave bit 12)."""
    steps = validate_intervals(intervals)
    mask = 1 << 12
    for step in steps:
        mask |= 1 << step
    return mask


def max_semitone_gap(intervals: tuple[int, ...]) -> int:
    """Return the largest cyclic step (in semitones) across the octave."""
    steps = validate_intervals(intervals)
    extended = (*steps, 12)
    return max(b - a for a, b in zip(extended, extended[1:]))


def intervals_to_scaler_word(intervals: tuple[int, ...]) -> int:
    """Encode a 12-TET scale into firmware 483's 24-bit 2-bit-per-semitone Scaler word.

    Codes per semitone k in 0..11:
      0 -> k is in the scale
      1 -> snap down 1 semitone ((k - 1) % 12 is in the scale)
      2 -> snap up 1 semitone ((k + 1) % 12 is in the scale)
      3 -> snap up 2 semitones ((k + 2) % 12 is in the scale)
    Raises ValueError if any semitone gap exceeds 4 semitones.
    """
    steps = set(validate_intervals(intervals))
    word = 0
    for semitone in range(12):
        if semitone in steps:
            code = 0
        elif (semitone - 1) % 12 in steps:
            code = 1
        elif (semitone + 1) % 12 in steps:
            code = 2
        elif (semitone + 2) % 12 in steps:
            code = 3
        else:
            raise ValueError(f'Gap > 4 semitones at semitone {semitone} for {sorted(steps)}')
        word |= code << (2 * semitone)
    return word


def build_matrix() -> list[MatrixRow]:
    rows: list[MatrixRow] = []
    for idx, (name, intervals) in enumerate(LIVE13_SCALES, start=1):
        steps = validate_intervals(intervals)
        native_idx = NATIVE_SCALES.get(steps)
        if native_idx in PHYSICALLY_VERIFIED_NATIVE_INDICES:
            status = 'Compatible (physically verified)'
        elif native_idx is not None:
            status = 'Compatible (emulated; pending physical validation)'
        elif len(steps) <= 7:
            status = 'Incompatible (Tier 1: 5-7 notes)'
        else:
            status = 'Incompatible (Tier 2: 8-10 notes)'
        rows.append(
            MatrixRow(
                live_index=idx,
                name=name,
                intervals=steps,
                note_count=len(steps),
                max_gap=max_semitone_gap(steps),
                mask13=intervals_to_mask13(steps),
                scaler_word=intervals_to_scaler_word(steps),
                native_index=native_idx,
                status=status,
            )
        )
    return rows


def lpp3_only_scales() -> list[tuple[int, tuple[int, ...], str]]:
    live_sets = {iv for _, iv in LIVE13_SCALES}
    extras: list[tuple[int, tuple[int, ...], str]] = []
    for iv, native_idx in sorted(NATIVE_SCALES.items(), key=lambda item: item[1]):
        if iv not in live_sets:
            extras.append((native_idx, iv, LPP3_ONLY_NOTES.get(native_idx, 'No Live 13 match')))
    return extras


def render_markdown() -> str:
    rows = build_matrix()
    lines = [
        '| # | Live 13 Scale | Notes | Max Gap | Intervals | 13-bit Mask | Scaler Word | 483 Idx | Status |',
        '| ---: | --- | ---: | ---: | --- | --- | --- | ---: | --- |',
    ]
    for r in rows:
        idx_str = str(r.native_index) if r.native_index is not None else '—'
        iv_str = ', '.join(str(x) for x in r.intervals)
        lines.append(
            f'| {r.live_index} | {r.name} | {r.note_count} | {r.max_gap} | `{iv_str}` '
            f'| `0x{r.mask13:04x}` | `0x{r.scaler_word:06x}` | {idx_str} | {r.status} |'
        )
    return '\n'.join(lines)


if __name__ == '__main__':
    print(render_markdown())
