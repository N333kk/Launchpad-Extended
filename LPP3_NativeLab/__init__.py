"""Lab candidate only. Uses the official surface, not a Custom or Session layer."""
import logging
from Launchpad_Pro_MK3.launchpad_pro_mk3 import Launchpad_Pro_MK3
from .protocol import (
    COLOR_TRACK,
    SYNC_BIDIRECTIONAL,
    SYNC_LAUNCHPAD_MASTER,
    SYNC_LIVE_MASTER,
    SYNC_LOCKED,
    decode_state,
    encode,
    encode_palette,
    encode_query,
    encode_track_palette,
    resolve_live_scale_name,
)


def create_instance(c_instance):
    return Native(c_instance=c_instance)


class Native(Launchpad_Pro_MK3):
    COLOR_MODE = COLOR_TRACK
    COLOR_PALETTE = None
    SYNC_MODE = SYNC_BIDIRECTIONAL

    _sb_active = False
    _sb_pending = _sb_sent = _sb_palette_sent = None
    _sb_rx_holdoff = 0
    _sb_query_sent = False
    _sb_live_scales = None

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
        self._sb_pending = self._sb_sent = self._sb_palette_sent = None
        self._sb_rx_holdoff = 0
        self._sb_query_sent = False
        self._sb_active = True
        logging.getLogger(__name__).info('NativeLab identified')

    def port_settings_changed(self):
        self._sb_active = False
        super().port_settings_changed()

    def receive_midi(self, midi_bytes):
        state = decode_state(midi_bytes)
        if state is not None:
            self._handle_device_state(*state)
            return
        super().receive_midi(midi_bytes)

    def process_midi_bytes(self, midi_bytes, midi_processor):
        state = decode_state(midi_bytes)
        if state is not None:
            self._handle_device_state(*state)
            return
        super().process_midi_bytes(midi_bytes, midi_processor)

    def _handle_device_state(self, root, scale_idx, intervals):
        if not self._sb_active or self.SYNC_MODE not in (SYNC_BIDIRECTIONAL, SYNC_LAUNCHPAD_MASTER):
            logging.getLogger(__name__).info('NativeLab RX ignored (mode=%s)', self.SYNC_MODE)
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
                        'NativeLab RX root=%s scale_idx=%s (Launchpad-only scale, keeping Live scale)',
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
                'NativeLab RX root=%s scale_idx=%s live_name=%s',
                root,
                scale_idx,
                live_name,
            )
        except Exception:
            logging.getLogger(__name__).exception('NativeLab RX apply failed')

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
                        'NativeLab TX palette mode=%s root=%s scale=%s',
                        palette_packet[6],
                        palette_packet[7],
                        palette_packet[8],
                    )
            if self.SYNC_MODE == SYNC_LOCKED:
                return
            if self.SYNC_MODE == SYNC_LAUNCHPAD_MASTER:
                if not self._sb_query_sent:
                    if self._send_midi(tuple(encode_query())) is not False:
                        self._sb_query_sent = True
                        logging.getLogger(__name__).info('NativeLab TX query')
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
                        logging.getLogger(__name__).info('NativeLab TX root=%s scale=%s', packet[6], packet[7])
                    else:
                        mask = packet[7] | (packet[8] << 7)
                        logging.getLogger(__name__).info('NativeLab TX root=%s mask=0x%03x', packet[6], mask)
            self._sb_pending = packet
        except ValueError:
            self._sb_pending = self._sb_sent = None
        except Exception:
            self._sb_active = False
            logging.getLogger(__name__).exception('Native sync paused')

