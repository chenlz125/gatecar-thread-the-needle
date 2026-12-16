"""Create an isolated copy in the layout used by the local build scripts."""
from pathlib import Path
from shutil import copy2
import argparse

def stage(dest):
    root=Path(__file__).resolve().parents[1]
    dest=Path(dest).resolve()
    if dest.exists():
        raise SystemExit(f"Choose a new directory with --target. Path already exists: {dest}")
    if dest==root or (root in dest.parents and dest.relative_to(root).parts[0]!='build'):
        raise SystemExit('Use build/ or a separate folder for staging')
    files=[]
    for top in root.iterdir():
        if top.name in ('.git','.github','build'):continue
        for f in (top.rglob('*') if top.is_dir() else [top]):
            rel=f.relative_to(root)
            if not f.is_file() or rel.parts[0] in ('.git','.github','build') or any(
                part in ('.pytest_cache','__pycache__') for part in rel.parts
            ) or f.suffix in ('.pyc','.log','.tmp','.building') or rel.name in ('thread-the-needle.zip','thread-the-needle-local.zip'):continue
            if rel.parts[:2]==('runtime','player') or rel.parts[:3] in [('engineering','tests','obj'),('engineering','tests','bin')]:continue
            if rel.parts[:2]==('engineering','godot') and (len(rel.parts)!=3 or f.suffix not in
                ('.cs','.uid','.godot','.tscn','.sln','.csproj','.cfg')):continue
            if rel.parts[0]=='engineering':
                new=Path(*rel.parts[1:])
                target=dest/new if len(new.parts)==1 else dest/'work'/new
            else:target=dest/'work'/'plugin'/rel
            files.append((f,target))
    dest.mkdir(exist_ok=False,parents=True)
    for src,target in files:
        target.parent.mkdir(exist_ok=True,parents=True)
        copy2(src,target)
    for name in ('reports','testout','tmp','deps'):
        (dest/'work'/name).mkdir(exist_ok=True,parents=True)
    print('Staged',len(files),'files at',dest)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--target',type=Path,default=Path(__file__).resolve().parents[1]/'build'/'source')
    stage(cli.parse_args().target)
