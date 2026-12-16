"""Acceptance on the shipping Godot binary through its private channel; no edits to GateCar."""
import json,sys,os,math,time,struct,gzip,shutil,csv,statistics,contextlib,base64,zipfile,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
plugin=Path(os.getenv('NEEDLE_PLUGIN',root/'plugin')).resolve()
sys.path[:0]=[str(plugin),str(plugin/'sdk')]
from bridge import LocalPlayer,Studio
from needle import frames
configurations=['CCD_LINE','ANALOG_VIDEO']
report=root/'reports'
def preset(kind,mode='manual',slow=False):
    c=json.loads((plugin/'models'/'NeedleMini'/(kind+'.json')).read_text(encoding='utf8'))
    c['mode']=mode
    if slow:
        for d in c['devices']:d['enabled']=d['kind'] in ('imu','encoder')
    return c
def scene(c,extra,origin=(.5,1.5,0),gates=None,name='工况检验'):
    c['map']={'name':name,'environment':'open_field','width':4,'height':3,
        'objects':[dict(id='start',type='start',x=origin[0],y=origin[1],angle=origin[2])]+
          [dict(id='gate-'+str(i+1),type='gate',x=x,y=y,angle=a,width=.36,height=.36) for i,(x,y,a) in enumerate(gates or [(3.2,2.28,0)])]+extra}
    return c
def column(x=.98,y=1.5,r=.10):
    return dict(id='post-1',type='cylinder',x=x,y=y,angle=0,height=.2,radius=r)
def grid(x=1.0,y=1.5,l=.50,w=.36):return dict(id='grid',type='grid',x=x,y=y,angle=0,length=l,width=w,pitch=.008)
def bump(x=1.15,y=1.5):return dict(id='bump',type='bump',x=x,y=y,angle=0,radius=.125,height=.015)
def drive(speed=0,steer=0,fan=0):return dict(speed=speed,steer=steer,fan=fan)
def ports(f):return {v['id']:v for v in f['sensors']}
def distance(a,b):return math.hypot(a['x']-b['x'],a['y']-b['y'])
class Client:
    _store=staticmethod(lambda p,n:p)
    def __init__(self,home,diagnostic=True):
        self.home=home;self.paused=True;self.root=plugin
        self.p=LocalPlayer(plugin,home,diagnostic=diagnostic)
    def _current(self):return self.home/(self.home/'current.txt').read_text(encoding='utf8')
    def __enter__(self):
        start=time.monotonic()
        self.p.start();self.startup=time.monotonic()-start
        print('Player ready',self.p.process.pid,'in',round(self.startup,3),'s',flush=True)
        return self
    def __exit__(self,*args):self.p.close()
    def call(self,op,**args):
        self.last=self.p.ask({'op':op,**args},timeout=150 if op=='advance' else 16)
        self.paused=self.last['paused']
        return self.last
    def frame(self,op='frame',**args):
        return self.call(op,offset=-1,**args)['frame']
    def load(self,cfg,record=False,id=None):
        result=self.frame('load',config=cfg,id=id or cfg['mode'],record=record)
        assert result['engine'].startswith('Godot 4.6.3') and 'Jolt 3D' in result['engine'],result['engine']
        return result
    def ticks(self,count,v=0,delta=0,fan=0,**options):
        return self.frame('advance',n=count,input=drive(v,delta,fan),**options)
    def history(self):
        for p in sorted(self._current().glob('*.frames.gz')):
            with gzip.open(p,'rt',encoding='utf8') as fp:
                for line in fp:yield json.loads(line)
    def samples(self):
        for p in sorted(self._current().glob('*.samples.gz')):
            with gzip.open(p,'rb') as fp:
                yield from frames(fp)
    def telemetry(self):
        for p in sorted(self._current().glob('*.vehicle.gz')):
            with gzip.open(p,'rt',encoding='utf8') as fp:
                for row in csv.DictReader(fp):yield {k:float(v) for k,v in row.items()}
    def archive(self,path):
        p=Studio._archive(self)
        shutil.copyfile(p,path)
    def export(self,path):
        p=Studio._sensors(self)
        shutil.copyfile(p,path)
def summarize(f):
    c=f['car']
    return dict(tick=f['tick'],t=f['t'],v=c['speed'],x=c['x'],y=c['y'],w=c['w'],yaw=c['yaw'],post=[p['move'] for p in f['posts']],penalty=f['race']['penalty'],events=[(e['tick'],e['type'],e['id']) for e in f['events']])
def quick(client):
    for kind in configurations:
        cfg=scene(preset(kind),[column()])
        client.load(cfg,True)
        for j in range(9):
            x=client.ticks(100,.45 if j<6 else -.38,0,.5)
            print(kind,j,summarize(x),flush=True)
        client.archive(report/(kind+'-push.nmr'))
        client.load(preset(kind,'demo'),True)
        then=time.perf_counter()
        f=client.ticks(2600)
        print('straight',kind,summarize(f),'took',time.perf_counter()-then,flush=True)
def main():
    home=root/'testout'/'godot-quick'
    with Client(home) as client:quick(client)
if __name__=='__main__':main()
