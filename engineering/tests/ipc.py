"""End-to-end control and record test. Pass --fixture only for integration without Jolt."""
import sys,os,json,time,gzip,hashlib,struct,faulthandler
faulthandler.dump_traceback_later(70,repeat=True)
from pathlib import Path
work=Path(__file__).resolve().parents[1];plugin=work/'plugin'
sys.path.insert(0,str(plugin));sys.dont_write_bytecode=True
from bridge import LocalPlayer
def run(fixture):
 home=work/'testout'/('wire-harness' if fixture else 'wire-godot')
 world=LocalPlayer(plugin,home,binary=work/'tests/bin/LocalChannel/standalone/LocalChannel.exe' if fixture else None,diagnostic=True)
 try:
  print('ping',world.start(),flush=True)
  for kind in ['CCD_LINE','ANALOG_VIDEO']:
   cfg=json.loads((plugin/'models'/'NeedleMini'/(kind+'.json')).read_text(encoding='utf-8-sig'))
   def call(op,**args):
    return world.ask(dict(op=op,**args),timeout=60 if op=='advance' else 6)
   state=call('load',config=cfg,id='demo',record=True,offset=-1)
   print(kind,'via',state['runner'],'record',state['record'],flush=True)
   assert state['steps']==0 and state['paused']
   clock=time.monotonic()
   s=call('advance',n=2500);f=s['frame'];print('finish',f['tick'],f['race'],s['bytes'],'took',round(time.monotonic()-clock,3),'s',flush=True)
   here=home/(home/'current.txt').read_text(encoding='utf-8-sig')
   frames=[]
   for file in sorted(here.glob('*.frames.gz')):
    frames.extend(json.loads(line) for line in gzip.open(file))
   assert frames[-1]['tick']==f['tick']
   print('stored',len(frames),'min intake gap',min(v['car']['gap'] for v in frames),flush=True)
   assert all(abs(frames[-1]['car'][k]-f['car'][k])<1e-5 for k in ('x','y'))
   assert f['race']['completed']==3
   call('reset');result=call('step')
   assert result['steps']==1
   result=call('run')
   mark=time.monotonic()
   ns=[]
   while time.monotonic()-mark<2.0:
    t=time.monotonic()
    now=call('frame',offset=-1)
    ns.append(time.monotonic()-t)
    time.sleep(.012)
   result=call('pause')
   print('steps',result['steps'],'requests',len(ns),'latency',sum(ns)/len(ns),'max',max(ns),'lag',result['lag'],flush=True)
 finally:world.close()
if __name__=='__main__':run('--fixture' in sys.argv)
