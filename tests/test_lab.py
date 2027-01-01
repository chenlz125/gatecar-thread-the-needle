"""Contract tests for the offline controller workspace. No host or board is modified."""
from pathlib import Path
import os
import sys
import json
import shutil
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'runtime'))


@pytest.mark.skipif(os.name!='nt',reason='Packaged compiler runs on Windows x64')
def test_preprocessed_pal_and_incremental_objects(tmp_path):
    from keil.build import build
    sample=tmp_path/'sample'
    shutil.copytree(ROOT/'sdk/keil-demo',sample)
    project=sample/'NeedleCar.uvproj'
    xml=project.read_text('utf8')
    main=sample/'src/main.c'
    extra=sample/'src/control.c'
    extra.write_text('int other(void){return 42;}',encoding='utf8')
    code=('#include "zf_common_headfile.h"\n'
          '_Static_assert(sizeof(pal_image)==320*240, "buffer mismatch");\n'
          'void main(void){while(1){}}\n')
    main.write_text(code,encoding='utf8')
    project.write_text(xml.replace('<Define>','<Define>PAL_WIDTH=320,PAL_HEIGHT=240,'),encoding='utf8')
    def compile_at(n, **options):
        return build(project,0,options,tmp_path/str(n),tmp_path)
    first=compile_at(1)
    assert first['bindings']['pal']==[320,240]
    assert first['cache']['reused']==0
    assert compile_at(2)['cache']['reused']==2
    extra.write_text('int other(void){return 5;}',encoding='utf8')
    assert compile_at(3)['cache']['reused']==1
    with pytest.raises(ValueError,match='PAL'):
        compile_at(4,pal=80)
    project.write_text(xml.replace('<Define>','<Define>LARGE=1,'),encoding='utf8')
    main.write_text('#if !LARGE\n#define PAL_WIDTH 80\n#else\n#define PAL_WIDTH (160*2)\n#endif\n'+code,encoding='utf8')
    assert compile_at(5)['bindings']['pal']==[320,240]
    extra.write_text('#define PAL_W 160\nint other(void){return 5;}',encoding='utf8')
    with pytest.raises(ValueError,match='PAL'):
        compile_at(6)
    extra.write_text('int other(void){return not_declared;}',encoding='utf8')
    with pytest.raises(ValueError,match='control.c'):
        compile_at(7)
    issue=json.loads((tmp_path/'7'/'issues.json').read_text('utf8'))[0]
    assert issue['file']=='control.c' and issue['line']==1 and 'not_declared' in issue['text']

@pytest.mark.skipif(os.name!='nt',reason='Windows simulation executable')
def test_keil_file_scope_watch_and_replay(tmp_path):
    import subprocess,hashlib
    from keil.build import build
    from keil.reinject import encode,commands
    sample=tmp_path/'sample'
    shutil.copytree(ROOT/'sdk/keil-demo',sample)
    project=sample/'NeedleCar.uvproj'
    before={p:hashlib.sha256(p.read_bytes()).digest() for p in sample.rglob('*') if p.is_file()}
    stage=tmp_path/'compiled'
    report=build(project,0,dict(watch='main.c:light_level,main.c:pending'),stage,tmp_path)
    assert report['watch']==['light_level','pending']
    import base64
    images=[dict(t=5,w=80,h=60,gray=base64.b64encode(bytes([127])*4800).decode())]
    wire,meta=encode([dict(t=5*i,left=2400 if i<3 else 1200,right=1200 if i<3 else 2400) for i in range(5)],images)
    proc=subprocess.run([str(stage/'controller.exe')],cwd=stage,input=wire,capture_output=True,timeout=8,check=True)
    out=commands(proc.stdout,meta['ticks'])
    assert out[1][2]>0>out[-1][2]
    assert 'light_level=127' in (stage/'keil-observe.txt').read_text()
    assert all(hashlib.sha256(p.read_bytes()).digest()==digest for p,digest in before.items())
    for invalid in ('main.c:f()','../broken.c:v','bad.c:var','main.c:u;v'):
        with pytest.raises(ValueError):
            build(project,0,dict(watch=invalid),tmp_path/('bad'+str(len(invalid))),tmp_path)

def test_parameter_definition_validation():
    from keil.build import parameter_list
    fields=parameter_list('drive.c:speed, -1, 10, .25')
    assert fields==[dict(file='drive.c',name='speed',lo=-1,hi=10,step=.25)]
    for bad in ('a.c:v,0,10,0','a.c:v,inf,20,5','a.c:v,0,nan,5','a.c:v,1,1,1','a.c:_nt_ack,0,4,1',
                '../m.c:s,1,2,1','m.c:s,0,10,1\nm.c:s,0,10,1','m.c:call(),0,2,1'):
        with pytest.raises(ValueError):parameter_list(bad)

@pytest.mark.skipif(os.name!='nt',reason='Windows simulation executable')
def test_change_numeric_variable_at_exact_tick(tmp_path):
    from keil.build import build
    from keil.reinject import encode,commands,port
    import struct,subprocess
    sample=tmp_path/'sample'
    shutil.copytree(ROOT/'sdk/keil-demo',sample)
    project=sample/'NeedleCar.uvproj'
    pristine=(sample/'src/main.c').read_bytes()
    stage=tmp_path/'compiled'
    report=build(project,0,dict(parameters='main.c:cruise_duty,0,6000,50'),stage,tmp_path)
    assert report['parameters'][0]['name']=='cruise_duty' and report['watch']==['cruise_duty']
    wire=bytearray()
    for i,edit in enumerate((None,None,500,4000,8000,1.5,None)):
        frame,_=encode([dict(t=0,left=1600,right=1700)],[])
        extra=port('__nt',8,[0,edit],i*5,i+1,i*5,True) if edit is not None else b''
        wire.extend(struct.pack('<3i',0x31464d4e,i,2+int(bool(extra)))+frame[12:]+extra)
    proc=subprocess.run([str(stage/'controller.exe')],cwd=stage,input=bytes(wire),capture_output=True,timeout=8,check=True)
    output=commands(proc.stdout,7)
    assert output[2][1]<output[3][1] and output[3][1]==output[4][1]==output[5][1]==output[6][1]
    marks=(stage/'keil-observe.txt').read_text().splitlines()
    assert 'cruise_duty=500' in marks[2] and '_nt_ack=1' in marks[2]
    assert '_nt_ack=0' in marks[4] and '_nt_ack=0' in marks[5]
    assert (sample/'src/main.c').read_bytes()==pristine

@pytest.mark.skipif(os.name!='nt',reason='Windows simulation executable')
def test_bench_deadband_applies_to_motor_only(tmp_path):
    from keil.build import build
    from keil.reinject import encode,commands
    import subprocess
    sample=tmp_path/'sample'
    shutil.copytree(ROOT/'sdk/keil-demo',sample)
    project=sample/'NeedleCar.uvproj'
    wire,meta=encode([dict(t=i*5,left=1600,right=1700) for i in range(7)],[])
    def run(dead):
        stage=tmp_path/('motor'+str(dead))
        build(project,0,dict(speed=5.4,dead=dead),stage,tmp_path)
        proc=subprocess.run([str(stage/'controller.exe')],cwd=stage,input=wire,capture_output=True,timeout=8,check=True)
        return commands(proc.stdout,meta['ticks'])[-1]
    base,adjusted,stopped=map(run,(0,10,20))
    assert base[1]==pytest.approx(5.4*.13)
    assert adjusted[1]==pytest.approx(5.4*(.13-.10)/.90)
    assert stopped[1]==0
    assert base[2:]==adjusted[2:]==stopped[2:]
