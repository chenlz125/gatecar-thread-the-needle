"""No hardware, system serial ports, or vendor files are used in these tests."""
import importlib.util
from pathlib import Path
import time
import pytest

def module(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).parents[1]/'runtime'/'keil'/(name+'.py'))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

link=module('instruments')

def test_future_debug_point_survives_request_latency(tmp_path):
    spec=importlib.util.spec_from_file_location('bridge',Path(__file__).parents[1]/'bridge.py')
    bridge=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    s=bridge.Studio.__new__(bridge.Studio)
    s.home=tmp_path.resolve()
    (s.home/'chosen').mkdir()
    log=s.home/'chosen/keil-observe.txt'
    log.write_text('5,state=42\n6,state=43\n7,state=44,bad=nan\n8,state=45\n',encoding='ascii')
    assert s._observe(7,5)==[[5,{'state':42}],[6,{'state':43}]]
    assert s._observe(8,7)==[[7,{'state':44}]]
    assert len(s._observe(9,5))==4

class Input:
    def __init__(self,*chunks):
        self.chunks=list(chunks)
        self.closed=False
        self.writes=[]
    def read(self,n):
        if self.chunks:return self.chunks.pop(0)
        time.sleep(.005)
        return b''
    def close(self):self.closed=True
    def write(self,data):self.writes.append(data)

def test_readonly_split_and_bad_frames():
    stub=Input(b'bad\x80\nGC1,0,1,',b'1,2,3,4,5,6\r\n',b'x'*110000,b'not a fresh line\n1,2,3\n')
    s=link.Link(opener=lambda port,baud:stub,ports=lambda:['COM5'])
    with pytest.raises(ValueError):s.start('COM50',115200)
    with pytest.raises(ValueError):s.start('COM5',1000000000)
    ack=s.start('COM5',115200)
    assert ack['readonly'] and not ack['demo']
    try:
        with pytest.raises(ValueError):s.request(dict(op='write',data='a'))
        with pytest.raises(ValueError):s.start('COM5',115200)
        lines=[]
        for _ in range(80):
            r=s.poll()
            lines+=r['lines']
            if len(lines)>=2:break
            time.sleep(.01)
        assert lines==['GC1,0,1,1,2,3,4,5,6','1,2,3'] and r['bad']==2
        assert not stub.writes
    finally:s.stop()
    assert stub.closed and not s.poll()['connected']

def test_binary_transport_preserves_zero_and_newline_bytes():
    import base64
    payload=b'\xaa\x12\x00\n\x00\xfc\n\x00'
    device=Input(payload[:3],payload[3:])
    s=link.Link(opener=lambda p,b:device,ports=lambda:['COM2'])
    s.request(dict(op='start',port='COM2',baud=921600,binary=True))
    chunks=[]
    for _ in range(30):
        chunks.extend(s.poll()['lines'])
        if len(chunks)==2:break
        time.sleep(.01)
    s.stop()
    assert b''.join(map(base64.b64decode,chunks))==payload and not device.writes

def test_demo_gaps_and_reconnect():
    s=link.Link(opener=lambda *a:pytest.fail('must not open hardware'),ports=lambda:[])
    for _ in range(2):
        ack=s.start('@demo',115200)
        assert ack['demo'] and ack['readonly']
        time.sleep(.18)
        result=s.poll()
        assert result['connected'] and result['lines'][0].startswith('GC1,0,')
        assert any(l.startswith('GV1,') for l in result['lines'])
        s.stop()

def test_unplug_ends_polling_and_times_out_idle_reader():
    class Dead(Input):
        def read(self,n):raise OSError('unplug')
    for stub in (Dead(),Input()):
        s=link.Link(opener=lambda p,b:stub,ports=lambda:['COM1'])
        s.idle=.055
        s.start('COM1',9600)
        for _ in range(60):
            if stub.closed:break
            time.sleep(.01)
        assert stub.closed and not s.poll()['connected']
        assert s.poll()['error']
        s.stop()
