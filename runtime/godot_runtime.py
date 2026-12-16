"""Extract only the bundled Godot worker to the private directory of this run."""
import hashlib
import json
from pathlib import Path
import shutil
from zipfile import ZipFile

def check_members(package, meta):
    entries = package.infolist()
    names = {e.filename.casefold() for e in entries}
    required = {'needlemini.exe', 'needlemini.pck'}
    if not required <= names or len(names) != len(entries) or not 3 <= len(names) <= 1800:
        raise ValueError('Godot 运行包清单异常，请重新安装完整插件。')
    for dll in ('NeedleMini.dll', 'GodotSharp.dll', 'coreclr.dll', 'hostfxr.dll', 'hostpolicy.dll'):
        if not any(n.endswith('/'+dll.lower()) for n in names):
            raise ValueError('Godot 运行包缺少 '+dll)
    size = sum(e.file_size for e in entries)
    if size != meta['unpacked'] or size > 512*1024*1024 or len(entries) != meta['files']:
        raise ValueError('Godot 运行包大小不符。')
    for e in entries:
        if (e.orig_filename != e.filename or e.is_dir() or e.flag_bits & 1 or '\\' in e.filename or ':' in e.filename or
            any(p in ('', '.', '..') or p != p.rstrip(' .') for p in e.filename.split('/')) or
            (e.external_attr >> 16) & 0o170000 == 0o120000):
            raise ValueError('Godot 运行包包含无效路径。')
    return entries

def inspect(runtime):
    archive=runtime/'godot-win64.zip'
    meta=json.loads((runtime/'godot-win64.json').read_text(encoding='utf8'))
    expected={'engine':'4.6.3','solver':'Jolt 3D','platform':'win-x64','physicsHz':1000,'sampleHz':200}
    if any(meta.get(k)!=v for k,v in expected.items()):
        raise ValueError('Godot 版本、平台或时钟与当前插件不匹配。')
    sha=hashlib.sha256()
    with archive.open('rb') as stream:
        for block in iter(lambda:stream.read(1048576),b''):sha.update(block)
    if sha.hexdigest()!=meta.get('sha256'):
        raise ValueError('Godot 运行包校验失败，请重新安装完整插件。')
    return archive,meta

def prepare(runtime, home):
    archive,meta=inspect(runtime)
    home=Path(home).resolve()
    if shutil.disk_usage(home).free < meta['unpacked']+16777216:
        raise ValueError('临时目录空间不足，请释放磁盘空间后重试。')
    dest=home/'godot'
    dest.mkdir()
    with ZipFile(archive) as z:
        for e in check_members(z,meta):
            path=dest.joinpath(*e.filename.split('/'))
            path.parent.mkdir(exist_ok=True,parents=True)
            with z.open(e) as src,path.open('xb') as out:
                shutil.copyfileobj(src,out,1024*1024)
    return dest/'NeedleMini.exe'
