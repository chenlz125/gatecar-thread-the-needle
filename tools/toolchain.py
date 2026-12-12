"""Make the offline, single-translation-unit LLVM-MinGW kit from the pinned upstream binary distribution."""
from pathlib import Path
from zipfile import ZipFile
import hashlib,sys,os,struct,json,lzma
BASE=Path(__file__).resolve().parents[1]
UPSTREAM='llvm-mingw-20261202-ucrt-x86_64'
EXPECT='89853ceeae5863c9e69b13576d0da910b586aff5b250a3a4c2951cd71b497158'
X='x86_64-w64-mingw32'
bins={'clang-23.exe','libLLVM-23.dll','libclang-cpp.dll','ld.lld.exe','libc++.dll','libunwind.dll'}
libs={'lib'+s+'.a' for s in ('c++','c++abi','unwind','winpthread','mingw32','moldname','mingwex','msvcrt','advapi32','shell32','user32','kernel32','ucrtbase','ucrt','pthread','ws2_32','bcrypt','uuid','ole32','ntdll')}
libs.update(('crtbegin.o','crtend.o','crt2.o'))
def select(s):
    if s.startswith('bin/'):return s[4:] in bins
    if s.startswith('lib/clang/23/include/'):return True
    if s=='lib/clang/23/lib/windows/libclang_rt.builtins-x86_64.a':return True
    if s.startswith('include/'):
        return not s.endswith(('.idl','.inl.wine')) and not s.startswith(('include/ddk/','include/mshtml','include/GL/','include/gdiplus/','include/KHR/'))
    if s.startswith(X+'/lib/'):return s.split('/')[-1] in libs
    return s=='LICENSE.TXT' or s.startswith(X+'/share/mingw32/COPYING')
def main():
    upstream=Path(sys.argv[1]) if len(sys.argv)>1 else BASE.parent/'deps'/(UPSTREAM+'.zip')
    assert hashlib.sha256(upstream.read_bytes()).hexdigest()==EXPECT,'wrong upstream revision'
    output=BASE/'runtime'/'toolchain.xz'
    notices=BASE/'notices'
    notices.mkdir(exist_ok=True)
    table=[]
    with ZipFile(upstream) as z, lzma.open(output,'wb',preset=6) as out:
        out.write(b'NMT1')
        for name in sorted(z.namelist()):
            if name.endswith('/') or not name.startswith(UPSTREAM+'/'):continue
            path=name[len(UPSTREAM)+1:]
            if not select(path):continue
            data=z.read(name)
            if path=='LICENSE.TXT' or '/share/mingw32/' in path:
                (notices/('llvm-mingw-'+path.split('/')[-1])).write_bytes(data)
            table.append((path,len(data),hashlib.sha256(data).hexdigest()))
            s=path.encode('utf8')
            out.write(struct.pack('<HI',len(s),len(data))+s+data)
        out.write(struct.pack('<HI',0,0))
    assert len(set(p.lower() for p,n,h in table))==len(table)
    key=dict(archive=upstream.name,source_sha256=EXPECT,sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
             raw_bytes=sum(n for p,n,h in table),size=output.stat().st_size,files=len(table))
    print(key)
    output.with_suffix('.json').write_text(json.dumps(key,indent=2)+'\n',encoding='utf8')
    (notices/'llvm-mingw-files.sha256').write_text(''.join(h+'  '+p+'\n' for p,n,h in table),encoding='utf8')
if __name__=='__main__':main()
