"""Offline installation, trusted file staging, negative compilation cases, Unity local-external protocol.
The only substituted part is the user's manual choice in the Win32 dialog."""
from world import *
import hashlib
out=report/'compiler'
out.mkdir(parents=True,exist_ok=True)
summary=dict(diagnostic='file dialog replaced with local sample staging only',cases=[])
class Picker(Studio):
    def _execute(self,args,*a,**kw):
        if args[0].name!='ChooseController.exe':return super()._execute(args,*a,**kw)
        (args[1]/('controller.'+self.lang)).write_bytes(self.script)
        return '我的 控制器.'+self.lang
def exercise():
    global plugin
    with tempfile.TemporaryDirectory(dir=root/'testout',prefix='模拟 用户 ') as t:
        d=Path(t);s=Picker(plugin,None,None)
        s.home=d/'临时 会话';s.home.mkdir()
        os.environ['PATH']=os.environ['SYSTEMROOT']+r'\System32;'+os.environ['SYSTEMROOT']
        os.environ.pop('PYTHONHOME',None);os.environ.pop('PYTHONPATH',None)
        summary['path']=os.environ['PATH']
        assert all(not shutil.which(k) for k in ('gcc','g++','clang','python','sldworks','unity'))
        try:
            comparisons={k:[] for k in configurations}
            for lang in ('py','c','cpp','stl','error'):
                start=time.monotonic()
                s.lang='cpp' if lang=='stl' else 'c' if lang=='error' else lang
                s.script=(plugin/'sdk'/('guide.'+s.lang)).read_bytes()
                if lang=='stl':
                    s.script=b'''#include <array>
#include <vector>
#include <cmath>
#include <numeric>
#include <algorithm>
#include <string>
#include <iostream>
#include "needle.h"
void needle_step(const NeedleFrame* f, NeedleDrive *out){
    std::vector<double> v{1.0,2.0,3.0,4.0};std::sort(v.rbegin(),v.rend());
    std::string key="coilL"; const NeedlePort* coil=needle_find(f,key.c_str());
    if(!coil||!coil->valid||coil->an!=72||coil->aux[0]!=150000||coil->aux[1]!=600000) return;
    double i=0,q=0;for(int j=0;j<64;j++){i+=coil->aux[j+8]*std::cos(j*std::acos(-1.)/2)/32;q-=coil->aux[j+8]*std::sin(j*std::acos(-1.)/2)/32;}
    if(std::abs(i-coil->aux[4])>1e-5||std::abs(q-coil->aux[5])>1e-5)return;
    const auto* p=needle_find(f,"rearL");if(p&&p->valid&&p->fresh&&needle_legacy_pulses(p)!=int(p->data[1]))return;
    out->speed_m_s=std::accumulate(v.begin(),v.end(),0.)/50.;
    out->steer_inner_deg=std::sqrt(v.front());out->fan=.25;
}
'''
                if lang=='error':s.script=b'#include "needle.h"\nint x = ;\n'
                before=s.pick
                s.converter(dict(key=s.cap,op='controller'))
                while s.busy:
                    if time.monotonic()-start>145:raise TimeoutError()
                    time.sleep(.03)
                ret=s.result
                if lang=='error':
                    assert not ret['ok'] and 'error:' in ret['error'] and s.pick==before,ret
                    assert hashlib.sha256((s.home/'chosen'/'controller.exe').read_bytes()).hexdigest()==before['sha256']
                    summary['rejected']=True;print('PASS syntax diagnostics and rollback');continue
                assert ret['ok'],ret
                assert ret['controller']['label']=='我的 控制器.'+s.lang
                cold=time.monotonic()-start
                print('prepared',lang,round(cold,2),'s',ret['controller']['sha256'])
                kit=s.home/'llvm-x64'
                assert kit.is_dir()==(lang!='py')
                if lang=='c':
                    rows=(plugin/'notices'/'llvm-mingw-files.sha256').read_text('utf8').splitlines()
                    for line in rows:
                        hash_,name=line.split('  ',1)
                        assert hashlib.sha256((kit/name).read_bytes()).hexdigest()==hash_,name
                    summary['verified_extracted']=len(rows)
                with Client(s.home) as w:
                    for kind in configurations:
                        c=preset(kind,'external');c['camera']['rgb']=kind=='ANALOG_VIDEO'
                        next(x for x in c['devices'] if x['id']=='coilL')['demod']=True
                        w.load(c,True,ret['controller']['id'])
                        f=w.ticks(720)
                        trace=[tuple(round(r[k]*1000) for k in ('velocity_cmd_m_s','steer_cmd_deg','fan')) for r in w.telemetry()]
                        assert len(trace)==f['tick']+1 and w.last['decisions']==720
                        if lang=='stl':assert trace[-1]==(200,2000,250),trace[-1]
                        else:comparisons[kind].append(trace)
                        digest=hashlib.sha256(json.dumps(trace).encode('utf8')).hexdigest()
                        summary['cases'].append(dict(kind=kind,lang=lang,hash=ret['controller']['sha256'],prepare_s=round(cold,3),steps=f['tick'],sha256_commands=digest))
                        print(kind,lang,len(trace),trace[-1],digest)
            for k,runs in comparisons.items():assert runs[0]==runs[1]==runs[2]
            summary['identical_commands']=True
        finally:s.dispose()
    summary['temp_removed']=not d.exists()
    assert summary['temp_removed']
    summary['ok']=True
if __name__=='__main__':
    try:exercise()
    finally:(out/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf8')
