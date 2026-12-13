import tempfile,unittest
from unittest.mock import patch,Mock
from pathlib import Path
import install as i

class Checks(unittest.TestCase):
    def test_device(self):
        m=Mock()
        m.get_input_names.return_value=['LPProMK3 Bootloader 3']
        m.get_output_names.return_value=['LPProMK3 Bootloader 4']
        self.assertEqual(i.boot(m),'LPProMK3 Bootloader 4')
        with patch('builtins.input',return_value='no'):
            i.send(None,m)
        for ports in ([],['Launchpad X Bootloader'],['LPProMK3 Bootloader 4']*2):
            m.get_output_names.return_value=ports
            with self.assertRaises(RuntimeError): i.boot(m)
    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            i.install_script(root)
            i.install_script(root)
            file=root/'Remote Scripts/LPP3_NativeLab/protocol.py'
            file.write_bytes(b'local edits')
            with self.assertRaises(ValueError): i.install_script(root)
            self.assertEqual(file.read_bytes(),b'local edits')
            with self.assertRaises(ValueError): i.prepare(file,root)
    def test_confirmed_simulation(self):
        m=Mock()
        m.get_input_names.side_effect=[['LPProMK3 Bootloader 3']]*2+[['LPProMK3 MIDI']*3]
        m.get_output_names.side_effect=[['LPProMK3 Bootloader 4']]*2+[['LPProMK3 MIDI']*3]
        sender=Mock()
        with tempfile.TemporaryDirectory() as d:
            image=Path(d)/'Lab483/dummy'
            image.parent.mkdir()
            image.write_bytes(b'fixture')
            digest=i.hashlib.sha256(image.read_bytes()).hexdigest()
            with patch('builtins.input',return_value='FLASH 483'), patch.object(i,'LAB',digest), patch.dict(i.sys.modules,flash=sender),patch.object(i.time,'sleep'):
                i.send(image,m)
                sender.send_sysex_file.assert_called_once_with(m,image,'LPProMK3 Bootloader 4',1.0)
if __name__=='__main__':unittest.main()

