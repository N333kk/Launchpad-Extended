"""ScaleBridge Native RC2. Offline, no MIDI access until the device step."""
import queue,struct,sys,threading,time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import install as core

def prepare(path):
    if path.stat().st_size!=630829:raise ValueError('Choose the original 630,829-byte Pro MK3 build 483 .syx file.')
    data=bytearray(core.check(path.read_bytes(),core.STOCK,'original Novation build 483 required'))
    for i,mask in struct.iter_unpack('<IB',(core.ROOT/'changes.dat').read_bytes()):
        data[i]^=mask
    return core.check(bytes(data),core.LAB,'local build')

def packets(image):
    parts=core.check(image,core.LAB,'transfer image').split(b'\xf7')
    if len(parts)!=14339 or parts.pop() or not all(p.startswith(b'\xf0') and max(p[1:])<128 for p in parts):
        raise ValueError('Unexpected SysEx structure')
    return parts

def transfer(midi,port,image,report,delay=time.sleep):
    parts=packets(image)
    if core.boot(midi)!=port:raise RuntimeError('Target changed. Nothing sent.')
    with midi.open_output(port) as output:
        for i,p in enumerate(parts,1):
            output.send(midi.Message('sysex',data=p[1:]))
            if i%100==0:report(i/len(parts))
            if i<len(parts):delay(.001)
    report(1)
    for _ in range(90):
        delay(1)
        if all(sum('LPProMK3 MIDI' in n for n in group)>=3 for group in
               (midi.get_input_names(),midi.get_output_names())):return
    raise RuntimeError('Normal ports not confirmed. Do not retry blindly. See recovery instructions.')

