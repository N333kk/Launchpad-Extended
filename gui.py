# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["keystone-engine==0.9.2","unicorn==2.1.4","mido==1.3.3","python-rtmidi==1.5.8"]
# ///
"""Launchpad Extended v1.0.0 GUI installer (portable EXE on Windows; uv source runner on macOS/Linux/Windows)."""
import ctypes
from pathlib import Path
import queue
import struct
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import install as core

if sys.platform == 'win32':
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def prepare(path):
    if path.stat().st_size != 630829:
        raise ValueError('Choose the original 630,829-byte Pro MK3 build 483 .syx file.')
    patch_file = core.ROOT / 'changes.dat'
    if patch_file.is_file():
        data = bytearray(core.check(path.read_bytes(), core.STOCK, 'original Novation build 483 required'))
        for i, mask in struct.iter_unpack('<IB', patch_file.read_bytes()):
            data[i] ^= mask
        return core.check(bytes(data), core.LAB, 'local build')
    with tempfile.TemporaryDirectory() as tmp:
        image = core.prepare(path, Path(tmp))
        return image.read_bytes()


def packets(image):
    parts = core.check(image, core.LAB, 'transfer image').split(b'\xf7')
    if len(parts) != 14339 or parts.pop() or not all(p.startswith(b'\xf0') and max(p[1:]) < 128 for p in parts):
        raise ValueError('Unexpected SysEx structure')
    return parts


def transfer(midi, port, image, report, delay=time.sleep):
    parts = packets(image)
    if core.boot(midi) != port:
        raise RuntimeError('Target changed. Nothing sent.')
    with midi.open_output(port) as output:
        for i, p in enumerate(parts, 1):
            output.send(midi.Message('sysex', data=p[1:]))
            if i % 100 == 0:
                report(i / len(parts))
            if i < len(parts):
                delay(0.001)
    report(1)
    for _ in range(90):
        delay(1)
        if core.normal_ports_ready(midi):
            return
    raise RuntimeError('Normal ports not confirmed. Do not retry blindly. See recovery instructions.')


BG = '#0d131f'
CARD = '#172031'
CARD_BORDER = '#27354f'
FG = '#f1f5ff'
SOFT = '#bdd0ea'
ACC = '#62e5bc'
BTN_SEC = '#2b3a52'


