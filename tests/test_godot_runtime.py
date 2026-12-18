"""Portable checks for the Windows bundle. Never run the worker on a CI host here."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import zipfile

import pytest


ROOT=Path(__file__).resolve().parents[1]
RUNTIME=ROOT/'runtime'
SPEC=importlib.util.spec_from_file_location('godot_runtime',RUNTIME/'godot_runtime.py')
worker=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(worker)


def test_shipped_godot_project_and_payload_agree():
    archive,meta=worker.inspect(RUNTIME)
    with zipfile.ZipFile(archive) as package:
        files=worker.check_members(package,meta)
        assert all('unityplayer' not in entry.filename.casefold() for entry in files)
        assert not any(entry.filename.lower().endswith(('.pdb','.log')) for entry in files)
    project=(ROOT/'engineering/godot/project.godot').read_text('utf8')
    version=json.loads((ROOT/'gatecar-plugin.json').read_bytes())['version']
    # The historical UI-only 3.3.2 release reuses the published 3.3.1 worker. Pin both the
    # exported binary and all build inputs to that independently verified release.
    worker_version=version
    if version=='3.3.2':
        worker_version='3.3.1'
        assert meta['sha256']=='3e4ea9868ad56b3f50ad1b407b7bda86d1811cbbd65fe658547503d9116a5174'
        sources=hashlib.sha256()
        for path in sorted((ROOT/'engineering/godot').iterdir(),key=lambda p:p.name):
            if path.is_file() and not path.name.startswith('.'):
                sources.update(path.relative_to(ROOT).as_posix().encode()+bytes(1)+hashlib.sha256(path.read_bytes()).digest())
        assert sources.hexdigest()=='db8fc6a1f8c5ccc5ab0006cb2feaf68220853dbec07101461f6fcb55fc54c33c'
    assert f'config/version="{worker_version}"' in project
    assert f'<Version>{worker_version}</Version>' in (ROOT/'engineering/godot/NeedleMini.csproj').read_text('utf8')
    assert '3d/physics_engine="Jolt Physics"' in project
    assert f'common/physics_ticks_per_second={meta["physicsHz"]}' in project
    assert meta['physicsHz']==5*meta['sampleHz']


def fake_payload(tmp_path,extra=None):
    names=['NeedleMini.exe','NeedleMini.pck']+[
        'data_NeedleMini_windows_x86_64/'+n+'.dll'
        for n in ('NeedleMini','GodotSharp','coreclr','hostfxr','hostpolicy')]
    if extra is not None:names.append(extra)
    blob=io.BytesIO()
    with zipfile.ZipFile(blob,'w') as out:
        for name in names:out.writestr(name,b'x')
    raw=blob.getvalue()
    # ZipFile.writestr on Windows converts backslashes to separators before writing.
    # Preserve an actual, noncanonical member name in both ZIP headers.
    if extra==r'a\b':raw=raw.replace(b'a/b',br'a\b')
    archive=tmp_path/'godot-win64.zip'
    archive.write_bytes(raw)
    meta=dict(engine='4.6.3',solver='Jolt 3D',platform='win-x64',physicsHz=1000,sampleHz=200,
              unpacked=len(names),files=len(names),sha256=hashlib.sha256(raw).hexdigest())
    (tmp_path/'godot-win64.json').write_text(json.dumps(meta),encoding='utf8')
    return archive


@pytest.mark.parametrize('bad',['../outside','/root','a/../b','a\\b','a:b','a//b','a./x','NEEDLEMINI.EXE'])
def test_rejects_unsafe_or_duplicate_paths_before_writes(tmp_path,bad):
    fake_payload(tmp_path,bad)
    with pytest.raises(ValueError):worker.prepare(tmp_path,tmp_path)
    assert not (tmp_path/'outside').exists()
    assert not list((tmp_path/'godot').rglob('*'))


def test_corrupt_archive_never_starts_extraction(tmp_path):
    archive=fake_payload(tmp_path)
    archive.write_bytes(archive.read_bytes()+b'z')
    with pytest.raises(ValueError,match='校验'):worker.prepare(tmp_path,tmp_path)
    assert not (tmp_path/'godot').exists()


def test_wrong_clock_never_starts_extraction(tmp_path):
    fake_payload(tmp_path)
    meta=tmp_path/'godot-win64.json'
    data=json.loads(meta.read_bytes())
    data['physicsHz']=60
    meta.write_text(json.dumps(data),encoding='utf8')
    with pytest.raises(ValueError,match='时钟'):worker.prepare(tmp_path,tmp_path)
    assert not (tmp_path/'godot').exists()


def test_runner_is_private_to_its_own_session(tmp_path):
    fake_payload(tmp_path)
    a,b=(tmp_path/'会话 A',tmp_path/'会话 B')
    a.mkdir()
    b.mkdir()
    one=worker.prepare(tmp_path,a)
    two=worker.prepare(tmp_path,b)
    assert one==a/'godot'/'NeedleMini.exe'
    assert two==b/'godot'/'NeedleMini.exe'
    assert one.read_bytes()==two.read_bytes()==b'x'
    with pytest.raises(FileExistsError):worker.prepare(tmp_path,a)
