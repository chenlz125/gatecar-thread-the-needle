"""Make a self-contained, versioned Windows runner from the checked Godot export."""
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
runtime=ROOT/'runtime'
sys.path.insert(0,str(runtime))
from godot_runtime import check_members

def pack(source):
    source=Path(source).resolve(strict=True)
    output=runtime/'godot-win64.zip'
    out=output.with_suffix('.building')
    meta={'engine':'4.6.3','solver':'Jolt 3D','platform':'win-x64','physicsHz':1000,
          'sampleHz':200,'unpacked':0,'files':0}
    assert (source/'NeedleMini.exe').is_file() and (source/'NeedleMini.pck').is_file()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(source.rglob('*')):
            rel=f.relative_to(source)
            if not f.is_file() or f.suffix.lower() in ('.pdb','.log','.tmp','.bak') or f.name.endswith('.console.exe'):
                continue
            if len(rel.parts)==1 and f.name not in ('NeedleMini.exe','NeedleMini.pck'):continue
            if len(rel.parts)>1 and not rel.parts[0].startswith('data_NeedleMini_'):continue
            item=zipfile.ZipInfo(rel.as_posix(),(2026,12,16,0,0,0))
            item.external_attr=0o100644<<16
            item.create_system=3
            z.writestr(item,f.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
            meta['unpacked']+=f.stat().st_size
            meta['files']+=1
    with zipfile.ZipFile(out) as z:
        check_members(z,meta)
        if z.testzip() is not None:raise ValueError('Damaged worker')
    meta['sha256']=hashlib.sha256(out.read_bytes()).hexdigest()
    out.replace(output)
    output.with_suffix('.json').write_bytes((json.dumps(meta,indent=2)+'\n').encode())
    print('Packaged',output,output.stat().st_size,meta)
if __name__=='__main__':pack(sys.argv[1])
