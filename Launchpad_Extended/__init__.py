"""Launchpad Extended — Native Ableton Live Remote Script for Novation Launchpad Pro MK3."""
import json
import logging
import os
from pathlib import Path
from Launchpad_Pro_MK3.launchpad_pro_mk3 import Launchpad_Pro_MK3
from .protocol import (
    COLOR_BY_DEGREE,
    COLOR_BY_INTERVAL,
    COLOR_BY_PITCH_CLASS,
    COLOR_NATIVE,
    COLOR_TRACK,
    PLAY_MODE_ALWAYS_CHROMATIC,
    PLAY_MODE_ALWAYS_SCALE,
    PLAY_MODE_NATIVE,
    PLAY_MODE_REMEMBER_LAST,
    SYNC_BIDIRECTIONAL,
    SYNC_LAUNCHPAD_MASTER,
    SYNC_LIVE_MASTER,
    SYNC_LOCKED,
    decode_play_mode,
    decode_state,
    encode,
    encode_palette,
    encode_play_mode,
    encode_query,
    encode_track_palette,
    resolve_live_scale_name,
)

_VALID_PLAY_MODES = (
    PLAY_MODE_NATIVE,
    PLAY_MODE_ALWAYS_SCALE,
    PLAY_MODE_ALWAYS_CHROMATIC,
    PLAY_MODE_REMEMBER_LAST,
)
_VALID_SYNC_MODES = (SYNC_BIDIRECTIONAL, SYNC_LIVE_MASTER, SYNC_LAUNCHPAD_MASTER, SYNC_LOCKED)
_VALID_COLOR_MODES = (COLOR_TRACK, COLOR_NATIVE, COLOR_BY_DEGREE, COLOR_BY_INTERVAL, COLOR_BY_PITCH_CLASS)


def create_instance(c_instance):
    return LaunchpadExtended(c_instance=c_instance)


