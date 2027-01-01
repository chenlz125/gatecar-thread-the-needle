"""Needle Studio transport. Only our own local player and explicitly selected helpers are launched."""
from __future__ import annotations
from pathlib import Path
import base64
import ctypes
import hashlib
import json
import math
import re
import os
import secrets
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import zipfile

class Offline(RuntimeError):
    pass

def _hidden():
    return dict(creationflags=0x08000000) if os.name=='nt' else {}

def _private_job(child):
    """Close only processes in this player family on parent exit. Watchdog is independent."""
    if os.name!='nt':return None
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    h=ctypes.c_void_p
    k.CreateJobObjectW.restype=h
    job=h(k.CreateJobObjectW(None,None))
    if not job:return None
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION on Windows x64.
    data=ctypes.create_string_buffer(144)
    struct.pack_into('<I',data,16,0x2000)
    if not k.SetInformationJobObject(job,9,data,len(data)) or not k.AssignProcessToJobObject(job,h(int(child._handle))):
        k.CloseHandle(job)
        return None
    return job

def _release_job(job):
    if job:ctypes.WinDLL('kernel32').CloseHandle(job)

def _read_exact(f,n):
    dst=bytearray(n)
    mv=memoryview(dst)
    while mv:
        size=f.readinto(mv)
        if not size:raise Offline('Godot 已退出或本地连接已断开')
        mv=mv[size:]
    return dst

