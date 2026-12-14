"""Build a public package by default. A local Unity package requires an explicit flag."""
from pathlib import Path
import hashlib, zipfile, os, json, sys, time, tempfile
ROOT=Path(__file__).resolve().parents[1]
NAMES=('gatecar-plugin.json','entry.py','bridge.py','editor.js','map-editor.html','scene.json','README.md','NOTICE.md','LICENSE','CHANGELOG.md','LOCAL-SETUP.md')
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
def distribution(local=False):
    yield from (ROOT/f for f in NAMES)
    for folder in ('models','studio','sdk','notices'):
        yield from sources(ROOT/folder)
    # Both variants keep the full offline controller toolchain. Only --local-player
    # can add a built player. Never pick up an editor cache or a previous build.
    for name in ('NeedleSw.exe','ChooseController.exe','compile_controller.py','toolchain.json','toolchain.xz'):
        yield ROOT/'runtime'/name
    for folder in ('python','examples'):
        yield from sources(ROOT/'runtime'/folder)
    if local:
        yield from sources(ROOT/'runtime'/'player')
    else:
        for name in ('Build-Local.ps1','tools/package.py','tools/stage_source.py',
                     'engineering/tools/Build-Player.ps1','engineering/tools/verify.py'):
            yield ROOT/name
        for folder in ('Assets','Packages','ProjectSettings'):
            yield from sources(ROOT/'engineering'/'unity'/folder)

def assemble(output=None, *, local=False):
    if local:
        sdk()
    deps=('runtime/python/python.exe','runtime/python/python314.zip','runtime/NeedleSw.exe',
          'runtime/ChooseController.exe','runtime/toolchain.xz','runtime/toolchain.json',
          'runtime/compile_controller.py','models/NeedleMini_SW.zip','models/NeedleMini_SDK.zip',
          'models/NeedleMini/CCD_LINE.glb','models/NeedleMini/ANALOG_VIDEO.glb',
          'runtime/examples/guide-c.exe','runtime/examples/guide-cpp.exe','studio/index.html')
    if local:
        deps+=('runtime/player/NeedleMini.exe','runtime/player/UnityPlayer.dll',
               'runtime/player/NeedleMini_Data/Managed/Assembly-CSharp.dll')
    else:
        deps+=('engineering/unity/Assets/Editor/NeedleBuild.cs','engineering/unity/ProjectSettings/ProjectVersion.txt')
    for name in deps:
        if not (ROOT/name).is_file(): raise SystemExit('Missing required payload '+name)
    output=Path(output or ROOT/('thread-the-needle-local.zip' if local else 'thread-the-needle.zip'))
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent,prefix=output.name+'.',suffix='.building',delete=False) as fh:
        temp=Path(fh.name)
    digests=[]
    with zipfile.ZipFile(temp,'w') as z:
        for f in distribution(local):
            data=f.read_bytes()
            name=f.relative_to(ROOT).as_posix()
            if not local and ('runtime/player/' in name.lower() or 'unityplayer' in name.lower() or
                              'needlemini_data/' in name.lower() or f.name.lower() in ('needlemini.exe','unity.exe')):
                raise ValueError('Unexpected player or editor in public package: '+name)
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
if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',nargs='?')
    cli.add_argument('--local-player',action='store_true',help='Private build only. Do not publish.')
    args=cli.parse_args()
    assemble(args.output,local=args.local_player)

