"""Only ship self-contained STEP. Replace any per-machine header fields before archiving."""
from pathlib import Path
import re, hashlib
base=Path(__file__).resolve().parent
for k in ['CCD_LINE','ANALOG_VIDEO']:
 path=base/'native'/(k+'.step')
 data=path.read_bytes()
 name=('NeedleMini_'+k+'.step').encode('ascii')
 start=data.index(b'FILE_NAME')
 end=data.index(b';',start)+1
 entry=b"FILE_NAME('"+name+b"', '2026-12-12T00:00:00', ('NeedleMini'), ('NeedleMini'), 'SOLIDWORKS 2026', 'STEP', '');"
 public=data[:start]+entry+data[end:]
 assert public.startswith(b'ISO-10303-21;') and public.rstrip().endswith(b'END-ISO-10303-21;')
 for exposed in [b'\\Users\\',b'/Users/',b'Documents\\Codex',b'@gmail',b':\\',b':/']:
  assert exposed.lower() not in public.lower(),exposed
 (base/(k+'.step')).write_bytes(public)
 print(k,'STEP',len(public),'sha-256',hashlib.sha256(public).hexdigest())

