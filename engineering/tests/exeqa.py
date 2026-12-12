"""Packaged GateCar with an isolated data root, official browser composition and no SDK on PATH."""
from studioqa import *
import contextlib,socket,ctypes,shutil,math,csv
from ctypes import wintypes as w
sys.path.insert(0,str(source))
from bridge import _private_job,_release_job
exe=work/'host'/'GateCar.exe'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
def manifest(paths):
    return {str(p.relative_to(work)):sha(p) for path in paths for p in ([path] if path.is_file() else path.rglob('*')) if p.is_file() and p.suffix not in ('.pyc',)}
@contextlib.contextmanager
def host(scratch,report):
    config=isolated(scratch)
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    config['parameters']['transport.http']['port']=port
    config['parameters']['host.browser']={'open':False}
    config['plugins']=[str(ROOT/'examples'/p) for p in config['plugins']]
    file=scratch/'browser.json'
    file.write_text(json.dumps(config,ensure_ascii=False,indent=2),'utf8')
    protected=[exe,file]+[Path(x) for x in config['plugins']]
    old=manifest(protected)
    systempath=os.environ['SYSTEMROOT']
    env=dict(os.environ,TMP=str(scratch),TEMP=str(scratch),PATH=systempath+r'\System32;'+systempath,PYTHONDONTWRITEBYTECODE='1')
    for v in ('PYTHONHOME','PYTHONPATH','VIRTUAL_ENV','GATECAR_SOURCE','GATECAR_DATA_HOME','GATECAR_EVIDENCE_DIR'):env.pop(v,None)
    report['host']={'exe_sha256':old[str(exe.relative_to(work))],'protected_files':len(old),'path':env['PATH'],'disabled_by_path':{n:shutil.which(n,path=env['PATH']) for n in ['python','gcc','unity','sldworks']}}
    print(report['host'])
    sink=scratch/'console.txt'
    child=subprocess.Popen([str(exe),'--config',str(file),'--data-dir',str(scratch/'data')],env=env,cwd=scratch,stdin=subprocess.DEVNULL,stdout=sink.open('wb'),stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    job=_private_job(child)
    if not job:
        child.terminate();child.wait(timeout=8)
        raise RuntimeError('test job unavailable')
    endpoint='http://127.0.0.1:'+str(port)
    r=caller(endpoint)
    try:
        for i in range(280):
            if child.poll() is not None:break
            try:
                catalog=r('/api/catalog')
                if 'workbench' not in catalog:time.sleep(.1);continue
                target=catalog['workbench']['endpoint']
                assert target.startswith('http://127.0.0.1:')
                report['host'].update(pid=child.pid,boot_checks=i+1)
                print('EXE started',child.pid,endpoint,target)
                yield endpoint,target
                return
            except (ConnectionRefusedError,ConnectionResetError,TimeoutError):time.sleep(.17)
        for f in list(scratch.rglob('desktop.log'))+[sink]:
            print(f.name,f.read_text(encoding='utf-8',errors='replace')[-1200:])
        raise RuntimeError('executor did not listen, exit '+str(child.poll()))
    finally:
        _release_job(job);child.wait(timeout=9)
        new=manifest(protected)
        report['host']['file_diff']=[k for k in set(old)|set(new) if old.get(k)!=new.get(k)]
        assert new==old,report['host']['file_diff']
def uninstall(r):
    r('/api/plugins/host/v1/disable',{'id':'thread-the-needle'})
    return r('/api/plugins/v1/remove',{'id':'thread-the-needle'})
def run_exe(qa=None,tag='exe'):
    out=work/'reports'/tag
    out.mkdir(exist_ok=True,parents=True);report={}
    with tempfile.TemporaryDirectory(prefix=tag+'-',dir=work/'testout',ignore_cleanup_errors=True) as name:
        scratch=Path(name);path=archive(scratch)
        report['sha256']=sha(path)
        try:
            with host(scratch,report) as (endpoint,target):
                rt=install(target,path)
                print('EXE installed')
                report.update(install=True)
                if qa:
                    with sync_playwright() as pw:qa(pw,endpoint,target,scratch,out,report)
                if not report.get('exit_while_running'):
                    uninstall(rt);report['removed']=True
                    print('Removed by host')
        finally:
            (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('EXE PASS',tag)
if __name__=='__main__':run_exe()

def playerop(resp):
    if not resp.url.endswith('/api/needle/player'):return None
    try:return resp.request.post_data_json.get('op')
    except Exception:return None
def load_settings(f,config):
    f.locator('#import-setup').set_input_files({'name':'QA.json','mimeType':'application/json','buffer':json.dumps(dict(schema='needle.settings.v3',config=config)).encode()})
    expect(f.locator('#toast')).to_contain_text('导入设置',timeout=12000)
    expect(f.locator('#manual')).to_be_visible()
    expect(f.locator('#dot')).to_have_class('ready')
def change(f,kind):
    btn=f.locator('[data-camera='+kind+']')
    if btn.get_attribute('aria-pressed')!='true':
        btn.click()
        expect(btn).to_have_attribute('aria-pressed','true')
        expect(f.locator('#eye-name')).to_contain_text('PAL' if kind=='ANALOG_VIDEO' else 'CCD',timeout=15000)
        expect(f.locator('#go')).to_be_enabled(timeout=12000)
    expect(f.locator('#dot')).to_have_class('ready')
def await_click(page,f,button,op):
    with page.expect_response(lambda r:playerop(r)==op,timeout=18000) as event:f.locator(button).click()
    return event.value.json()
k32=ctypes.WinDLL('kernel32',use_last_error=True)
k32.OpenProcess.restype=w.HANDLE
class Process:
    def __init__(self,pid,testdir,terminate=False,expected='NeedleMini.exe'):
        self.pid=pid
        self.handle=w.HANDLE(k32.OpenProcess(0x1000|0x10|0x100000|(1 if terminate else 0),False,pid))
        if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
        sz=w.DWORD(2048);name=ctypes.create_unicode_buffer(2048)
        assert k32.QueryFullProcessImageNameW(self.handle,0,name,ctypes.byref(sz))
        self.file=Path(name.value).resolve()
        assert self.file.name==expected and self.file.is_relative_to(testdir.resolve()),name.value
        self.allowed=terminate
    def rss(self):
        x=ctypes.create_string_buffer(88)
        assert k32.K32GetProcessMemoryInfo(self.handle,x,len(x))
        return round(ctypes.c_size_t.from_buffer(x,16).value/1048576,3)
    def kill(self):
        assert self.allowed and self.file.name=='NeedleMini.exe'
        if not k32.TerminateProcess(self.handle,7):raise ctypes.WinError(ctypes.get_last_error())
    def exited(self,ms=0):return not k32.WaitForSingleObject(self.handle,ms)
    def close(self):
        if self.handle:k32.CloseHandle(self.handle);self.handle=None
    def __del__(self):
        if getattr(self,'handle',None):self.close()
def config(kind):
    return json.loads((source/'models'/'NeedleMini'/(kind+'.json')).read_text('utf-8-sig'))