class LocalPlayer:
    """No network endpoint. The named pipe accepts only the process that launched the player."""
    def __init__(self,plugin,home,*,binary=None,diagnostic=False):
        self.plugin=Path(plugin).resolve()
        self.home=Path(home).resolve()
        self.home.mkdir(parents=True,exist_ok=True)
        self.log=self.home/'player.log'
        self.runtime_tmp=None
        self.override=bool(binary)
        self.binary=Path(binary).resolve() if binary else self.home/'godot'/'NeedleMini.exe'
        self.diagnostic=diagnostic
        self.process=self.job=self.pipe=None
        self.mutex=threading.RLock()
        self.answer=threading.Event()
        self.send=threading.Event()
        self.outgoing=b''
        self.dead=threading.Event()
        self.result=None
        self.worker=None
    def start(self):
        if os.name!='nt' or struct.calcsize('P')!=8:raise Offline('当前包面向 Windows x64')
        if not self.override:
            from importlib.util import spec_from_file_location, module_from_spec
            spec=spec_from_file_location('needle_runtime',self.plugin/'runtime'/'godot_runtime.py')
            loader=module_from_spec(spec)
            spec.loader.exec_module(loader)
            self.runtime_tmp=tempfile.TemporaryDirectory(prefix='runner-',dir=self.home,ignore_cleanup_errors=True)
            try:self.binary=loader.prepare(self.plugin/'runtime',self.runtime_tmp.name)
            except Exception:
                self.runtime_tmp.cleanup()
                self.runtime_tmp=None
                raise
        if not self.binary.is_file():raise Offline('插件内的 Godot 运行文件缺失，请重新安装完整 ZIP')
        token=secrets.token_hex(16)
        args=[str(self.binary),'--headless','--audio-driver','Dummy','--fixed-fps','1000',
              '--disable-vsync','--log-file',str(self.log),'--','--needle-token='+token,
              '--needle-parent='+str(os.getpid()),'--needle-home='+str(self.home),'--needle-plugin='+str(self.plugin)]
        if self.diagnostic:args.append('--needle-diagnostic=yes')
        env=os.environ.copy()
        for key in list(env):
            if key.upper().startswith(('DOTNET_','CORECLR_','COMPLUS_','GODOT_','COR_')):env.pop(key,None)
        env['DOTNET_MULTILEVEL_LOOKUP']='0'
        env['DOTNET_EnableDiagnostics']='0'
        with (self.home/'worker-console.log').open('wb') as stream:
            self.process=subprocess.Popen(args,cwd=str(self.binary.parent),stdin=subprocess.DEVNULL,
                stdout=stream,stderr=subprocess.STDOUT,env=env,**_hidden())
        self.job=_private_job(self.process)
        limit=time.monotonic()+40
        path=r'\\.\pipe\NeedleMini-'+token
        try:
            while not self.dead.is_set():
                status=self.process.poll()
                if status is not None:raise Offline('Godot 启动失败，退出码 '+str(status))
                try:
                    self.pipe=open(path,'r+b',buffering=0)
                    break
                except OSError as exc:
                    if time.monotonic()>limit:raise Offline('等待 Godot 本地通道超时') from exc
                    time.sleep(.025)
            if not self.pipe:raise Offline('启动已取消')
            self.worker=threading.Thread(target=self._receive,daemon=True,name='Needle-IPC')
            self.worker.start()
            return self.ask({'op':'ping'},timeout=8)
        except Exception:
            self.close(False)
            raise
    def _receive(self):
        try:
            while not self.dead.is_set():
                self.send.wait()
                self.send.clear()
                if self.dead.is_set():break
                buf=memoryview(self.outgoing)
                while buf:
                    n=self.pipe.write(buf)
                    if not n:raise Offline('发送失败')
                    buf=buf[n:]
                n,=struct.unpack('<I',_read_exact(self.pipe,4))
                if n<2 or n>8_000_000:raise Offline('Godot 响应长度异常')
                self.result=json.loads(_read_exact(self.pipe,n))
                self.answer.set()
        except (OSError,ValueError,Offline,AttributeError):
            self.dead.set()
            self.answer.set()
    def alive(self):
        return self.process and self.process.poll() is None and not self.dead.is_set()
    def ask(self,req,timeout=1.8):
        payload=json.dumps(req,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
        if len(payload)>990000:raise ValueError('配置过大')
        with self.mutex:
            if not self.alive():raise Offline('Godot 已断开，试跑已暂停。可重新连接。')
            self.result=None
            self.answer.clear()
            self.outgoing=struct.pack('<I',len(payload))+payload
            self.send.set()
            if not self.answer.wait(timeout) or self.result is None:
                self.close(False)
                raise Offline('Godot 未响应，计时已停止。可重新连接。')
            response=self.result
            if not response.get('ok'):raise ValueError(response.get('error','仿真请求失败'))
            return response
    def close(self,graceful=True):
        if graceful and self.alive() and self.mutex.acquire(timeout=.12):
            try:
                try:self.ask({'op':'shutdown'},timeout=1.0)
                except (OSError,ValueError,RuntimeError):pass
            finally:self.mutex.release()
        self.dead.set()
        self.send.set()
        p=self.process
        if p and p.poll() is None:
            try:p.wait(timeout=2.0 if graceful else .12)
            except subprocess.TimeoutExpired:
                p.terminate()
                try:p.wait(timeout=1)
                except subprocess.TimeoutExpired:p.kill()
        _release_job(self.job)
        self.job=None
        if self.pipe is not None:
            try:self.pipe.close()
            except OSError:pass
        self.pipe=None
        if self.worker is not None and self.worker is not threading.current_thread():
            self.worker.join(timeout=1)
        if self.runtime_tmp:
            self.runtime_tmp.cleanup()
            self.runtime_tmp=None


class Studio:
    _hidden=staticmethod(_hidden)
    _private_job=staticmethod(_private_job)
    _release_job=staticmethod(_release_job)
    def __init__(self,root,session,workbench):
        from importlib.util import spec_from_file_location,module_from_spec
        self.root=Path(root).resolve()
        self.session=session
        self.workbench=workbench
        self.cap=secrets.token_hex(24)
        self.temp=tempfile.TemporaryDirectory(prefix='NeedleMini-',ignore_cleanup_errors=True)
        # Match the worker and the resolved run folder even when TEMP uses a Windows 8.3 alias.
        self.home=Path(self.temp.name).resolve()
        spec=spec_from_file_location('needle_reinject',self.root/'runtime'/'keil'/'reinject.py')
        lib=module_from_spec(spec)
        spec.loader.exec_module(lib)
        self.bank=lib.Bank(self.home)
        self.lock=threading.RLock()
        self.closed=threading.Event()
        self.claimed=False
        self.player=None
        self.files={}
        self.pick=None
        self.keil=None
        self.result=None
        self.touch=time.monotonic()
        self.busy=False
        self.helper=None
        self.setup_time=0
        self.paused=True
        self.last_name=''
        self.inspecting=False
        if self.player_available():
            threading.Thread(target=self._watch,daemon=True,name='Needle-watch').start()
    def player_available(self):
        runtime=self.root/'runtime'
        return os.name=='nt' and struct.calcsize('P')==8 and all((runtime/part).is_file() for part in (
            'godot-win64.zip','godot-win64.json','godot_runtime.py',
            'python/python.exe','toolchain.xz','ChooseController.exe'))
    def _watch(self):
        while not self.closed.wait(.35):
            if self.claimed and time.monotonic()-self.touch>2.7:
                try:self.stop_for_map()
                except Exception:self._release()
    def _verify(self,d):
        if self.closed.is_set():raise Offline('插件已停用')
        if not secrets.compare_digest(str(d.get('key','')),self.cap):raise ValueError('本次插件入口已失效，请重新打开')
    def _claim(self):
        if self.claimed:return
        self.workbench.pause()
        if self.session.state!='paused':raise ValueError('原生仿真未暂停')
        self.session.claim_driver(self)
        self.claimed=True
    def _release(self):
        if self.claimed:
            self.session.release_driver(self)
            self.claimed=False
    def _end(self):
        p=self.player
        self.player=None
        if p:p.close()
        self.paused=True
        self._release()
    def _ensure(self):
        if self.player and self.player.alive():return self.player
        self._end()
        if self.closed.is_set():raise Offline('已停止')
        p=LocalPlayer(self.root,self.home)
        self.player=p
        mark=time.monotonic()
        p.start()
        if self.closed.is_set():
            p.close()
            raise Offline('插件已停用')
        self.setup_time=round(time.monotonic()-mark,3)
        return p
    def stop_for_map(self):
        with self.lock:
            if self.player and self.player.alive():
                try:self.player.ask({'op':'pause'})
                except (Offline,ValueError):self._end()
            self.paused=True
            self._release()
    def command(self,d):
        self._verify(d)
        self.touch=time.monotonic()
        op=d.get('op')
        if op not in ('ping','load','run','pause','step','frame','info','input','reset','fault','light','pal','stop','breakpoints','pilot','parameter'):
            raise ValueError('未知的试跑指令')
        with self.lock:
            self._verify(d)
            if op=='stop':
                self._end()
                return dict(ok=True,alive=False,paused=True)
            if op=='pause' and not self.player:return dict(ok=True,alive=False,paused=True)
            if not self.player_available():raise Offline('当前环境无法启动 Godot。请使用 Windows x64 完整包，或查看安装说明。')
            if op=='load' and not self.paused:raise ValueError('请先暂停试跑')
            if op=='load':
                if d.get('id') not in ('demo','manual','py','c','cpp','local-py','local-native'):raise ValueError('未知的控制器')
                cfg=d.get('config')
                if not isinstance(cfg,dict):raise ValueError('缺少车模配置')
                if cfg.get('mode') not in ('demo','manual','external'):raise ValueError('控制模式无效')
                if cfg['mode']=='external' and str(d.get('id','')).startswith('local-') and (not self.pick or d['id']!=self.pick['id']):
                    raise ValueError('请在本次会话重新确认本机控制器')
                self.workbench.pause()
            if op in ('load','ping'):p=self._ensure()
            else:p=self.player
            if not p or not p.alive():
                self._end()
                raise Offline('播放器连接已丢失，计时已停止。点击重新连接。')
            if op in ('run','step'):
                if self.bank.working:raise ValueError('请等待回灌结束')
                self._claim()
            if self.claimed and self.session.state!='paused':
                self._end()
                raise Offline('原生状态已改变，独立试跑已停止')
            if op=='parameter':
                if not self.inspecting or not self.pick or self.pick.get('build')!=d.get('build'):
                    raise ValueError('先启动当前 Keil 版本，再选择可调参数')
                parameters=self.pick['keil'].get('parameters',[])
                slot,value=d.get('slot'),d.get('level')
                if type(slot)!=int or not 0<=slot<len(parameters):raise ValueError('该变量未加入调参列表')
                field=parameters[slot]
                if type(value) not in (float,int) or not field['lo']<=value<=field['hi']:
                    raise ValueError('仿真参数越界')
                steps=(value-field['lo'])/field['step']
                if abs(steps-round(steps))>1e-6:raise ValueError('仿真参数不符合步长')
            req={k:d[k] for k in ('op','id','config','input','offset','value','level','raw','record','breakpoints','pilot','slot') if k in d}
            try:
                reply=p.ask(req,timeout=10 if op in ('load','reset') else 1.75)
            except Offline:
                self._end()
                raise
            except Exception:
                if op in ('step','run'):self._release()
                raise
            if op!='ping':
                self.paused=reply['paused']
                if self.paused:self._release()
                if op in ('load','reset'):
                    self._trim()
                    self.last_name=reply.get('name','')
                    if op=='load':
                        self.inspecting=d.get('id')=='local-native' and bool(self.pick and self.pick.get('keil'))
                        self._stamp(d,reply)
                if self.inspecting and op not in ('load','reset') and reply.get('frame'):
                    reply['debug']=self._observe(reply['frame']['tick'],req.get('offset',-1))
            reply['startup']=self.setup_time
            return reply
    def _stamp(self,request,reply):
        # Keep the exact applied engine values. Append UI-only calibration and part associations.
        if not reply.get('record'):return
        current=self._current()
        if not current:return
        path=current/'config.json'
        model=json.loads(path.read_text(encoding='utf-8-sig'))
        calibration=request['config'].get('calibration')
        if isinstance(calibration,dict) and len(json.dumps(calibration,allow_nan=False))<=96000:
            model['calibration']=calibration
        device_ids={v['id'] for v in model['devices']}
        mounts=request.get('mounts') or {}
        mounts={k:v for k,v in mounts.items() if k in device_ids and isinstance(v,str) and len(v)<=256} if isinstance(mounts,dict) else {}
        model['recording']=dict(engine=reply.get('runner'),version='3.7.0',step_ms=5,
            input_hz=200 if model['mode']=='external' else 100,controller=request.get('id'),
            policy='legacy' if model['policy']['legacy'] else '2026-12',mounts=mounts)
        if request.get('id')=='local-native' and self.pick and 'keil' in self.pick:
            report=self.pick['keil']
            model['recording']['keil']={k:report[k] for k in ('cpu','compiler','hash','bindings')}
        path.write_text(json.dumps(model,separators=(',',':'),ensure_ascii=False,allow_nan=False),encoding='utf-8')
    def _current(self):
        current=self.home/'current.txt'
        if not current.is_file():return None
        name=current.read_text(encoding='utf-8-sig').strip()
        folder=(self.home/name).resolve()
        if not name.startswith('run-') or folder.parent!=self.home or not folder.is_dir():raise ValueError('无效的试跑目录')
        return folder
    def _trim(self):
        keep=self._current()
        for f in self.home.glob('run-*'):
            if f.resolve()!=keep and f.resolve().parent==self.home and f.is_dir() and not f.is_symlink():
                shutil.rmtree(f,ignore_errors=True)
    def _store(self,path,label):
        key=secrets.token_hex(16)
        self.files[key]=path
        while len(self.files)>24:
            self.files.pop(next(iter(self.files)))
        return dict(ok=True,token=key,name=label,length=path.stat().st_size)
    def _archive(self,csv_only=False):
        if not self.paused:raise ValueError('先暂停再导出，确保最后一个物理步已写入')
        f=self._current()
        if not f or not list(f.glob('*.frames.gz')):raise ValueError('本轮未录制。请打开记录并重新载入')
        if csv_only:
            import gzip
            name='NeedleMini-vehicle.csv'
            with (self.home/name).open('wb') as out:
                for i,gz in enumerate(sorted(f.glob('*.vehicle.gz'))):
                    with gzip.open(gz,'rb') as fin:
                        if i:fin.readline()
                        shutil.copyfileobj(fin,out)
            return self._store(self.home/name,name)
        objects=sorted(f.glob('*.range'))
        config=(f/'config.json').read_bytes()
        marks=[json.loads(s) for s in (f/'events.ndjson').read_text(encoding='utf-8-sig').splitlines() if s]
        index=[]
        files=[]
        for key in objects:
            begin,end=map(int,key.read_text(encoding='utf-8-sig').split(','))
            if begin<0:continue
            row=[begin,end]
            for label in ['frames','poses','samples']:
                part=key.with_suffix('.'+label+'.gz')
                row.append(part.stat().st_size)
                files.append(part)
            index.append(row)
        info=json.dumps(dict(config=json.loads(config),blocks=index,events=marks),separators=(',',':'),ensure_ascii=False).encode()
        name='NeedleMini.nmr'
        with (self.home/name).open('wb') as out:
            out.write(struct.pack('<4sII',b'NMR3',len(info),0))
            out.write(info)
            for part in files:
                with part.open('rb') as fin:shutil.copyfileobj(fin,out)
        return self._store(self.home/name,name)
    def _sensors(self):
        if not self.paused:raise ValueError('请暂停后导出')
        f=self._current()
        if not f or not list(f.glob('*.samples.gz')):raise ValueError('本轮没有记录')
        name='NeedleMini-measurements.zip'
        with zipfile.ZipFile(self.home/name,'w',zipfile.ZIP_STORED,allowZip64=True) as z:
            for source in sorted(f.iterdir()):
                if source.name in ('config.json','events.ndjson') or source.suffix in ('.gz','.range'):z.write(source,source.name)
            for script in ('needle.py','unpack.py'):
                source=self.root/'sdk'/script
                if source.is_file():z.write(source,script)
        return self._store(self.home/name,name)
    def _measurement_csv(self,d):
        if not self.paused:raise ValueError('请暂停后导出')
        folder=self._current()
        if not folder or not (folder/'config.json').is_file():raise ValueError('本轮没有记录，启用录制后再运行')
        import runpy
        label='NeedleMini-'+d['op']+'.csv'
        dest=self.home/label
        sdk=self.root/'sdk'
        runpy.run_path(str(sdk/'reference.py'))['export'](folder,dest,d,runpy.run_path(str(sdk/'needle.py'))['frames'])
        return self._store(dest,label)
    def files_api(self,d):
        self._verify(d)
        with self.lock:
            op=d.get('op')
            if op=='replay':return self._archive()
            if op=='csv':return self._archive(True)
            if op in ('posts','reference'):return self._measurement_csv(d)
            if op=='sensors':return self._sensors()
            if op=='setup':return self._store(self.root/'LOCAL-SETUP.md','LOCAL-SETUP.md')
            if op in ('sw','sdk'):
                name='NeedleMini_SW.zip' if op=='sw' else 'NeedleMini_SDK.zip'
                path=self.root/'models'/name
                if not path.is_file():raise ValueError('内置文件缺失，请检查插件完整性')
                return self._store(path,name)
            if op=='read':
                p=self.files.get(d.get('token'))
                if not p or not p.exists():raise ValueError('文件已失效')
                start=d.get('offset',0)
                if type(start)!=int or start<0 or start>p.stat().st_size:raise ValueError('偏移无效')
                with p.open('rb') as f:
                    f.seek(start)
                    return ('application/octet-stream',f.read(4*1024*1024))
            raise ValueError('未注册的输出')

    def _execute(self,args,timeout=240,*,family=False):
        child=subprocess.Popen(list(map(str,args)),cwd=self.home,stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE,**_hidden())
        self.helper=child
        job=_private_job(child) if family else None
        try:
            output,errors=child.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            child.terminate()
            child.wait(timeout=2)
            raise ValueError('选择或转换超时，请重试')
        finally:
            _release_job(job)
            self.helper=None
        if child.returncode==3:raise ValueError('操作已取消')
        if child.returncode!=0:raise ValueError((errors or output or b'Import failed').decode('utf-8','replace').strip()[-1300:])
        return output.decode('utf-8','replace').strip()
    def _pick_controller(self,check_only=False):
        with tempfile.TemporaryDirectory(dir=self.home,prefix='source-') as tmp:
            stage=Path(tmp)
            label=self._execute([self.root/'runtime'/'ChooseController.exe',stage])
            path=next(stage.glob('controller.*'))
            kind='local-py' if path.suffix=='.py' else 'local-native'
            runtime=self.root/'runtime'
            if kind=='local-py':
                self._execute([runtime/'python'/'python.exe','-I','-B','-X','utf8','-c',
                    'import pathlib,sys;compile(pathlib.Path(sys.argv[1]).read_bytes(),"controller.py","exec")',path])
            else:
                expected=self._execute([runtime/'python'/'python.exe','-I','-B',runtime/'compile_controller.py',
                                        path,stage/'controller.exe',self.home],140,family=True)
                if expected!=hashlib.sha256((stage/'controller.exe').read_bytes()).hexdigest():
                    raise ValueError('控制器文件校验失败，请重试')
                path=stage/'controller.exe'
            item=dict(id=kind,label=label,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            if check_only:return dict(ok=True,controller=item)
            folder=self.home/'chosen'
            folder.mkdir(exist_ok=True)
            shutil.copyfile(path,folder/path.name)
            self.pick=item
            return dict(ok=True,controller=self.pick)
    def _keil_helper(self,mode,stage):
        runtime=self.root/'runtime'
        return json.loads(self._execute([runtime/'python'/'python.exe','-I','-B','-X','utf8',
            runtime/'keil'/'build.py',mode,stage,self.home],180,family=True))

    def _choose_keil(self):
        # Paths only come from the native picker. The renderer receives an opaque
        # session handle, not filesystem access or a way to choose arbitrary paths.
        with tempfile.TemporaryDirectory(dir=self.home,prefix='keil-open-') as tmp:
            stage=Path(tmp)
            self._execute([self.root/'runtime'/'ChooseController.exe',stage,'--keil'])
            selected=(stage/'selection.txt').read_text(encoding='utf-8-sig').strip()
            info=self._keil_helper('inspect',stage)
            token=secrets.token_hex(16)
            self.keil=(token,selected,info['digest'],info['label'])
            # Stable, local, opaque profile key. No project path or authority to reopen it.
            profile=hashlib.sha256(str(Path(selected).resolve()).casefold().encode('utf8')).hexdigest()
            return dict(ok=True,token=token,label=info['label'],targets=info['targets'],profile=profile)

    def _build_keil(self,options):
        if not self.keil or options.get('token')!=self.keil[0]:
            raise ValueError('工程未选择或已过期，请重新选择')
        _,selected,digest,label=self.keil
        with tempfile.TemporaryDirectory(dir=self.home,prefix='keil-build-',ignore_cleanup_errors=True) as tmp:
            stage=Path(tmp)
            (stage/'selection.txt').write_text(selected,encoding='utf8')
            request=dict(index=options.get('index'),digest=digest,settings=options.get('settings',{}))
            (stage/'request.json').write_text(json.dumps(request,allow_nan=False),encoding='utf8')
            try:
                info=self._keil_helper('build',stage)
            except ValueError as error:
                issues=stage/'issues.json'
                if issues.is_file() and not issues.is_symlink() and issues.stat().st_size<=100000:
                    error.issues=json.loads(issues.read_text('utf8'))
                raise
            exe=stage/'controller.exe'
            if hashlib.sha256(exe.read_bytes()).hexdigest()!=info['sha256']:
                raise ValueError('Keil 仿真程序校验失败')
            item=dict(id='local-native',label=label+' · '+info['cpu'],sha256=info['sha256'],keil=info)
            if not options.get('check',False):
                with self.lock:
                    if self.closed.is_set() or not self.paused:raise ValueError('请暂停后重新导入')
                    self.bank.store(exe,item,request['settings'])
                    self._end()
                    folder=self.home/'chosen'
                    folder.mkdir(exist_ok=True)
                    exe.replace(folder/'controller.exe')
                    self.pick=item
                    for filename in ('keil-serial.txt','keil-observe.txt'):
                        try:(folder/filename).unlink(missing_ok=True)
                        except OSError:pass
            return dict(ok=True,controller=item)

    def reinject(self,data):
        self._verify(data)
        with self.lock:
            op=data.get('op')
            if op in ('load-build','launch','begin') and (self.busy or not self.paused):
                raise ValueError('请先暂停试跑并等待编译完成')
            if op=='load-build':
                if self.bank.working:raise ValueError('请等待回灌结束')
                key=data.get('build')
                item=self.bank.select(key)
                src=self.bank.program(key)
                folder=self.home/'chosen'
                folder.mkdir(exist_ok=True)
                self._end()
                temp=folder/'controller.next'
                shutil.copyfile(src,temp)
                temp.replace(folder/'controller.exe')
                for name in ('keil-serial.txt','keil-observe.txt'):(folder/name).unlink(missing_ok=True)
                self.pick=item
                return dict(controller=item)
            return self.bank.request(data,self)

    def _observe(self,tick,previous):
        # Godot can advance again before the host receives this reply. Re-read
        # the bounded tail by input tick so future samples and rejected polls
        # are still available to the next request.
        path=self.home/'chosen'/'keil-observe.txt'
        if not path.is_file() or path.resolve()!=path:return []
        try:
            with path.open('rb') as f:
                size=f.seek(0,2)
                f.seek(max(0,size-131072))
                data=f.read(131072)
        except OSError:return []
        out=[]
        for line in reversed(data.decode('ascii',errors='replace').splitlines()[-256:]):
            try:
                stamp,*fields=line.split(',')
                when=int(stamp)
                if when<previous:break
                if not 0<=when<tick or not fields or len(fields)>32:continue
                values={}
                for pair in fields:
                    k,v=pair.split('=')
                    if re.fullmatch('[A-Za-z_][A-Za-z_0-9]{0,30}',k) and math.isfinite(float(v)):
                        values[k]=float(v)
                if values:out.append([when,values])
            except (ValueError,OverflowError):continue
        return out[::-1]

    def _keil_output(self):
        # No filename comes from the client. Show only the current session's serial tail.
        if not self.pick or 'keil' not in self.pick:
            raise ValueError('请先载入 Keil 工程')
        path=self.home/'chosen'/'keil-serial.txt'
        if not path.is_file():return dict(ok=True,text='')
        if path.resolve()!=path:raise ValueError('无法读取运行输出')
        with path.open('rb') as stream:
            length=stream.seek(0,2)
            stream.seek(max(0,length-8192))
            data=stream.read(8192)
        if length>8192 and b'\n' in data:data=data.split(b'\n',1)[1]
        try:text=data.decode('utf8')
        except UnicodeError:text=data.decode('gb18030',errors='replace')
        return dict(ok=True,text=''.join(c for c in text if c in '\r\n\t' or c.isprintable()))

    def converter(self,d):
        self._verify(d)
        op=d.get('op')
        if op=='status':return dict(ok=True,busy=self.busy,result=self.result)
        if op=='keil-output':
            with self.lock:return self._keil_output()
        if op not in ('cad','controller','check','keil-open','keil-build'):raise ValueError('未注册的转换操作')
        with self.lock:
            if self.busy:raise ValueError('另一个转换仍在进行')
            if not self.paused:raise ValueError('请先暂停试跑')
            if op=='controller':self._end()
            config=d.get('config','')
            if op=='keil-build':
                if not isinstance(config,dict) or len(json.dumps(config,allow_nan=False))>8192:
                    raise ValueError('工程配置无效')
            elif not isinstance(config,str) or len(config)>100 or any(c in config for c in '"\r\n\x00'):raise ValueError('配置名无效')
            self.result=None
            self.busy=True
            def job():
                try:
                    if op in ('controller','check'):self.result=self._pick_controller(check_only=op=='check')
                    elif op=='keil-open':self.result=self._choose_keil()
                    elif op=='keil-build':self.result=self._build_keil(config)
                    else:
                        out=self.home/('vehicle-'+secrets.token_hex(8)+'.glb')
                        self._execute([self.root/'runtime'/'NeedleSw.exe','--pick',out,config],900)
                        with self.lock:
                            self.result=self._store(out,'NeedleMini-import.glb')
                except Exception as e:self.result={'ok':False,'error':str(e),'issues':getattr(e,'issues',[])}
                finally:self.busy=False
            threading.Thread(target=job,daemon=True,name='Needle-picker').start()
            return dict(ok=True,busy=True)
    def dispose(self):
        self.closed.set()
        self.bank.abort()
        # No kernel/service resolution during removal. The parent job also ends a detached worker.
        if self.player:
            self.player.close(False)
        if self.helper and self.helper.poll() is None:
            try:self.helper.terminate()
            except OSError:pass
        self._release()
        self.temp.cleanup()
