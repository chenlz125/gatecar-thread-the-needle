"""On-demand C11/C++17 compiler. Runs under the plugin's private Python, outside GateCar."""
from pathlib import Path
import hashlib,json,lzma,os,struct,subprocess,sys,tempfile
HERE=Path(__file__).resolve().parent
def digest(f):
    with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def toolchain(parent):
    kit=parent/'llvm-x64'
    archive=HERE/'toolchain.xz'
    meta=json.loads(archive.with_suffix('.json').read_text('utf8'))
    key=meta['sha256']
    if kit.is_dir():
        if (kit/'.ready').read_text('ascii')!=key:raise ValueError('当前工具链版本不匹配，请重新打开工作室')
        return kit
    if archive.stat().st_size!=meta['size'] or digest(archive)!=key:raise ValueError('离线编译包校验失败，请重新安装完整插件')
    with tempfile.TemporaryDirectory(dir=parent,prefix='llvm-extract-',ignore_cleanup_errors=True) as d:
        tmp=Path(d)/'kit'
        count=total=0
        with lzma.open(archive,'rb') as stream:
            if stream.read(4)!=b'NMT1':raise ValueError('编译包格式无效')
            while True:
                n,length=struct.unpack('<HI',stream.read(6))
                if not n:break
                name=stream.read(n).decode('utf8')
                parts=name.split('/')
                total+=length;count+=1
                if (count>meta['files'] or total>meta['raw_bytes'] or n>1024 or
                    ':' in name or '\\' in name or any(p in ('','.','..') or p!=p.rstrip('. ') for p in parts)):
                    raise ValueError('编译包条目无效')
                dest=tmp.joinpath(*parts)
                if not dest.parent.is_dir():dest.parent.mkdir(exist_ok=True,parents=True)
                with dest.open('xb') as f:
                    while length:
                        data=stream.read(min(1048576,length))
                        if not data:raise ValueError('编译包不完整')
                        f.write(data);length-=len(data)
            if length or stream.read(1) or count!=meta['files'] or total!=meta['raw_bytes']:raise ValueError('编译包未通过完整性检查')
        (tmp/'.ready').write_text(key,'ascii')
        tmp.rename(kit)
    return kit
def compiler(cache,work):
    kit=toolchain(Path(cache).resolve())
    base=Path(os.environ['SystemRoot'])
    env={k:os.environ[k] for k in ('SystemRoot','WINDIR','SystemDrive','COMSPEC','PATHEXT','NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE') if k in os.environ}
    env.update(PATH=os.pathsep.join(map(str,(kit/'bin',base/'System32',base))),TEMP=str(work),TMP=str(work))
    argv=[kit/'bin'/'clang-23.exe','--target=x86_64-w64-windows-gnu','-fuse-ld=lld','-rtlib=compiler-rt','-unwindlib=libunwind',
         '-O2','-static','-s','-Wl,--no-insert-timestamp','-fno-color-diagnostics','-ferror-limit=6','-Wall']
    return argv,env
def compile_file(source,target,cache):
    source=Path(source).resolve();target=Path(target).resolve()
    cpp=source.suffix=='.cpp'
    if not cpp and source.suffix!='.c':raise ValueError('仅支持 .c 与 .cpp')
    argv,env=compiler(cache,target.parent)
    if cpp:argv+=['--driver-mode=g++','-std=c++17','-stdlib=libc++']
    else:argv+=['-std=c11']
    argv+=['-I',HERE.parent/'sdk',source,'-o',target]
    p=subprocess.run(list(map(str,argv)),cwd=target.parent,env=env,stdin=subprocess.DEVNULL,capture_output=True,
                     creationflags=subprocess.CREATE_NO_WINDOW,timeout=58)
    if p.returncode or not target.is_file():
        msg=(p.stderr or p.stdout).decode('utf-8','replace').replace(str(source),'controller'+source.suffix)
        raise ValueError('控制器编译失败\n'+(msg[:1130] or str(p.returncode)))
    return digest(target)
if __name__=='__main__':
    try:
        print(compile_file(*sys.argv[1:]))
    except Exception as exc:
        sys.stderr.buffer.write(str(exc).encode('utf-8','replace'));sys.exit(1)
