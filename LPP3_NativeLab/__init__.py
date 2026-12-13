"""Lab candidate only. Uses the official surface, not a Custom or Session layer."""
import logging
from Launchpad_Pro_MK3.launchpad_pro_mk3 import Launchpad_Pro_MK3
from .protocol import encode

def create_instance(c_instance):
    return Native(c_instance=c_instance)

class Native(Launchpad_Pro_MK3):
    _sb_active=False
    _sb_pending=_sb_sent=None

    def on_identified(self,midi_bytes):
        super().on_identified(midi_bytes)
        self._sb_pending=self._sb_sent=None
        self._sb_active=True
        logging.getLogger(__name__).info('NativeLab identified')

    def port_settings_changed(self):
        self._sb_active=False
        super().port_settings_changed()

    def update_display(self):
        super().update_display()
        if not self._sb_active:
            return
        try:
            song=self.song
            if not getattr(song,'scale_mode',True):
                self._sb_pending=self._sb_sent=None
                return
            packet=tuple(encode(int(song.root_note),song.scale_intervals))
            if packet==self._sb_pending and packet!=self._sb_sent:
                if self._send_midi(packet) is not False:
                    self._sb_sent=packet
                    logging.getLogger(__name__).info('NativeLab TX root=%s scale=%s',packet[6],packet[7])
            self._sb_pending=packet
        except ValueError:
            self._sb_pending=self._sb_sent=None
        except Exception:
            self._sb_active=False
            logging.getLogger(__name__).exception('Native sync paused')

