"""A real controller receives only the declared, causally available inputs."""
from pathlib import Path
import base64, importlib.util, json, math, os, struct, sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('reinject',ROOT/'runtime'/'keil'/'reinject.py')
ri=importlib.util.module_from_spec(spec)
spec.loader.exec_module(ri)

def decode(stream):
    frames=[]
    i=0
    while i<len(stream):
        marker,tick,count=struct.unpack_from('<iii',stream,i)
        assert marker==0x31464d4e
        i+=12
        ports={}
        for _ in range(count):
            kind,n,seq,flags,age,w,h,sz,sample,delivery,nv,nq,nx,nb,z,r,q=struct.unpack_from('<8i2d7i',stream,i)
            i+=76
            name=stream[i:i+n].decode()
            i+=n+sz
            data=struct.unpack_from('<'+'d'*nv,stream,i)
            i+=nv*8+nq*4+nx*8
            ports[name]=(data,stream[i:i+nb],seq,flags,sample,delivery)
            i+=nb+z+r+q
        assert tick==len(frames)
        frames.append(ports)
    return frames

def test_resample_is_causal_and_gaps_are_explicit():
    rows=[{'t':0,'left':120,'right':380,'encL':1000,'x':12,'yaw':16,'trueSpeed':99},
          {'t':7,'left':240,'right':420,'encL':1002},{'t':75,'left':410,'right':210,'encL':1008}]
    wire,meta=ri.encode(rows,[],hold=15)
    frames=decode(wire)
    assert len(frames)==16
    assert set(frames[0])=={'coilL','coilR','rearL'}
    assert frames[0]['rearL'][0][1]==0 and frames[1]['coilL'][0][0]==120
    assert frames[1]['coilL'][3]==1 and frames[2]['coilL'][3]==3
    assert frames[2]['coilL'][0][0]==240 and frames[2]['rearL'][0][1]==2
    assert frames[2]['coilL'][4]==pytest.approx(.007)
    assert frames[6]=={} and meta['empty']>0
    assert frames[-1]['rearL'][0][1]==0  # discontinuity does not inject a large pulse

def test_gc1_never_becomes_fake_adc_or_encoder():
    wire,meta=ri.encode([{'t':0,'gz':3,'vl':2,'vr':1,'battery':7.8},{'t':50,'gz':9}],[])
    frames=decode(wire)
    assert set(frames[0])=={'imu'} and len(frames)==11
    assert frames[-1]['imu'][0][2]==9 and meta['missing'] and meta['held']>=8
    with pytest.raises(ValueError):ri.encode([{'t':0,'vl':1,'vr':1}],[])
    with pytest.raises(ValueError):ri.encode([{'t':0,'left':math.nan}],[])
    with pytest.raises(ValueError):ri.encode([{'t':5,'left':80},{'t':4,'right':100}],[])

@pytest.mark.parametrize('width,height',[(80,60),(160,120),(320,240),(128,1),(1500,1)])
def test_vision_raw_delivery(width,height):
    photo=bytes([77])*(width*height)
    image=dict(t=6,w=width,h=height,gray=base64.b64encode(photo).decode('ascii'))
    rows=[{'t':0,'left':1},{'t':15,'left':1}]
    wire,meta=ri.encode(rows,[image])
    frames=decode(wire)
    assert 'eye' not in frames[1] and frames[2]['eye'][1]==photo
    assert frames[2]['eye'][3]==3 and frames[3]['eye'][3]==1
    with pytest.raises(ValueError):ri.encode(rows,[dict(image,w=6000)])

def test_opaque_stage_only(tmp_path):
    bank=ri.Bank(tmp_path)
    with pytest.raises(ValueError):bank.program('../controller.exe')
    with pytest.raises(ValueError):bank.select('untrusted')
    with pytest.raises(ValueError):bank.append('missing',[],[])
    first=bank.begin()
    second=bank.begin()
    with pytest.raises(ValueError):bank.append(first,[],[])
    bank.append(second,[{'t':0,'left':123}],[])
    assert len(bank.rows)==1
    with pytest.raises(ValueError):bank.append(second,[],[{'path':'controller.exe'}])
