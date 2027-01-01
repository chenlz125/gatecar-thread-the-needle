"""Offline sensor playback for trusted Keil builds. Only NMF1 observations go to stdin."""
import base64
import copy
import hashlib
import json
import math
from pathlib import Path
import secrets
import statistics
import struct
import subprocess
import tempfile
import threading
import time

NUMERIC={'left','right','mag_coilQ','tof','encL','encR','gx','gy','gz','ax','ay','az','mx','my','mz',*('ir'+str(i) for i in range(1,7))}
ALLOWED=NUMERIC|{'t'}
MAX_ROWS=30000
MAX_MS=60000
MAX_IMAGES=24*1024*1024

def finite(x):
    return type(x) in (float,int) and math.isfinite(x)

def record(row):
    if not isinstance(row,dict) or len(row)>96:raise ValueError('回灌数值行无效')
    out={k:v for k,v in row.items() if k in ALLOWED}
    if not all(finite(v) and abs(v)<=2**40 for v in out.values()) or 't' not in out:
        raise ValueError('时间或传感器值不是有效数值')
    for k in ('left','right','mag_coilQ','ir1','ir2','ir3','ir4','ir5','ir6'):
        if k in out and not 0<=out[k]<=4095:raise ValueError(k+' 超出 12 位 ADC 范围')
    for k in ('encL','encR'):
        if k in out and (int(out[k])!=out[k] or abs(out[k])>4294967295):raise ValueError('编码器须为累计脉冲')
    if 'tof' in out and not 0<=out['tof']<=65535:raise ValueError('ToF 距离超出量程')
    return out