BG='#101521'
CARD='#1b2435'
FG='#f1f5ff'
SOFT='#bbc8dd'
ACC='#62e5bc'
class Wizard:
    def __init__(self,root):
        self.r=root
        self.busy=False
        self.q=queue.Queue()
        root.title('ScaleBridge Native   /   Windows Setup')
        root.configure(bg=BG)
        root.resizable(False,False)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.body=tk.Frame(root,bg=BG,padx=30,pady=23)
        self.body.pack()
        head=tk.Frame(self.body,bg=BG)
        head.pack(fill='x')
        grid=tk.Canvas(head,width=44,height=44,bg=BG,highlightthickness=0)
        grid.pack(side='left',padx=(0,12))
        for i in range(16):
            x,y=i%4*11,i//4*11
            grid.create_rectangle(x,y,x+8,y+8,fill=ACC if i in (3,6,9,12) else '#8976fa' if i%3==0 else '#34465d',outline='')
        tk.Label(head,text='ScaleBridge Native',font=('Segoe UI',18,'bold'),bg=BG,fg=FG).pack(side='left')
        tk.Label(head,text='PRO MK3   /   RC2',font=('Segoe UI',10,'bold'),bg=BG,fg=ACC).pack(side='right')
        self.page=tk.Frame(self.body,bg=CARD,padx=22,pady=18)
        self.page.pack(fill='x',pady=(20,12))
        self.foot=tk.Frame(self.body,bg=BG)
        self.foot.pack(fill='x')
        self.btn(self.foot,'Notices',self.notices,'left',False)
        self.btn(self.foot,'Exit',self.close,'right',False)
        self.first()

    def close(self):
        if not self.busy:self.r.destroy()

    def notices(self):
        w=tk.Toplevel(self.r)
        w.title('Third-party notices')
        t=tk.Text(w,wrap='word',width=80,height=28)
        t.pack()
        t.insert('end',(core.ROOT/'Notices.txt').read_text(encoding='utf8'))
        t.configure(state='disabled')

    def btn(self,parent,text,command,side='right',primary=True):
        b=tk.Button(parent,text=text,command=command,bg=ACC if primary else '#314057',
            fg=BG if primary else FG,activebackground='#9af1d6',relief='flat',bd=0,
            font=('Segoe UI',10,'bold'),padx=14,pady=8,cursor='hand2')
        b.pack(side=side)
        return b

    def text(self,msg,size=11,color=SOFT):
        l=tk.Label(self.page,text=msg,fg=color,bg=CARD,justify='left',anchor='w',
            font=('Segoe UI',size,'bold' if size!=11 else 'normal'),wraplength=self.width-12)
        l.pack(fill='x',pady=4)
        return l

    def step(self,n,title):
        for c in self.page.winfo_children():c.destroy()
        self.width=int(self.r.winfo_fpixels('1i')*5.7)
        tk.Frame(self.page,width=self.width,height=1,bg=CARD).pack()
        self.text('0'+str(n)+'   /   04',10,ACC)
        self.text(title,17,FG)

    def actions(self):
        f=tk.Frame(self.page,bg=CARD)
        f.pack(fill='x',pady=(17,2))
        return f

    def first(self):
        self.step(1,'Choose the original firmware')
        self.text('Novation Launchpad Pro MK3 only  /  Build 483')
        self.text('Back up your projects and Custom Modes. Close Live and Components. An interrupted or failed firmware update may prevent startup.')
        self.text('Your file stays on this PC. Verification does not write to the device.')
        f=self.actions()
        self.btn(f,'Script only',lambda:self.library(None),'left',False)
        self.btn(f,'Choose .syx file',self.choose)

    def choose(self):
        p=filedialog.askopenfilename(filetypes=[('Novation firmware','*.syx')])
        if not p:return
        try:image=prepare(Path(p))
        except Exception as e:return messagebox.showerror('Firmware rejected',str(e))
        self.library(image)

    def library(self,image):
        self.step(2,'Install the Live Remote Script')
        self.text('Original and built images verified' if image else 'Script only  /  No device update',10,ACC)
        self.text('Select the Ableton User Library, not its Remote Scripts folder. Differing installations are never overwritten.')
        try:default=core.library()
        except Exception:default=''
        path=tk.StringVar(value=default)
        tk.Entry(self.page,textvariable=path,font=('Segoe UI',11),width=30).pack(fill='x',pady=8,ipady=6)
        def browse():
            choice=filedialog.askdirectory()
            if choice:path.set(choice)
        def install():
            try:
                folder=Path(path.get().strip().strip('"'))
                if not folder.is_absolute() or folder.name.lower()=='remote scripts':raise ValueError('Select the User Library folder.')
                core.install_script(folder)
            except Exception as e:return messagebox.showerror('Script not installed',str(e))
            if image:self.device(image)
            else:self.done(False)
        f=self.actions()
        self.btn(f,'Browse',browse,'left',False)
        self.btn(f,'Install script',install)

    def device(self,image):
        self.step(3,'Connect in bootloader mode')
        self.text('Remote Script installed. No firmware sent yet.',10,ACC)
        self.text('1. Connect only one Pro MK3. Unplug its USB cable.\n2. Hold Setup while reconnecting USB.\n3. Release Setup when bootloader mode appears.\n4. Wait for Windows, then check the device.')
        self.text('Keep USB and computer power stable until the update finishes.')
        def detect():
            import mido
            self.confirm(mido,image)
        self.btn(self.actions(),'Check device',detect)

    def confirm(self,mido,image):
        try:
            port=core.boot(mido)
        except Exception as e:return messagebox.showerror('Check MIDI ports',str(e))
        if messagebox.askyesno('Write experimental firmware?',
            'Target: '+port+'\nScaleBridge 483 LAB  /  Launchpad Pro MK3\n\nThis replaces the device firmware. Failure may prevent startup. Recovery is not guaranteed.\n\nWrite firmware now?',default='no'):
            self.run(mido,port,image)

    def run(self,midi,port,image):
        self.busy=True
        self.step(3,'Updating the Launchpad')
        self.text('Do not unplug USB or shut down this PC.')
        bar=ttk.Progressbar(self.page,maximum=1.0)
        bar.pack(fill='x',pady=14)
        status=self.text('Preparing transfer...')
        def work():
            try:transfer(midi,port,image,self.q.put)
            except Exception as e:self.q.put(str(e))
            else:self.q.put(None)
        def poll():
            while not self.q.empty():
                item=self.q.get()
                if isinstance(item,float):
                    bar['value']=item
                    status.config(text='Waiting for MIDI ports...' if item==1 else 'Sending  {0:.0%}'.format(item))
                else:
                    self.busy=False
                    if item is None:self.done(True)
                    else:
                        self.step(3,'Update not confirmed')
                        self.text(item)
                        self.text('Do not repeat a transfer automatically. Check the device and consult Novation Components firmware recovery.')
                    return
            self.r.after(80,poll)
        threading.Thread(target=work).start()
        poll()

    def done(self,device):
        self.step(4,'Finish in Ableton Live')
        self.text('Normal MIDI ports detected.' if device else 'Script installed. Firmware not changed.',10,ACC)
        self.text('Start Live. In Link, Tempo & MIDI select LPP3 NativeLab with Port 3 for both input and output. Use the main MIDI input for notes.')
        self.text('Verify in Note / Scale: switch Live from C major to C minor. E, A and B should move down one semitone. Port detection alone does not confirm the update.')

if __name__=='__main__':
    window=tk.Tk()
    if len(sys.argv)==4 and sys.argv[1]=='--check-only':
        window.withdraw()
        import mido, mido.backends.rtmidi, rtmidi
        mido.Backend("mido.backends.rtmidi",load=True)
        count=len(packets(prepare(Path(sys.argv[2]))))
        app=Wizard(window)
        for screen,arg in [(app.library,None),(app.device,None),(app.done,False)]:
            screen(arg)
            window.update_idletasks()
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            core.install_script(Path(tmp))
            core.install_script(Path(tmp))
        if not all((core.ROOT/'LPP3_NativeLab'/n).is_file() for n in core.FILES):raise RuntimeError('Missing script')
        with Path(sys.argv[3]).open('x') as out:out.write('GUI OK; verified frames: '+str(count))
        window.destroy()
    else:
        Wizard(window)
        window.mainloop()
