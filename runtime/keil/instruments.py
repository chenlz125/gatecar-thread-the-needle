"""Bounded local telemetry reader. No automatic port selection or reconnection."""
import base64
import collections
from importlib.util import spec_from_file_location, module_from_spec
import math
from pathlib import Path
import re
import threading
import time

BAUD=(9600,19200,38400,57600,115200,230400,460800,921600,1000000,1500000,2000000)
LIMIT=102464
_spec=spec_from_file_location('needle_nt1',Path(__file__).with_name('nt1.py'))
nt1=module_from_spec(_spec)
_spec.loader.exec_module(nt1)

def ports():
    try:
        from serial.tools import list_ports
        return sorted({p.device for p in list_ports.comports() if re.fullmatch(r'COM[1-9][0-9]{0,4}',p.device)})
    except (ImportError,OSError):
        return []

def open_port(port,baud):
    import serial
    # Set control line preferences before opening. Some USB adapters can reset on open.
    device=serial.Serial(port=None,baudrate=baud,timeout=.045,write_timeout=.1,rtscts=False,dsrdtr=False)
    device.dtr=False
    device.rts=False
    device.port=port
    device.open()
    return device

class Demo:
    """Exercise the identical byte decoder with generated data and a repeatable gap."""
    def __init__(self):
        self.n=0
        self.next=time.monotonic()
        self.board=nt1.Bench()
    def write(self,message):
        return self.board.write(message)
    def read(self,limit):
        time.sleep(max(0,min(.02,self.next-time.monotonic())))
        i=self.n
        self.n+=1
        self.next+=.02
        t=i*20
        a=math.sin(i/18)
        if i%120==48:return b''
        line=f'GC1,{i},{t},{1-a*.2:.3f},{1+a*.2:.3f},{a*45:.2f},{7.6-a*.12:.3f},{int(420-80*a)},{int(420+80*a)}\n'
        if i%4==0:
            edge=int(40-14*a)
            image=bytes(227 if abs(x-edge)<3 and y>8 or 7<y<11 and abs(x-edge)<15 else 28 for y in range(60) for x in range(80))
            line+='GV1,'+str(t)+',80,60,gray8,'+base64.b64encode(image).decode('ascii')+'\n'
        return self.board.read(i)+line.encode('ascii')
    def close(self):pass

class Link:
    idle=5.0
    def __init__(self,opener=open_port,ports=ports):
        self.opener,self.ports=opener,ports
        self.lock=threading.RLock()
        self.lifecycle=threading.Lock()
        self.stop_event=threading.Event()
        self.thread=None
        self._reset()
    def _reset(self):
        self.device=None
        self.channel=nt1.Channel()
        self.lines=collections.deque()
        self.queued=self.bad=self.dropped=self.total=0
        self.connected=self.demo=False
        self.error=''
        self.last=time.monotonic()
    def request(self,d):
        op=d.get('op')
        if op=='ports':return {'ports':self.ports(),'rates':BAUD}
        if op=='start':return self.start(d.get('port'),d.get('baud'),binary=d.get('binary') is True)
        if op=='stop':self.stop();return self.poll()
        if op=='poll':return self.poll()
        if op in ('prepare-param','commit-param','cancel-param'):
            with self.lock:
                if (not self.connected or not self.device or self.binary or self.stop_event.is_set()
                        or time.monotonic()-self.last>self.idle):
                    raise ValueError('需要当前已连接的 NT1 文本设备')
                return self.channel.request(d,self.device)
        raise ValueError('未支持的串口操作')
    def start(self,port,baud,binary=False):
        with self.lifecycle:
            if self.thread and self.thread.is_alive():raise ValueError('请先断开当前串口')
            demo=port=='@demo'
            if type(baud)!=int or baud not in BAUD or (not demo and port not in self.ports()):
                raise ValueError('请刷新并选择本机串口与波特率')
            try:device=Demo() if demo else self.opener(port,baud)
            except Exception as exc:raise ValueError('串口不可用，请检查驱动和端口占用。') from exc
            with self.lock:
                self._reset()
                self.device=device
                self.stop_event.clear()
                self.demo=demo
                self.binary=binary and not demo
                self.connected=True
                self.thread=threading.Thread(target=self._reader,args=(device,),daemon=True,name='Needle-instruments')
                self.thread.start()
                return {'connected':True,'demo':demo,'readonly':True}
    def stop(self):
        with self.lifecycle:
            self.stop_event.set()
            if self.thread:self.thread.join(timeout=.5)
    def poll(self):
        with self.lock:
            self.last=time.monotonic()
            n=0
            batch=[]
            while self.lines and n<300000 and len(batch)<1500:
                line=self.lines.popleft()
                n+=len(line)
                batch.append(line)
            self.queued-=n
            status=self.channel.snapshot()
            return dict(connected=self.connected,lines=batch,dropped=self.dropped,bad=self.bad,
                        total=self.total,readonly=not status['armed'],tuning=status,demo=self.demo,error=self.error)
    def _line(self,line):
        if not line:return
        if not self.binary and line.startswith(b'NT1,'):
            self.channel.receive(line)
            return
        try:text=line.decode('utf-8')
        except UnicodeError:
            self.bad+=1
            return
        while self.lines and (len(self.lines)>=10000 or self.queued+len(text)>2_000_000):
            self.queued-=len(self.lines.popleft())
            self.dropped+=1
        self.queued+=len(text)
        self.lines.append(text)
        self.total+=1
    def _reader(self,device):
        fragment=b''
        skip=False
        try:
            while not self.stop_event.is_set():
                if time.monotonic()-self.last>self.idle:
                    self.error='监看超时，已断开'
                    break
                chunk=device.read(16384)
                if not chunk:continue
                if self.binary:
                    with self.lock:self._line(base64.b64encode(chunk))
                    continue
                blocks=chunk.split(b'\n')
                with self.lock:
                    for i,part in enumerate(blocks):
                        if not skip:
                            if len(fragment)+len(part)>LIMIT:
                                skip=True
                                self.bad+=1
                            else:fragment+=part
                        if i<len(blocks)-1:
                            if not skip:self._line(fragment.rstrip(b'\r'))
                            fragment=b''
                            skip=False
        except Exception:
            self.error='串口连接中断，请检查设备后手动重连'
        finally:
            with self.lock:
                self.connected=False
                self.device=None
                self.channel.intent=None
                if self.channel.pending:self.channel._uncertain()
                device.close()
