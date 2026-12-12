"""Build the standalone v3 plugin (Windows x64). No dependency downloads at install time."""
from pathlib import Path
import hashlib, zipfile, os, json, sys, time, tempfile
ROOT=Path(__file__).resolve().parents[1]
NAMES=('gatecar-plugin.json','entry.py','bridge.py','editor.js','map-editor.html','scene.json','README.md','NOTICE.md','LICENSE','CHANGELOG.md')
def sources(folder):
    return sorted(p for p in folder.rglob('*') if p.is_file() and p.suffix.lower() not in ('.pdb','.pyc','.log','.bak','.tmp') and not any(k.startswith('.') or k=='__pycache__' or k.endswith('DoNotShip') for k in p.relative_to(ROOT).parts))
def add(z,filename,data):
    name=filename.replace('\\','/')
    if set(name.split('/'))&{'','.','..'} or ':' in name:raise ValueError(name)
    header=zipfile.ZipInfo(name,(2026,12,12,0,0,0))
    header.compress_type=zipfile.ZIP_STORED if Path(name).suffix.lower() in ('.zip','.mp4','.png','.xz') else zipfile.ZIP_DEFLATED
    header.external_attr=0o100644<<16
    header.create_system=3
    z.writestr(header,data,compresslevel=6)
def sdk():
    file=ROOT/'models'/'NeedleMini_SDK.zip'
    with zipfile.ZipFile(file,'w') as z:
        for src in sources(ROOT/'sdk'):add(z,src.relative_to(ROOT/'sdk').as_posix(),src.read_bytes())
    return file
def distribution():
    yield from (ROOT/f for f in NAMES)
    for folder in ('models','runtime','studio','sdk','notices'):
        yield from sources(ROOT/folder)
def assemble(output=None):
    sdk()
    deps=('runtime/player/NeedleMini.exe','runtime/player/UnityPlayer.dll','runtime/player/NeedleMini_Data/Managed/Assembly-CSharp.dll','runtime/python/python.exe','runtime/NeedleSw.exe','runtime/ChooseController.exe','runtime/toolchain.xz','runtime/toolchain.json','runtime/compile_controller.py','models/NeedleMini_SW.zip','models/NeedleMini/CCD_LINE.glb','models/NeedleMini/ANALOG_VIDEO.glb','runtime/examples/guide-c.exe','runtime/examples/guide-cpp.exe','studio/index.html')
    for name in deps:
        if not (ROOT/name).is_file(): raise SystemExit('Missing required payload '+name)
    output=Path(output or ROOT/'thread-the-needle.zip')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent,prefix=output.name+'.',suffix='.building',delete=False) as fh:
        temp=Path(fh.name)
    digests=[]
    with zipfile.ZipFile(temp,'w') as z:
        for f in distribution():
            data=f.read_bytes()
            name=f.relative_to(ROOT).as_posix()
            add(z,name,data)
            digests.append(hashlib.sha256(data).hexdigest()+'  '+name)
        add(z,'SHA256SUMS.txt',('\n'.join(digests)+'\n').encode('utf-8'))
    with zipfile.ZipFile(temp) as z:
        failed=z.testzip()
        if failed:raise IOError(failed)
    try:
        for attempt in range(21):
            if output.exists() and temp.stat().st_size==output.stat().st_size and hashlib.sha256(temp.read_bytes()).digest()==hashlib.sha256(output.read_bytes()).digest():break
            try:
                temp.replace(output)
                break
            except PermissionError:
                if attempt==20:raise
                time.sleep(.5)
    finally:
        if temp.exists():temp.unlink()
    print(output,output.stat().st_size,len(digests),hashlib.sha256(output.read_bytes()).hexdigest())
    return output
if __name__=='__main__':assemble(sys.argv[1] if len(sys.argv)>1 else None)

