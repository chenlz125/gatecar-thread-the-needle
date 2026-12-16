"""Exercise the packaged Windows toolchain without any system-wide development tools."""
from pathlib import Path
import os
import shutil
import sys
import tempfile
import zipfile
import hashlib

def verify(archive):
    with tempfile.TemporaryDirectory(prefix='Needle 编译测试 ') as tmp:
        root=Path(tmp)
        with zipfile.ZipFile(archive) as z:
            z.extractall(root)
        root=next(root.rglob('gatecar-plugin.json')).parent
        sys.path.insert(0,str(root))
        from bridge import Studio
        class ControlledPick(Studio):
            # Only replace the interactive Windows file picker, never the compiler.
            def _execute(self,args,*a,**kw):
                if args[0].name!='ChooseController.exe':
                    return super()._execute(args,*a,**kw)
                (args[1]/('controller.'+self.ext)).write_bytes(self.src)
                return '测试.'+self.ext
        os.environ['PATH']=str(Path(os.environ['SystemRoot'])/'System32')
        assert not any(shutil.which(n) for n in ['clang','gcc','g++','python','godot','dotnet'])
        app=ControlledPick(root,None,None)
        try:
            assert app.player_available()
            assert app.player is None and not app.claimed
            for ext in ['py','c','cpp']:
                app.ext=ext
                app.src=(root/'sdk'/('guide.'+ext)).read_bytes()
                info=app._pick_controller()['controller']
                name='controller.py' if ext=='py' else 'controller.exe'
                assert hashlib.sha256((app.home/'chosen'/name).read_bytes()).hexdigest()==info['sha256']
                app.src=b'print("check only")\n' if ext=='py' else b'int main(void){return 0;}\n'
                other=app._pick_controller(check_only=True)['controller']
                assert other['sha256']!=info['sha256'] and app.pick==info
                assert hashlib.sha256((app.home/'chosen'/name).read_bytes()).hexdigest()==info['sha256']
                assert app.player is None and not app.claimed
                print('PASS',ext,info['id'],'and check-only preserves current program')
                app.src=b'def bad(:\n' if ext=='py' else b'int main( {'
                try:app._pick_controller()
                except ValueError as exc:
                    assert ('SyntaxError' if ext=='py' else 'error:') in str(exc),str(exc)
                else:raise AssertionError('Bad source accepted: '+ext)
                print('PASS',ext,'invalid source rejected')
        finally:app.dispose()

if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve(strict=True))
