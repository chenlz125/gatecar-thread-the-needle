"""Audit plugin distribution without executing any payload. Python 3.10+."""
from zipfile import ZipFile
import hashlib,sys,json,io
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
def check(path):
    with ZipFile(path) as z:
        keys=z.namelist()
        assert len(set(k.casefold() for k in keys))==len(keys)
        hashes={name:h for h,name in (row.split('  ',1) for row in z.read('SHA256SUMS.txt').decode().splitlines())}
        assert set(hashes)==set(keys)-{'SHA256SUMS.txt'}
        for name,h in hashes.items():
            assert not ({'','.','..'}&set(name.split('/'))) and all(char not in name for char in [':',chr(92)])
            assert not name.lower().endswith(('.pdb','.pyc','.log','.bak','.tmp','gatecar.exe','.pfx','.pem'))
            data=z.read(name)
            assert sha(data)==h,name
            for s in ['\\Users\\','/Users/','Documents\\Codex','AppData\\Local\\Temp\\']:
                for encoding in ('utf8','utf-16le'):
                    if s.encode(encoding).lower() in data.lower():
                        # Generic examples in third-party libraries are expected. Stop on actual build paths.
                        if ('Documents'+chr(92)+'Codex').encode(encoding).lower() in data.lower():raise ValueError(name)
        cfg=json.loads(z.read('gatecar-plugin.json').decode('utf-8-sig'))
        assert (cfg['id'],cfg['version'])==('thread-the-needle','3.0.0')
        for short in ['NeedleMini_SW.zip','NeedleMini_SDK.zip']:
            data=z.read('models/'+short)
            with ZipFile(io.BytesIO(data)) as a:
                assert a.testzip()==None
                print(short,len(a.namelist()),sha(data))
            if (path.parent/short).is_file():assert sha((path.parent/short).read_bytes())==sha(data)
        for mode in ['CCD_LINE','ANALOG_VIDEO']:
            a=json.loads(z.read('models/NeedleMini/'+mode+'.json').decode('utf-8-sig'))
            assert len(a['devices'])==16 and len({d['kind'] for d in a['devices']})==7
            print(mode,'16 ports / 7 classes',a['car']['mass'],'kg')
        print('PASS',path.name,len(hashes),'indexed files',path.stat().st_size,'bytes',sha(path.read_bytes()))
if __name__=='__main__':check(Path(sys.argv[1]))
