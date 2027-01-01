"""All endpoints in this suite are simulated. Never enumerate a physical port."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import time
import pytest

ROOT=Path(__file__).parents[1]
spec=importlib.util.spec_from_file_location('nt1_serial',ROOT/'runtime/keil/instruments.py')
link=importlib.util.module_from_spec(spec)
spec.loader.exec_module(link)
nt1=link.nt1

class Device:
    def __init__(self):
        self.writes=[]
        self.clock=10.
        self.channel=nt1.Channel(lambda:self.clock)
        self.ready()
    def ready(self,epoch='01020304',value=500):
        self.channel.receive(nt1.packet('READY','CAR_1',epoch,'gain',-1000,2000,5,100,value))
    def prepare(self,**options):
        d=dict(op='prepare-param',board='CAR_1',key='host-auth',parameterName='gain',identity=self.channel.identity,
               nonce='01020304',previous=500,isolated=True,value=505)
        return self.channel.request({**d,**options},self)
    def commit(self,t,confirm=True):
        return self.channel.request(dict(op='commit-param',identity=self.channel.identity,token=t,confirm=confirm),self)
    def write(self,packet):
        self.writes.append(packet)
        return len(packet)
    def ack(self,value=505):
        _,board,nonce,key,ticket,_,_=nt1.fields(self.writes[-1])
        self.channel.receive(nt1.packet('ACK',board,nonce,key,ticket,value))

def test_default_no_transmit_invalid_and_expiry():
    d=Device()
    for bad in [dict(isolated=False),dict(board='x'),dict(identity='x'),dict(previous=2),
                dict(nonce='01020305'),dict(parameterName='gain\n'),dict(value=True),dict(value=500),
                dict(value=502),dict(value=2010),dict(value=5.5)]:
        with pytest.raises(ValueError):d.prepare(**bad)
    with pytest.raises(ValueError):d.commit('invented')
    with pytest.raises(ValueError):d.commit(d.prepare()['token'],False)
    t=d.prepare()['token']
    d.clock+=4
    with pytest.raises(ValueError):d.commit(t)
    d.ready()
    t=d.prepare()['token']
    d.clock+=13
    d.ready()
    with pytest.raises(ValueError):d.commit(t)
    t=d.prepare()['token']
    d.ready('00000005')
    with pytest.raises(ValueError):d.commit(t)
    assert d.writes==[]

def test_ack_requires_readback_and_rollback_is_another_approval():
    d=Device()
    t=d.prepare()['token']
    assert not d.writes
    d.commit(t)
    assert len(d.writes)==1 and d.channel.snapshot()['pending']
    with pytest.raises(ValueError):d.commit(t)
    d.ack()
    assert d.channel.snapshot()['pending']
    d.ready('01020305',505)
    s=d.channel.snapshot()
    assert s['undo']['value']==500 and not s['pending'] and s['sent']==1 and not s['armed']
    t=d.prepare(value=500,previous=505,nonce='01020305')['token']
    assert len(d.writes)==1
    d.commit(t);d.ack(500);d.ready('01020306',500)
    assert len(d.writes)==2 and d.channel.snapshot()['params'][0]['value']==500
    assert s['trail'][0]['previous']==500 and s['trail'][0]['scale']==100

def test_expired_advertisement_cannot_revive_approval():
    d=Device()
    token=d.prepare()['token']
    d.clock+=nt1.FRESH+.01
    d.ready()
    assert not d.channel.snapshot()['armed']
    with pytest.raises(ValueError):d.commit(token)
    assert not d.writes

def test_binary_and_unadvertised_devices_stay_readonly():
    class Mock:
        def read(self,n):time.sleep(.005);return b''
        def write(self,data):pytest.fail('no frames expected')
        def close(self):pass
    s=link.Link(opener=lambda *a:Mock(),ports=lambda:['COM9'])
    for binary in (False,True):
        try:
            s.start('COM9',115200,binary)
            info=dict(op='prepare-param',board='SIM',identity=s.poll()['tuning']['identity'],
                      parameterName='kp',nonce='0000ABCD',previous=500,value=525,isolated=True)
            with pytest.raises(ValueError):s.request(info)
            assert not s.poll()['tuning']['sent']
        finally:s.stop()

@pytest.mark.parametrize('fault',['timeout','negative','stale','short','disconnect','corrupt'])
def test_fault_locks_no_retries(fault):
    d=Device()
    t=d.prepare()['token']
    if fault in ('short','disconnect'):
        def write(b):
            d.writes.append(b)
            if fault=='short':return len(b)-1
            raise OSError()
        d.write=write
        with pytest.raises(ValueError):d.commit(t)
    else:
        d.commit(t)
        if fault=='negative':d.ack(200)
        if fault=='stale':d.ack();d.ready('01020305',400)
        if fault=='corrupt':d.channel.receive(b'NT1,ACK,CAR_1,01020304,gain,00000001,505*0000')
        d.clock+=4
    assert d.channel.snapshot()['blocked']
    d.ready()
    with pytest.raises(ValueError):d.prepare()
    assert len(d.writes)==1

def test_demo_byte_path_stops_and_invalidates_tokens():
    s=link.Link(opener=lambda *a:pytest.fail('hardware'),ports=lambda:[])
    try:
        assert s.start('@demo',115200)['readonly']
        def until(when):
            end=time.monotonic()+3
            while time.monotonic()<end:
                state=s.poll()['tuning']
                if when(state):return state
                time.sleep(.02)
            pytest.fail(str(state))
        snap=until(lambda v:v['params'])
        assert not snap['sent']
        info=dict(op='prepare-param',board='SIM',identity=snap['identity'],parameterName='kp',nonce='0000ABCD',previous=500,value=525,isolated=True)
        token=s.request(info)['token']
        assert s.poll()['tuning']['sent']==0
        s.request(dict(op='commit-param',identity=snap['identity'],token=token,confirm=True))
        snap=until(lambda v:v['undo'])
        assert snap['params'][0]['value']==525 and snap['sent']==1
        s.stop();s.start('@demo',115200)
        with pytest.raises(ValueError):s.request(info)
        assert s.poll()['tuning']['sent']==0
    finally:s.stop()

def test_firmware_header_and_host_interoperate(tmp_path):
    cc=shutil.which('gcc') or shutil.which('clang')
    if not cc:pytest.skip('C compiler unavailable')
    c=tmp_path/'test.c'
    c.write_text(r'''
#include <stdio.h>
#include "needle_tune.h"
int main(void){
    nt1_parameter p={"CAR_1","gain",0x01020304UL,-1000,2000,5,100,500};
    char out[NT1_CAPACITY],rx[NT1_CAPACITY];
    int n,enabled=0;
    n=nt1_ready(&p,out);
    if(!n)return 1;
    fputs(out,stdout);
    while(fgets(rx,sizeof(rx),stdin)){
        n=nt1_receive(&p,enabled,rx,(unsigned int)strlen(rx),out);
        if(n)fputs(out,stdout);
        enabled=1;
        if(!nt1_ready(&p,out))return 2;
        fputs(out,stdout);
    }
    return 0;
}
''','ascii')
    app=tmp_path/'codec.exe'
    subprocess.run([cc,'-Wall','-Wextra','-Werror','-std=c90','-pedantic','-O2','-I',str(ROOT/'sdk'),str(c),'-o',str(app)],check=True)
    d=Device();d.commit(d.prepare(value=-25)['token'])
    packet=d.writes[0]
    bad=nt1.packet('SET','CAR_1','01020304','gain','12345678',500,504)
    wrong=nt1.packet('SET','CAR_1','01020304','gain','12345678',400,505)
    result=subprocess.run([str(app)],input=packet+bad+wrong+packet.replace(b'500',b'501')+packet+packet,capture_output=True,check=True,timeout=3)
    lines=result.stdout.splitlines()
    assert len(lines)==8
    assert all(nt1.fields(q)[-1]=='500' for q in lines[:5])
    assert nt1.fields(lines[5])[0]=='ACK'
    assert nt1.fields(lines[-1])[-1]=='-25'
    for line in lines:d.channel.receive(line)
    assert d.channel.snapshot()['undo']['value']==500 and not d.channel.blocked