class Wizard:
    def __init__(self, root):
        self.r = root
        self.busy = False
        self.q = queue.Queue()
        self._icon_img = None
        root.title('Launchpad Extended  ·  Setup v1.0.0')
        root.configure(bg=BG)
        root.resizable(False, False)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self._set_icon(root)

        self.body = tk.Frame(root, bg=BG, padx=30, pady=24)
        self.body.pack()

        head = tk.Frame(self.body, bg=BG)
        head.pack(fill='x')
        grid = tk.Canvas(head, width=44, height=44, bg=BG, highlightthickness=0)
        grid.pack(side='left', padx=(0, 12))
        for i in range(16):
            x, y = i % 4 * 11, i // 4 * 11
            fill = ACC if i in (3, 6, 9, 12) else '#8976fa' if i % 3 == 0 else '#34465d'
            grid.create_rectangle(x, y, x + 8, y + 8, fill=fill, outline='')
        tk.Label(head, text='Launchpad Extended', font=('Segoe UI', 18, 'bold'), bg=BG, fg=FG).pack(side='left')
        tk.Label(head, text='PRO MK3  ·  v1.0.0', font=('Segoe UI', 10, 'bold'), bg=BG, fg=ACC).pack(side='right')

        self.page = tk.Frame(
            self.body, bg=CARD, padx=22, pady=18, highlightthickness=1, highlightbackground=CARD_BORDER
        )
        self.page.pack(fill='x', pady=(20, 14))

        self.foot = tk.Frame(self.body, bg=BG)
        self.foot.pack(fill='x')
        if (core.ROOT / 'Notices.txt').is_file():
            self.btn(self.foot, 'Notices', self.notices, 'left', False)
        self.btn(self.foot, 'Exit', self.close, 'right', False)
        self.first()

    def _set_icon(self, root):
        ico = core.ROOT / 'assets/icon.ico'
        png = core.ROOT / 'assets/icon.png'
        try:
            if sys.platform == 'win32' and ico.is_file():
                root.iconbitmap(default=str(ico))
            elif png.is_file():
                self._icon_img = tk.PhotoImage(file=str(png))
                root.iconphoto(True, self._icon_img)
        except Exception:
            pass

    def close(self):
        if not self.busy:
            self.r.destroy()

    def notices(self):
        w = tk.Toplevel(self.r)
        w.title('Third-party notices')
        t = tk.Text(w, wrap='word', width=80, height=28)
        t.pack()
        notices_path = core.ROOT / 'Notices.txt'
        content = notices_path.read_text(encoding='utf8') if notices_path.is_file() else 'Built from source.'
        t.insert('end', content)
        t.configure(state='disabled')

    def btn(self, parent, text, command, side='right', primary=True):
        b = tk.Button(
            parent,
            text=text,
            command=command,
            bg=ACC if primary else BTN_SEC,
            fg=BG if primary else FG,
            activebackground='#9af1d6' if primary else '#3b4d6b',
            activeforeground=BG if primary else FG,
            relief='flat',
            bd=0,
            font=('Segoe UI', 10, 'bold'),
            padx=15,
            pady=8,
            cursor='hand2',
        )
        b.pack(side=side)
        return b

    def text(self, msg, size=11, color=SOFT):
        l = tk.Label(
            self.page,
            text=msg,
            fg=color,
            bg=CARD,
            justify='left',
            anchor='w',
            font=('Segoe UI', size, 'bold' if size != 11 else 'normal'),
            wraplength=self.width - 12,
        )
        l.pack(fill='x', pady=4)
        return l

    def step(self, n, title):
        for c in self.page.winfo_children():
            c.destroy()
        self.width = int(self.r.winfo_fpixels('1i') * 5.8)
        tk.Frame(self.page, width=self.width, height=1, bg=CARD).pack()
        self.text(f'0{n}   /   04', 10, ACC)
        self.text(title, 17, FG)

    def actions(self):
        f = tk.Frame(self.page, bg=CARD)
        f.pack(fill='x', pady=(18, 2))
        return f

    def first(self):
        self.step(1, 'Choose the original firmware')
        self.text('Novation Launchpad Pro MK3 only  ·  Build 483')
        self.text(
            'Includes all 35 Ableton Live 13 scales, ROLI-style & degree LED colors across Note & Sequencer, '
            'bidirectional sync, and on-device memory for mode, overlaps, root & scale.'
        )
        self.text(
            'Back up your projects and Custom Modes. Close Live and Components. '
            'Your file stays on this PC and is verified offline before touching hardware.'
        )
        f = self.actions()
        self.btn(f, 'Script only', lambda: self.library(None), 'left', False)
        self.btn(f, 'Choose .syx file', self.choose)

    def choose(self):
        p = filedialog.askopenfilename(filetypes=[('Novation firmware', '*.syx')])
        if not p:
            return
        try:
            image = prepare(Path(p))
        except Exception as e:
            return messagebox.showerror('Firmware rejected', str(e))
        self.library(image)

    def library(self, image):
        self.step(2, 'Install the Live Remote Script')
        self.text('Firmware image prepared and verified' if image else 'Script only  ·  No device update', 10, ACC)
        self.text(
            'Select your Ableton User Library folder (not Remote Scripts). '
            'Existing differing scripts are never overwritten.'
        )
        try:
            default = core.library()
        except Exception:
            default = ''
        path = tk.StringVar(value=default)
        tk.Entry(self.page, textvariable=path, font=('Segoe UI', 11), width=30).pack(fill='x', pady=8, ipady=6)

        def browse():
            choice = filedialog.askdirectory()
            if choice:
                path.set(choice)

        def install():
            try:
                folder = Path(path.get().strip().strip('"'))
                if not folder.is_absolute() or folder.name.lower() == 'remote scripts':
                    raise ValueError('Select the User Library folder.')
                core.install_script(folder)
            except Exception as e:
                return messagebox.showerror('Script not installed', str(e))
            if image:
                self.device(image)
            else:
                self.done(False)

        f = self.actions()
        self.btn(f, 'Browse', browse, 'left', False)
        self.btn(f, 'Install script', install)

    def device(self, image):
        self.step(3, 'Connect in bootloader mode')
        self.text('Remote Script installed. No firmware sent yet.', 10, ACC)
        self.text(
            '1. Connect only one Pro MK3. Unplug its USB cable.\n'
            '2. Hold Setup while reconnecting USB.\n'
            '3. Release Setup when Bootloader appears.\n'
            '4. Wait for your OS to detect it, then click Check device.'
        )
        self.text('Keep USB and power stable until the update completes.')

        def detect():
            import mido
            self.confirm(mido, image)

        self.btn(self.actions(), 'Check device', detect)

    def confirm(self, mido, image):
        try:
            port = core.boot(mido)
        except Exception as e:
            return messagebox.showerror('Check MIDI ports', str(e))
        if messagebox.askyesno(
            'Write experimental firmware?',
            f'Target: {port}\nLaunchpad Extended 483 (v1.0.0)  ·  Launchpad Pro MK3\n\n'
            'This replaces the device firmware. Power loss or interruption may prevent startup.\n\n'
            'Write firmware now?',
            default='no',
        ):
            self.run(mido, port, image)

    def run(self, midi, port, image):
        self.busy = True
        self.step(3, 'Updating the Launchpad')
        self.text('Do not unplug USB or shut down this computer.')
        bar = ttk.Progressbar(self.page, maximum=1.0)
        bar.pack(fill='x', pady=14)
        status = self.text('Preparing transfer...')

        def work():
            try:
                transfer(midi, port, image, self.q.put)
            except Exception as e:
                self.q.put(str(e))
            else:
                self.q.put(None)

        def poll():
            while not self.q.empty():
                item = self.q.get()
                if isinstance(item, float):
                    bar['value'] = item
                    status.config(text='Waiting for MIDI ports...' if item == 1 else f'Sending  {item:.0%}')
                else:
                    self.busy = False
                    if item is None:
                        self.done(True)
                    else:
                        self.step(3, 'Update not confirmed')
                        self.text(item)
                        self.text(
                            'Do not repeat a transfer automatically. '
                            'Check the device and consult Novation Components firmware recovery.'
                        )
                    return
            self.r.after(80, poll)

        threading.Thread(target=work).start()
        poll()

    def done(self, device):
        self.step(4, 'Finish in Ableton Live')
        self.text('Normal MIDI ports detected.' if device else 'Script installed. Firmware not changed.', 10, ACC)
        self.text(
            'Start Live. In Link, Tempo & MIDI select Launchpad Extended with Port 3 '
            '(Windows) or the DAW port (macOS/Linux) for both Input and Output.'
        )
        self.text(
            'Verify in Note / Scale: switch Live between C Major, C Minor, and F# Lydian, '
            'or change root/scale on the hardware to test bidirectional sync and flash memory.'
        )


if __name__ == '__main__':
    window = tk.Tk()
    if len(sys.argv) == 4 and sys.argv[1] == '--check-only':
        window.withdraw()
        import mido, mido.backends.rtmidi, rtmidi  # noqa: F401
        mido.Backend('mido.backends.rtmidi', load=True)
        count = len(packets(prepare(Path(sys.argv[2]))))
        app = Wizard(window)
        for screen, arg in [(app.library, None), (app.device, None), (app.done, False)]:
            screen(arg)
            window.update_idletasks()
        with tempfile.TemporaryDirectory() as tmp:
            core.install_script(Path(tmp))
            core.install_script(Path(tmp))
        if not all((core.ROOT / core.SCRIPT_NAME / n).is_file() for n in core.FILES):
            raise RuntimeError('Missing script')
        with Path(sys.argv[3]).open('x', encoding='utf8') as out:
            out.write('GUI OK; verified frames: ' + str(count))
        window.destroy()
    else:
        Wizard(window)
        window.mainloop()
