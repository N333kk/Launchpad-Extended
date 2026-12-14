"""Offline regression tests. No physical MIDI devices opened."""
import unittest
from unittest.mock import MagicMock as Mock, patch
from pathlib import Path
import tempfile
import mido
import gui


class GuiTests(unittest.TestCase):
    def ports(self):
        midi = Mock()
        midi.Message = mido.Message
        midi.get_input_names.side_effect = [['LPProMK3 Bootloader 3'], ['LPProMK3 MIDI'] * 3]
        midi.get_output_names.side_effect = [['LPProMK3 Bootloader 4'], ['LPProMK3 MIDI'] * 3]
        return midi

    def test_bad_image(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'unsupported.syx'
            p.write_bytes(bytes(630829))
            with self.assertRaises(ValueError):
                gui.prepare(p)

    def test_cancel(self):
        w = Mock()
        with patch.object(gui.messagebox, 'askyesno', return_value=False), patch.object(gui.core, 'boot', return_value='dummy'):
            gui.Wizard.confirm(w, None, None)
        w.run.assert_not_called()

    def test_mock_write(self):
        midi = self.ports()
        sends = []
        port = midi.open_output.return_value.__enter__.return_value
        port.send.side_effect = lambda m: sends.append(m.bin())
        progress = []
        with patch.object(gui, 'packets', return_value=[bytes([240, 1, 2]), bytes([240, 3])]):
            gui.transfer(midi, 'LPProMK3 Bootloader 4', b'', progress.append, lambda _: None)
        self.assertEqual(sends, [bytes([240, 1, 2, 247]), bytes([240, 3, 247])])
        self.assertEqual(progress, [1])

    def test_mock_macos_coremidi_ports(self):
        midi = Mock()
        midi.Message = mido.Message
        midi.get_input_names.side_effect = [
            ['Launchpad Pro MK3 LPProMK3 Bootloader'],
            ['Launchpad Pro MK3 LPProMK3 MIDI', 'Launchpad Pro MK3 LPProMK3 DAW', 'Launchpad Pro MK3 LPProMK3 DIN'],
        ]
        midi.get_output_names.side_effect = [
            ['Launchpad Pro MK3 LPProMK3 Bootloader'],
            ['Launchpad Pro MK3 LPProMK3 MIDI', 'Launchpad Pro MK3 LPProMK3 DAW', 'Launchpad Pro MK3 LPProMK3 DIN'],
        ]
        progress = []
        with patch.object(gui, 'packets', return_value=[bytes([240, 1, 2])]):
            gui.transfer(midi, 'Launchpad Pro MK3 LPProMK3 Bootloader', b'', progress.append, lambda _: None)
        self.assertEqual(progress, [1])

    def test_changed_port(self):
        midi = self.ports()
        with patch.object(gui, 'packets', return_value=[]), self.assertRaises(RuntimeError):
            gui.transfer(midi, 'another device', b'', None)
        midi.open_output.assert_not_called()


if __name__ == '__main__':
    unittest.main()