class LaunchpadExtended(Launchpad_Pro_MK3):
    COLOR_MODE = COLOR_TRACK
    COLOR_PALETTE = None
    SYNC_MODE = SYNC_BIDIRECTIONAL
    PLAY_MODE = PLAY_MODE_NATIVE
    DEFAULT_LAST_SCALE_MODE = 1
    PREFS_PATH = None

    _sb_active = False
    _sb_pending = _sb_sent = _sb_palette_sent = None
    _sb_rx_holdoff = 0
    _sb_query_sent = False
    _sb_play_mode_applied = False
    _sb_last_scale_mode = None
    _sb_live_scales = None

    def _prefs_file(self):
        if self.PREFS_PATH is not None:
            return Path(self.PREFS_PATH)
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
        return Path(base) / 'Launchpad-Extended' / 'prefs.json'

    def _load_prefs(self):
        try:
            path = self._prefs_file()
            if not path.is_file() and self.PREFS_PATH is None:
                base = os.environ.get('APPDATA') or os.path.expanduser('~')
                legacy = Path(base) / 'ScaleBridge-Native' / 'prefs.json'
                if legacy.is_file():
                    path = legacy
            if not path.is_file():
                return
            data = json.loads(path.read_text(encoding='utf8'))
            if not isinstance(data, dict):
                return
            if data.get('play_mode') in _VALID_PLAY_MODES:
                self.PLAY_MODE = data['play_mode']
            if data.get('sync_mode') in _VALID_SYNC_MODES:
                self.SYNC_MODE = data['sync_mode']
            if data.get('color_mode') in _VALID_COLOR_MODES:
                self.COLOR_MODE = data['color_mode']
            if data.get('last_scale_mode') in (0, 1):
                self._sb_last_scale_mode = int(data['last_scale_mode'])
        except Exception:
            logging.getLogger(__name__).exception('Launchpad Extended prefs load skipped')

    def _save_last_scale_mode(self, mode):
        self._sb_last_scale_mode = int(mode)
        try:
            path = self._prefs_file()
            data = {}
            if path.is_file():
                try:
                    loaded = json.loads(path.read_text(encoding='utf8'))
                    if isinstance(loaded, dict):
                        data = loaded
                except Exception:
                    data = {}
            data['last_scale_mode'] = self._sb_last_scale_mode
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='utf8')
            tmp.replace(path)
        except Exception:
            logging.getLogger(__name__).exception('Launchpad Extended prefs save skipped')

    def _get_live_scales(self):
        if self._sb_live_scales is not None:
            return self._sb_live_scales
        try:
            import Live
            self._sb_live_scales = tuple(
                (str(name), tuple(steps)) for name, steps in Live.Song.get_all_scales_ordered()
            )
        except Exception:
            self._sb_live_scales = ()
        return self._sb_live_scales

    def on_identified(self, midi_bytes):
        super().on_identified(midi_bytes)
        self._load_prefs()
        self._sb_pending = self._sb_sent = self._sb_palette_sent = None
        self._sb_rx_holdoff = 0
        self._sb_query_sent = False
        self._sb_play_mode_applied = False
        self._sb_active = True
        logging.getLogger(__name__).info('Launchpad Extended identified')

    def port_settings_changed(self):
        self._sb_active = False
        super().port_settings_changed()

    def _handle_incoming_sysex(self, midi_bytes):
        state = decode_state(midi_bytes)
        if state is not None:
            self._handle_device_state(*state)
            return True
        pm = decode_play_mode(midi_bytes)
        if pm is not None:
            self._handle_device_play_mode(pm)
            return True
        return False

    def receive_midi(self, midi_bytes):
        if self._handle_incoming_sysex(midi_bytes):
            return
        super().receive_midi(midi_bytes)

    def process_midi_bytes(self, midi_bytes, midi_processor):
        if self._handle_incoming_sysex(midi_bytes):
            return
        super().process_midi_bytes(midi_bytes, midi_processor)

    def _handle_device_play_mode(self, scale_mode):
        self._save_last_scale_mode(scale_mode)
        logging.getLogger(__name__).info('Launchpad Extended RX play_mode=%s', scale_mode)

    def _handle_device_state(self, root, scale_idx, intervals):
        if not self._sb_active or self.SYNC_MODE not in (SYNC_BIDIRECTIONAL, SYNC_LAUNCHPAD_MASTER):
            logging.getLogger(__name__).info('Launchpad Extended RX ignored (mode=%s)', self.SYNC_MODE)
            return
        try:
            song = self.song
            if int(song.root_note) != root:
                song.root_note = root
            live_name = None
            if scale_idx is not None:
                live_scales = self._get_live_scales() or None
                live_name = resolve_live_scale_name(intervals, live_scales)
                if live_name is not None:
                    if getattr(song, 'scale_name', None) != live_name:
                        song.scale_name = live_name
                else:
                    logging.getLogger(__name__).info(
                        'Launchpad Extended RX root=%s scale_idx=%s (Launchpad-only scale, keeping Live scale)',
                        root,
                        scale_idx,
                    )
            self._sb_rx_holdoff = 3
            try:
                echo_pkt = tuple(encode(int(song.root_note), song.scale_intervals))
            except ValueError:
                echo_pkt = None
            self._sb_sent = echo_pkt
            self._sb_pending = echo_pkt
            logging.getLogger(__name__).info(
                'Launchpad Extended RX root=%s scale_idx=%s live_name=%s',
                root,
                scale_idx,
                live_name,
            )
        except Exception:
            logging.getLogger(__name__).exception('Launchpad Extended RX apply failed')

    def _target_boot_play_mode(self):
        if self.PLAY_MODE == PLAY_MODE_ALWAYS_SCALE:
            return 1
        if self.PLAY_MODE == PLAY_MODE_ALWAYS_CHROMATIC:
            return 0
        if self.PLAY_MODE == PLAY_MODE_REMEMBER_LAST:
            return self.DEFAULT_LAST_SCALE_MODE if self._sb_last_scale_mode is None else self._sb_last_scale_mode
        return None

    def update_display(self):
        super().update_display()
        if not self._sb_active:
            return
        try:
            song = self.song
            if self.COLOR_MODE == COLOR_TRACK:
                track = getattr(getattr(song, 'view', None), 'selected_track', None)
                track_rgb = getattr(track, 'color', None)
                palette_packet = tuple(encode_track_palette(track_rgb))
            else:
                palette_packet = tuple(encode_palette(self.COLOR_MODE, self.COLOR_PALETTE))
            if palette_packet != self._sb_palette_sent:
                if self._send_midi(palette_packet) is not False:
                    self._sb_palette_sent = palette_packet
                    logging.getLogger(__name__).info(
                        'Launchpad Extended TX palette mode=%s root=%s scale=%s',
                        palette_packet[6],
                        palette_packet[7],
                        palette_packet[8],
                    )
            if not self._sb_play_mode_applied:
                target_pm = self._target_boot_play_mode()
                if target_pm is None:
                    self._sb_play_mode_applied = True
                elif self._send_midi(tuple(encode_play_mode(target_pm))) is not False:
                    self._sb_play_mode_applied = True
                    logging.getLogger(__name__).info(
                        'Launchpad Extended TX play_mode=%s (pref=%s)',
                        target_pm,
                        self.PLAY_MODE,
                    )
            if self.SYNC_MODE == SYNC_LOCKED:
                return
            if self.SYNC_MODE == SYNC_LAUNCHPAD_MASTER:
                if not self._sb_query_sent:
                    if self._send_midi(tuple(encode_query())) is not False:
                        self._sb_query_sent = True
                        logging.getLogger(__name__).info('Launchpad Extended TX query')
                return
            if self._sb_rx_holdoff > 0:
                self._sb_rx_holdoff -= 1
                if getattr(song, 'scale_mode', True):
                    try:
                        hold_pkt = tuple(encode(int(song.root_note), song.scale_intervals))
                    except ValueError:
                        hold_pkt = None
                    self._sb_sent = hold_pkt
                    self._sb_pending = hold_pkt
                return
            if not getattr(song, 'scale_mode', True):
                self._sb_pending = self._sb_sent = None
                return
            packet = tuple(encode(int(song.root_note), song.scale_intervals))
            if packet == self._sb_pending and packet != self._sb_sent:
                if self._send_midi(packet) is not False:
                    self._sb_sent = packet
                    if packet[5] == 1:
                        logging.getLogger(__name__).info('Launchpad Extended TX root=%s scale=%s', packet[6], packet[7])
                    else:
                        mask = packet[7] | (packet[8] << 7)
                        logging.getLogger(__name__).info('Launchpad Extended TX root=%s mask=0x%03x', packet[6], mask)
            self._sb_pending = packet
        except ValueError:
            self._sb_pending = self._sb_sent = None
        except Exception:
            self._sb_active = False
            logging.getLogger(__name__).exception('Native sync paused')

