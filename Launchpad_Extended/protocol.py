"""Host encoder for ScaleBridge Native: build 483 native indices, 12-bit custom scales, and LED color palettes."""
import colorsys

SCALES = {
    (0, 2, 3, 5, 7, 8, 10): 0,
    (0, 2, 4, 5, 7, 9, 11): 1,
    (0, 2, 3, 5, 7, 9, 10): 2,
    (0, 1, 3, 5, 7, 8, 10): 3,
    (0, 2, 4, 5, 7, 9, 10): 4,
    (0, 2, 3, 5, 7, 9, 11): 5,
    (0, 2, 3, 5, 7, 8, 11): 6,
    (0, 3, 4, 5, 7, 9, 10): 7,
    (0, 3, 5, 6, 7, 10): 8,
    (0, 3, 5, 7, 10): 9,
    (0, 2, 3, 6, 7, 8, 11): 10,
    (0, 2, 3, 6, 7, 9, 10): 11,
    (0, 1, 4, 6, 7, 9, 11): 12,
    (0, 1, 3, 6, 7, 8, 11): 13,
    (0, 2, 4, 6, 8, 10): 14,
    (0, 2, 3, 7, 8): 15,
}

COLOR_TRACK = -1
COLOR_NATIVE = 0
COLOR_BY_DEGREE = 1
COLOR_BY_INTERVAL = 2
COLOR_BY_PITCH_CLASS = 3

SYNC_BIDIRECTIONAL = 'bidirectional'
SYNC_LIVE_MASTER = 'live_master'
SYNC_LAUNCHPAD_MASTER = 'launchpad_master'
SYNC_LOCKED = 'locked'

PLAY_MODE_NATIVE = 'native'
PLAY_MODE_ALWAYS_SCALE = 'always_scale'
PLAY_MODE_ALWAYS_CHROMATIC = 'always_chromatic'
PLAY_MODE_REMEMBER_LAST = 'remember_last'

# Exact 35 Live 13.0b26 scale names keyed by semitone intervals
INTERVALS_TO_LIVE13_NAME = {
    (0, 2, 4, 5, 7, 9, 11): 'Major',
    (0, 2, 3, 5, 7, 8, 10): 'Minor',
    (0, 2, 3, 5, 7, 9, 10): 'Dorian',
    (0, 2, 4, 5, 7, 9, 10): 'Mixolydian',
    (0, 2, 4, 6, 7, 9, 11): 'Lydian',
    (0, 1, 3, 5, 7, 8, 10): 'Phrygian',
    (0, 1, 3, 5, 6, 8, 10): 'Locrian',
    (0, 2, 4, 6, 8, 10): 'Whole Tone',
    (0, 1, 3, 4, 6, 7, 9, 10): 'Half-whole Dim.',
    (0, 2, 3, 5, 6, 8, 9, 11): 'Whole-half Dim.',
    (0, 3, 5, 6, 7, 10): 'Minor Blues',
    (0, 3, 5, 7, 10): 'Minor Pentatonic',
    (0, 2, 4, 7, 9): 'Major Pentatonic',
    (0, 2, 3, 5, 7, 8, 11): 'Harmonic Minor',
    (0, 2, 4, 5, 7, 8, 11): 'Harmonic Major',
    (0, 2, 3, 6, 7, 9, 10): 'Dorian #4',
    (0, 1, 4, 5, 7, 8, 10): 'Phrygian Dominant',
    (0, 2, 3, 5, 7, 9, 11): 'Melodic Minor',
    (0, 2, 4, 6, 8, 9, 11): 'Lydian Augmented',
    (0, 2, 4, 6, 7, 9, 10): 'Lydian Dominant',
    (0, 1, 3, 4, 6, 8, 10): 'Super Locrian',
    (0, 1, 3, 4, 5, 6, 8, 10): '8-Tone Spanish',
    (0, 1, 4, 5, 7, 8, 11): 'Bhairav',
    (0, 2, 3, 6, 7, 8, 11): 'Hungarian Minor',
    (0, 2, 3, 7, 8): 'Hirajoshi',
    (0, 1, 5, 7, 10): 'In-Sen',
    (0, 1, 5, 6, 10): 'Iwato',
    (0, 2, 3, 7, 9): 'Kumoi',
    (0, 1, 3, 7, 8): 'Pelog Selisir',
    (0, 1, 5, 7, 8): 'Pelog Tembung',
    (0, 2, 3, 4, 6, 7, 8, 10, 11): 'Messiaen 3',
    (0, 1, 2, 5, 6, 7, 8, 11): 'Messiaen 4',
    (0, 1, 5, 6, 7, 11): 'Messiaen 5',
    (0, 2, 4, 5, 6, 8, 10, 11): 'Messiaen 6',
    (0, 1, 2, 3, 5, 6, 7, 8, 9, 11): 'Messiaen 7',
}

PALETTE_DEGREE_VIVID = (94, 45, 5, 9, 13, 21, 37, 53, 17, 33, 49, 3)
PALETTE_INTERVAL_VIVID = (94, 57, 45, 5, 9, 13, 60, 21, 33, 37, 49, 53)
PALETTE_ROLI_RAINBOW = (5, 60, 9, 96, 13, 21, 29, 37, 41, 45, 49, 53)

# Build 483 palette anchors: (hue_deg, bright_root_idx, medium_scale_idx)
TRACK_HUE_PAIRS = (
    (0, 4, 6),
    (22, 8, 10),
    (55, 113, 14),
    (85, 16, 18),
    (120, 114, 22),
    (150, 28, 30),
    (175, 32, 34),
    (198, 36, 38),
    (218, 40, 42),
    (240, 115, 46),
    (265, 116, 50),
    (295, 52, 54),
    (335, 56, 58),
)


