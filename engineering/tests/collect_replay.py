from pathlib import Path
import json,sys,subprocess
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'plugin'))
from bridge import Studio
class Export:
    paused=True
    _store=staticmethod(lambda p,n:p)
    def _current(self):return self.source
    def _trim(self):return
def test(home,folder):
    x=Export();x.home=home;x.source=folder
    dst=Studio._archive(x)
    r=home/'actual.nmr'
    dst.replace(r)
    csv=Studio._archive(x,True)
    subprocess.run(['node',str(root/'tests'/'replay.mjs'),r,csv,folder],check=True)
if __name__=='__main__':
 home=root/'testout'/('wire-unity' if '--unity' in sys.argv else 'wire-harness')
 for folder in sorted(home.glob('run-*'),key=lambda x:x.stat().st_mtime,reverse=True)[:4]:
    if list(folder.glob('*.range')):test(home,folder)

