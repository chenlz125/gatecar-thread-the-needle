"""Build the self-contained Godot Windows plugin. Never include editor caches or test files."""
from pathlib import Path
import hashlib, zipfile, os, json, sys, time, tempfile
ROOT=Path(__file__).resolve().parents[1]
NAMES=('gatecar-plugin.json','entry.py','bridge.py','editor.js','map-editor.html','scene.json','README.md','NOTICE.md','LICENSE','CHANGELOG.md','LOCAL-SETUP.md')
def sources(folder):
    return sorted(p for p in folder.rglob('*') if p.is_file() and p.suffix.lower() not in ('.pdb','.pyc','.log','.bak','.tmp') and not any(k.startswith('.') or k=='__pycache__' or k.endswith('DoNotShip') for k in p.relative_to(ROOT).parts))
def add(z,filename,data):
    name=filename.replace('\\','/')
    if set(name.split('/'))&{'','.','..'} or ':' in name:raise ValueError(name)
    header=zipfile.ZipInfo(name,(2026,12,16,0,0,0))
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
    for folder in ('models','studio','sdk','notices','runtime/python','runtime/examples','runtime/keil'):
        yield from sources(ROOT/folder)
    for name in ('NeedleSw.exe','ChooseController.exe','compile_controller.py',
                 'toolchain.json','toolchain.xz','godot_runtime.py','godot-win64.zip','godot-win64.json'):
        yield ROOT/'runtime'/name
    for name in ('Build-Local.ps1','tools/package.py','tools/pack_godot.py','tools/build_godot.py','tools/stage_source.py',
                 'engineering/tools/verify.py','engineering/cadC/ChooseController.cs'):
        yield ROOT/name
    for f in sorted((ROOT/'engineering/godot').iterdir()):
        if f.is_file() and f.suffix in {'.cs','.uid','.godot','.tscn','.sln','.csproj','.cfg'}:
            yield f

def assemble(output=None):
    deps=('runtime/python/python.exe','runtime/python/python314.zip','runtime/NeedleSw.exe',
          'runtime/keil/build.py','runtime/keil/project.py','runtime/keil/adapt.py','runtime/keil/instruments.py',
          'runtime/keil/reinject.py','studio/evidence.js','studio/diagnostics.js','studio/experiments.js','studio/diagnostics.css',
          'runtime/keil/nt1.py','sdk/needle_tune.h','sdk/NT1.md','studio/tuning.js','studio/nt1.js','studio/metrics.js','studio/alignment.js','studio/tuning.css',
          'runtime/keil/stc.h','runtime/keil/port.h','runtime/keil/seekfree.h','runtime/keil/utility.h','runtime/keil/sim.c',
          'studio/keil.js','sdk/Keil5.md','sdk/keil-demo/NeedleCar.uvproj',
          'studio/lab.js','studio/vision.js','studio/signals.js','studio/oscilloscope.js','studio/connection.js','studio/lab.css','sdk/needle_debug.h',
          'runtime/keil/reinject.py',
          'runtime/ChooseController.exe','runtime/toolchain.xz','runtime/toolchain.json',
          'runtime/compile_controller.py','models/NeedleMini_SW.zip','models/NeedleMini_SDK.zip',
          'models/NeedleMini/CCD_LINE.glb','models/NeedleMini/ANALOG_VIDEO.glb',
          'runtime/examples/guide-c.exe','runtime/examples/guide-cpp.exe','studio/index.html','studio/boot.js','studio/main.js',
          'studio/heats.js','studio/rules.js','engineering/godot/RouteBook.cs','sdk/规则与验收.md',
          'runtime/godot-win64.zip','runtime/godot-win64.json','runtime/godot_runtime.py',
          'engineering/godot/project.godot','engineering/godot/GodotWorld.cs','engineering/godot/Player.cs',
          'notices/GODOT-LICENSE.txt','notices/GODOT-COPYRIGHT.txt','notices/DOTNET-LICENSE.txt',
          'notices/DOTNET-THIRD-PARTY-NOTICES.txt')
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
            if name=='runtime/godot-win64.zip':
                meta=json.loads((ROOT/'runtime/godot-win64.json').read_bytes())
                if hashlib.sha256(data).hexdigest()!=meta['sha256']:
                    raise ValueError('Godot export hash mismatch')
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
    args=cli.parse_args()
    sdk()
    assemble(args.output)
