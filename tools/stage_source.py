"""Create an isolated copy in the same layout as the 3.0 reproducible build."""
from pathlib import Path
from shutil import copy2
import argparse

def stage(dest):
    root=Path(__file__).resolve().parents[1]
    dest=Path(dest).resolve()
    if dest.exists():
        raise SystemExit(f"Choose a new directory with --target. Path already exists: {dest}")
    files=[]
    for f in root.rglob('*'):
        rel=f.relative_to(root)
        if not f.is_file() or rel.parts[0] in ('.git','.github','build') or any(
            part in ('.pytest_cache','__pycache__') for part in rel.parts
        ) or f.suffix in ('.pyc','.log','.tmp','.building') or rel.name=='thread-the-needle.zip':continue
        if rel.parts[:2]==('runtime','player'):continue
        if rel.parts[:2]==('engineering','unity') and rel.parts[2] not in ('Assets','Packages','ProjectSettings'):continue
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
