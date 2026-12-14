from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import install as i


class Checks(unittest.TestCase):
    def test_device_cross_platform(self):
        m = Mock()
        for boot_in, boot_out, norm_ports in (
            ('LPProMK3 Bootloader 3', 'LPProMK3 Bootloader 4', ['LPProMK3 MIDI'] * 3),
            (
                'Launchpad Pro MK3 LPProMK3 Bootloader',
                'Launchpad Pro MK3 LPProMK3 Bootloader',
                ['Launchpad Pro MK3 LPProMK3 MIDI', 'Launchpad Pro MK3 LPProMK3 DAW', 'Launchpad Pro MK3 LPProMK3 DIN'],
            ),
            (
                'Launchpad Pro MK3 LPProMK3 Bootloader MIDI 1',
                'Launchpad Pro MK3 LPProMK3 Bootloader MIDI 1',
                ['LPProMK3 MIDI 24:0', 'LPProMK3 MIDI 24:1', 'LPProMK3 MIDI 24:2'],
            ),
        ):
            m.get_input_names.return_value = [boot_in]
            m.get_output_names.return_value = [boot_out]
            self.assertEqual(i.boot(m), boot_out)
            self.assertFalse(i.normal_ports_ready(m))
            m.get_input_names.return_value = norm_ports
            m.get_output_names.return_value = norm_ports
            self.assertTrue(i.normal_ports_ready(m))

        m.get_input_names.return_value = ['LPProMK3 Bootloader 3']
        m.get_output_names.return_value = ['LPProMK3 Bootloader 4']
        with patch('builtins.input', return_value='no'):
            i.send(None, m)
        for ports in ([], ['Launchpad X Bootloader'], ['LPProMK3 Bootloader 4'] * 2):
            m.get_output_names.return_value = ports
            with self.assertRaises(RuntimeError):
                i.boot(m)

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            i.install_script(root)
            i.install_script(root)
            file = root / 'Remote Scripts/Launchpad_Extended/protocol.py'
            file.write_bytes(b'local edits')
            with self.assertRaises(ValueError):
                i.install_script(root)
            self.assertEqual(file.read_bytes(), b'local edits')
            with self.assertRaises(ValueError):
                i.prepare(file, root)

    def test_library_detection_win_and_darwin(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            cfg_dir = base / 'Ableton/Live 13.0b26/Preferences'
            cfg_dir.mkdir(parents=True)
            cfg = cfg_dir / 'Library.cfg'
            cfg.write_text(
                '<Ableton><UserLibrary><LibraryProject>'
                '<ProjectPath Value="D:/Audio"/>'
                '<ProjectName Value="User Library"/>'
                '</LibraryProject></UserLibrary></Ableton>',
                encoding='utf8',
            )
            with patch.object(i.sys, 'platform', 'win32'), patch.dict(i.os.environ, {'APPDATA': str(base)}):
                self.assertEqual(Path(i.library()), Path('D:/Audio/User Library'))

            mac_lib = base / 'Music/Ableton/User Library'
            mac_lib.mkdir(parents=True)
            with patch.object(i.sys, 'platform', 'darwin'), patch('install.Path.home', return_value=base):
                self.assertEqual(Path(i.library()), mac_lib)

    def test_confirmed_simulation(self):
        m = Mock()
        m.get_input_names.side_effect = [['LPProMK3 Bootloader 3']] * 2 + [['LPProMK3 MIDI'] * 3]
        m.get_output_names.side_effect = [['LPProMK3 Bootloader 4']] * 2 + [['LPProMK3 MIDI'] * 3]
        sender = Mock()
        with tempfile.TemporaryDirectory() as d:
            image = Path(d) / 'Lab483/dummy'
            image.parent.mkdir()
            image.write_bytes(b'fixture')
            digest = i.hashlib.sha256(image.read_bytes()).hexdigest()
            with (
                patch('builtins.input', return_value='FLASH 483'),
                patch.object(i, 'LAB', digest),
                patch.dict(i.sys.modules, flash=sender),
                patch.object(i.time, 'sleep'),
            ):
                i.send(image, m)
                sender.send_sysex_file.assert_called_once_with(m, image, 'LPProMK3 Bootloader 4', 1.0)


if __name__ == '__main__':
    unittest.main()