def _validate_root(root):
    if type(root) is not int or not 0 <= root < 12:
        raise ValueError('unsupported root note')


def _validate_custom_intervals(intervals):
    steps = tuple(intervals)
    if not steps or steps[0] != 0 or any(type(s) is not int or not 0 <= s < 12 for s in steps):
        raise ValueError('unsupported scale intervals')
    if tuple(sorted(set(steps))) != steps:
        raise ValueError('intervals must be strictly increasing')
    extended = steps + (12,)
    if max(b - a for a, b in zip(extended, extended[1:])) > 4:
        raise ValueError('scale gap exceeds 4 semitones')
    return steps


def encode_v1(root, intervals):
    """Encode a stock build-483 scale index into the 9-byte LPS\\x01 SysEx message."""
    _validate_root(root)
    steps = tuple(intervals)
    if steps not in SCALES:
        raise ValueError('unsupported scale or tonic')
    return bytes([240, 125, 76, 80, 83, 1, root, SCALES[steps], 247])


def encode_custom(root, intervals):
    """Encode any 12-TET scale (max cyclic gap <= 4) into the 10-byte LPS\\x02 SysEx message."""
    _validate_root(root)
    steps = _validate_custom_intervals(intervals)
    mask = 0
    for step in steps:
        mask |= 1 << step
    return bytes([240, 125, 76, 80, 83, 2, root, mask & 0x7F, (mask >> 7) & 0x1F, 247])


def encode(root, intervals):
    """Encode root and intervals using LPS\\x01 for native scales or LPS\\x02 otherwise."""
    steps = tuple(intervals)
    if steps in SCALES:
        return encode_v1(root, steps)
    return encode_custom(root, steps)


def encode_palette(mode, colors=None):
    """Encode a Note Mode and Sequencer Play Area LED coloring palette into the 20-byte LPS\\x03 SysEx message."""
    if type(mode) is not int or not 0 <= mode <= 3:
        raise ValueError('unsupported color mode')
    if colors is None:
        if mode == COLOR_NATIVE:
            palette = (0,) * 12
        elif mode == COLOR_BY_DEGREE:
            palette = PALETTE_DEGREE_VIVID
        elif mode == COLOR_BY_INTERVAL:
            palette = PALETTE_INTERVAL_VIVID
        else:
            palette = PALETTE_ROLI_RAINBOW
    else:
        palette = tuple(colors)
        if len(palette) != 12 or any(type(c) is not int or not 0 <= c < 128 for c in palette):
            raise ValueError('palette must contain 12 integers in 0..127')
    return bytes([240, 125, 76, 80, 83, 3, mode, *palette, 247])


def track_color_pair(rgb=None):
    """Map an Ableton track 24-bit RGB integer to a (root_idx, scale_idx) hardware palette pair."""
    value = 0x5080FF if rgb is None else (int(rgb) & 0xFFFFFF)
    r, g, b = (value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF
    h, s, _ = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if s < 0.18:
        return 3, 1
    hue_deg = h * 360.0
    _, root_idx, scale_idx = min(
        TRACK_HUE_PAIRS,
        key=lambda item: min(abs(hue_deg - item[0]), 360.0 - abs(hue_deg - item[0])),
    )
    return root_idx, scale_idx


def encode_track_palette(rgb=None):
    """Encode a ROLI-style track-colored LPS\\x03 palette (bright root + matching scale hue)."""
    root_idx, scale_idx = track_color_pair(rgb)
    return encode_palette(COLOR_BY_DEGREE, (root_idx,) + (scale_idx,) * 11)


def encode_query():
    """Encode the 7-byte LPS\\x05 host query requesting current Launchpad scale state."""
    return bytes([240, 125, 76, 80, 83, 5, 247])


def decode_state(midi_bytes):
    """Decode an 11-byte LPS\\x04 device state frame -> (root, scale_idx|None, intervals) or None."""
    data = tuple(midi_bytes)
    if len(data) != 11 or data[:6] != (240, 125, 76, 80, 83, 4) or data[10] != 247:
        return None
    root, scale_idx, mask_lo7, mask_hi5 = data[6], data[7], data[8], data[9]
    if not 0 <= root < 12:
        return None
    if not (0 <= scale_idx < 16 or scale_idx == 0x7F):
        return None
    if not 0 <= mask_lo7 < 128 or not 0 <= mask_hi5 < 32:
        return None
    mask12 = mask_lo7 | (mask_hi5 << 7)
    if not (mask12 & 1):
        return None
    intervals = tuple(k for k in range(12) if (mask12 >> k) & 1)
    return root, (None if scale_idx == 0x7F else scale_idx), intervals


def resolve_live_scale_name(intervals, live_scales=None):
    """Map semitone intervals to Ableton Live's exact scale_name string, or None."""
    steps = tuple(intervals)
    if live_scales is not None:
        for name, item_steps in live_scales:
            if tuple(item_steps) == steps:
                return str(name)
    return INTERVALS_TO_LIVE13_NAME.get(steps)


def encode_play_mode(scale_mode):
    """Encode Note Mode Chromatic (0) / Scale (1) into the 8-byte LPS\\x06 SysEx message."""
    if type(scale_mode) is not int or scale_mode not in (0, 1):
        raise ValueError('unsupported play mode')
    return bytes([240, 125, 76, 80, 83, 6, scale_mode, 247])


def decode_play_mode(midi_bytes):
    """Decode an 8-byte LPS\\x07 device play mode report -> 0 (Chromatic), 1 (Scale), or None."""
    data = tuple(midi_bytes)
    if len(data) != 8 or data[:6] != (240, 125, 76, 80, 83, 7) or data[7] != 247:
        return None
    if data[6] not in (0, 1):
        return None
    return data[6]