def image(row):
    if not isinstance(row,dict) or set(row)!={'t','w','h','gray'}:raise ValueError('图像帧结构无效')
    w,h,data=row['w'],row['h'],row['gray']
    if not finite(row['t']) or type(w)!=int or type(h)!=int or not ((h==1 and 1<=w<=1500) or (1<w<=320 and 1<h<=240)):
        raise ValueError('仅接受原始 CCD 行或不大于 320 × 240 的灰度帧')
    if not isinstance(data,str) or len(data)!=4*((w*h+2)//3):raise ValueError('图像长度不匹配')
    try:raw=base64.b64decode(data,validate=True)
    except ValueError as exc:raise ValueError('图像编码无效') from exc
    if len(raw)!=w*h:raise ValueError('图像尺寸不匹配')
    return row['t'],w,h,raw

def port(name,kind,values,stamp,seq,now,fresh,*,pixels=b'',w=0,h=0,quality=(),aux=()):
    dt=(now-stamp)
    return (struct.pack('<8i2d7i',kind,len(name),seq,3 if fresh else 1,int(dt),w,h,0,
                        stamp*.001,now*.001,len(values),len(quality),len(aux),len(pixels),0,0,0)
            +name.encode('ascii')+struct.pack('<'+'d'*len(values),*values)
            +struct.pack('<'+'i'*len(quality),*quality)+struct.pack('<'+'d'*len(aux),*aux)+pixels)

def encode(rows,images,hold=None):
    if len(rows)>MAX_ROWS or len(images)>4000:raise ValueError('请缩短到一段试跑')
    rows=[record(r) for r in rows]
    if sum(len(q.get('gray','')) for q in images if isinstance(q,dict))>MAX_IMAGES*1.34:
        raise ValueError('图像超过缓存上限')
    pics=[image(q) for q in images]
    if not rows and not pics:raise ValueError('请先导入传感器数据')
    if sum(len(q[-1]) for q in pics)>MAX_IMAGES:raise ValueError('图像超过 24 MiB')
    stamps=[r['t'] for r in rows]
    cam=[p[0] for p in pics]
    for times in (stamps,cam):
        if any(b<=a for a,b in zip(times,times[1:])):raise ValueError('回灌时间必须严格递增')
    start=min(stamps+cam)
    duration=max(stamps+cam)-start
    if duration>MAX_MS+.00001:raise ValueError('请选择不超过 60 秒的时间段')
    intervals=[b-a for a,b in zip(stamps,stamps[1:])]
    if hold is None:hold=max(10,min(120,2*statistics.median(intervals))) if intervals else 10
    if not finite(hold) or not 5<=hold<=500:raise ValueError('保持时间须为 5 至 500 ms')
    available=set().union(*(r.keys() for r in rows)) & NUMERIC
    if not available and not pics:raise ValueError('没有可回灌的传感器通道。轮速不能代替编码器脉冲。')
    missing=[k for k in ('left','right','mag_coilQ','gx','gy','gz','ax','ay','az','encL','encR','tof') if k not in available]
    if not pics:missing.append('eye')
    ticks=1+int(math.ceil(duration/5-1e-8))
    info=dict(ticks=ticks,ms=duration,missing=missing,inputs=sorted(available),pictures=len(pics),empty=0,
              held=0,coalesced=0,skippedImages=0,hold=hold,resets=0,first=start)
    wire=bytearray()
    i=j=-1
    last_count={}
    for tick in range(ticks):
        now=tick*5
        before,eye=i,j
        while i+1<len(rows) and stamps[i+1]-start<=now+1e-7:i+=1
        while j+1<len(pics) and cam[j+1]-start<=now+1e-7:j+=1
        info['coalesced']+=max(i-before-1,0)
        info['skippedImages']+=max(j-eye-1,0)
        ports=[]
        if i>=0 and now-(stamps[i]-start)<=hold:
            row=rows[i]
            fresh=i!=before
            tag=(stamps[i]-start,i+1,now,fresh)
            if not fresh:info['held']+=1
            for k,name in [('left','coilL'),('right','coilR'),('mag_coilQ','coilQ')]:
                if k in row:ports.append(port(name,1,[row[k]],*tag))
            for n in range(1,7):
                k='ir'+str(n)
                if k in row:ports.append(port(k,3,[row[k]],*tag))
            if 'tof' in row:ports.append(port('tof',4,[row['tof']],*tag,quality=[0 if row['tof'] else 1]))
            axes=('gx','gy','gz','ax','ay','az','mx','my','mz')
            if any(k in row for k in axes):
                # The board adapter reads absent axes as zero; they stay absent in the source log.
                accel=not any(k in row for k in axes[:3]+axes[6:])
                subset=axes[3:6] if accel else axes if any(k in row for k in axes[6:]) else axes[:6] if any(k in row for k in axes[3:6]) else axes[:3]
                ports.append(port('imu',5,[row.get(k,0) for k in subset],*tag,aux=[2] if accel else []))
            for k,side in (('encL','rearL'),('encR','rearR')):
                if k not in row:
                    last_count.pop(k,None)
                    continue
                value=row[k]
                change=value-last_count.get(k,value) if fresh else 0
                if abs(change)>32767:
                    change=0;info['resets']+=1
                last_count[k]=value
                ports.append(port(side,7,[value,change],*tag))
        else:last_count.clear()
        if j>=0 and now-(cam[j]-start)<=max(hold,80):
            stamp,w,h,pixels=pics[j]
            new=j!=eye
            ports.append(port('eye',2,[w,h],stamp-start,j+1,now,new,pixels=pixels if new or h==1 else b'',w=w,h=h))
        if not ports:info['empty']+=1
        wire.extend(struct.pack('<3i',0x31464d4e,tick,len(ports)))
        for p in ports:wire.extend(p)
        if len(wire)>64*1024*1024:raise ValueError('回灌内容过大，请缩短区间')
    return bytes(wire),info

def commands(payload,ticks):
    if len(payload)!=32*ticks:raise ValueError('控制器没有对每个输入步返回有效指令')
    values=[]
    for index,(magic,tick,speed,angle,fan) in enumerate(struct.iter_unpack('<ii3d',payload)):
        if magic!=0x31444d43 or tick!=index or not all(map(finite,(speed,angle,fan))) or abs(speed)>8.000001 or abs(angle)>60 or not 0<=fan<=1:
            raise ValueError('控制器返回值越界或步序错误')
        values.append([index*5,round(speed,7),round(angle,7),round(fan*100,6)])
    return values


class Bank:
    """Short-lived versions. Clients receive opaque keys, never a filesystem path."""
    def __init__(self,home):
        self.home=Path(home)
        self.cache=self.home/'debug-builds'
        self.cache.mkdir(exist_ok=True)
        self.items={}
        self.lock=threading.RLock()
        self.token=None
        self.rows=[]
        self.images=[]
        self.bytes=0
        self.process=None
        self.cancelled=False
        self.result=None
        self.working=False
        self.progress=''
    def store(self,exe,item,settings):
        identity=hashlib.sha256(json.dumps([item['keil']['hash'],item['keil']['cpu'],item['keil']['compiler'],settings],
                                             sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        key=secrets.token_hex(12)
        target=self.cache/(key+'.exe')
        payload=Path(exe).read_bytes()
        if hashlib.sha256(payload).hexdigest()!=item['sha256']:raise ValueError('程序摘要不匹配')
        with self.lock:
            if self.working:raise ValueError('请先结束回灌')
            target.write_bytes(payload)
            item['build']=key
            item['versionHash']=identity
            item['settings']=copy.deepcopy(settings)
            for old,val in list(self.items.items()):
                if val['versionHash']==identity:self._forget(old)
            self.items[key]=copy.deepcopy(item)
            while len(self.items)>6:self._forget(next(iter(self.items)))
        return key
    def _forget(self,key):
        self.items.pop(key)
        (self.cache/(key+'.exe')).unlink(missing_ok=True)
    def select(self,key):
        if not isinstance(key,str) or key not in self.items:raise ValueError('本次会话没有该版本，请编译可信工程')
        return copy.deepcopy(self.items[key])
    def program(self,key):
        item=self.select(key)
        path=self.cache/(key+'.exe')
        if path.resolve()!=path or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:
            raise ValueError('已编译版本发生变化，请重新编译')
        return path
    def versions(self):
        return [dict(build=k,hash=v['versionHash'],label=v['label'],cpu=v['keil']['cpu'],compiler=v['keil']['compiler'],
                     source=v['keil']['hash'],bindings=v['keil']['bindings'],settings=v['settings'])
                for k,v in reversed(list(self.items.items()))]
    def _check(self,key):
        if not self.token or key!=self.token:raise ValueError('当前回灌会话已过期')
    def begin(self):
        if self.working:raise ValueError('回灌进行中')
        self.rows=[];self.images=[];self.bytes=0
        self.result=None
        self.token=secrets.token_hex(12)
        return self.token
    def append(self,key,rows,images):
        self._check(key)
        if self.working or not isinstance(rows,list) or not isinstance(images,list):raise ValueError('回灌输入无效')
        if len(rows)>1400 or len(images)>200 or len(self.rows)+len(rows)>MAX_ROWS or len(self.images)+len(images)>4000:
            raise ValueError('回灌数据过多，请缩短区间')
        clean=[record(row) for row in rows]
        size=sum(len(image(item)[-1]) for item in images)
        if self.bytes+size>MAX_IMAGES:raise ValueError('图像超过 24 MiB')
        self.rows.extend(clean)
        self.images.extend(images)
        self.bytes+=size
    def abort(self):
        with self.lock:
            self.cancelled=True
            if self.process and self.process.poll() is None:
                try:self.process.terminate()
                except OSError:pass
    def _run(self,key,wire,meta,bridge):
        path=self.program(key)
        with tempfile.TemporaryDirectory(prefix='play-',dir=self.home,ignore_cleanup_errors=True) as tmp:
            with self.lock:
                if self.cancelled:raise ValueError('已取消回灌')
                child=subprocess.Popen([str(path)],cwd=tmp,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL,**bridge._hidden())
                self.process=child
                job=bridge._private_job(child)
            try:
                payload,_=child.communicate(input=wire,timeout=24)
                if self.cancelled:raise ValueError('已取消回灌')
                if child.returncode:raise ValueError('控制器退出，请检查对应目标的代码和接线')
                out=commands(payload,meta['ticks'])
                return dict(key=key,hash=self.items[key]['versionHash'],values=out)
            except subprocess.TimeoutExpired as exc:
                child.kill()
                child.communicate(timeout=3)
                raise ValueError('控制器响应超时，已停止，检查阻塞循环或缩短区间') from exc
            finally:
                bridge._release_job(job)
                self.process=None
    def launch(self,key,keys,hold,bridge):
        self._check(key)
        if self.working or not isinstance(keys,list) or not 1<=len(keys)<=2:raise ValueError('请选择一或两个已编译版本')
        for k in keys:self.select(k)
        self.cancelled=False
        self.working=True
        self.progress='整理传感器时间轴'
        self.result=None
        def run():
            try:
                wire,meta=encode(self.rows,self.images,hold)
                self.rows=[];self.images=[]
                meta['sha256']=hashlib.sha256(wire).hexdigest()
                results=[]
                for n,k in enumerate(keys):
                    self.progress='回灌版本 '+('A' if n==0 else 'B')
                    results.append(self._run(k,wire,meta,bridge))
                result=dict(meta=meta,runs=results)
            except Exception as exc:
                result=dict(problem=str(exc)[:210] if isinstance(exc,ValueError) else '无法启动回灌，请重新编译后重试')
            with self.lock:
                self.working=False
                self.result=result
                self.token=None
                self.rows=[];self.images=[]
        threading.Thread(target=run,name='Needle-reinject',daemon=True).start()
    def request(self,data,bridge):
        with self.lock:
            op=data.get('op')
            if op=='versions':return dict(items=self.versions())
            if op=='begin':return dict(token=self.begin())
            if op=='append':self.append(data.get('token'),data.get('rows'),data.get('images'))
            elif op=='launch':self.launch(data.get('token'),data.get('builds'),data.get('hold'),bridge)
            elif op=='abort':self.abort()
            elif op=='poll':return dict(busy=self.working,progress=self.progress,result=self.result)
            else:raise ValueError('未知的回灌操作')
            return dict(ok=True)
