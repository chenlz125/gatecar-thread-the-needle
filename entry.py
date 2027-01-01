"""One package: bundled training scene and an APP-embedded V2 editor."""
import hashlib
import importlib.util
import json
from pathlib import Path
from threading import Event, RLock
from gatecar_plugins.scenario_plugins import manifest
from integrations.plugin_courses import scene_data

ROOT = Path(__file__).resolve().parent

def transfer_status():
    """Read only the header and length of GateCar's in-flight Needle archive."""
    import os, tempfile, time
    now=time.time()
    for folder in Path(tempfile.gettempdir()).glob('gatecar-download-????????'):
        try:
            if folder.is_symlink() or getattr(folder,'is_junction',lambda:False)():
                continue
            path=folder/'plugin.zip'
            if path.is_symlink() or not path.is_file():
                continue
            with path.open('rb',buffering=0) as stream:
                info=os.fstat(stream.fileno())
                header=stream.read(64)
            if not header.startswith(b'PK\x03\x04') or not header[30:].startswith(b'gatecar-thread-the-needle-'):
                continue
            age=now-getattr(info,'st_birthtime',info.st_ctime)
            if 0<=age<7200:
                return dict(active=True,bytes=info.st_size,seconds=int(age))
        except OSError:
            continue
    return dict(active=False)

def setup(ctx):
    http = ctx.require('transport.http')
    session = ctx.require('simulation.session')
    workbench = ctx.require('application.workbench')
    store = ctx.require('storage.documents')
    spec=importlib.util.spec_from_file_location("needle_runtime",ROOT/"bridge.py")
    bridge=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    studio=bridge.Studio(ROOT,session,workbench)
    ctx.cleanup(studio.dispose)
    wire_spec=importlib.util.spec_from_file_location('needle_instruments',ROOT/'runtime'/'keil'/'instruments.py')
    wire=importlib.util.module_from_spec(wire_spec)
    wire_spec.loader.exec_module(wire)
    link=wire.Link()
    ctx.cleanup(link.stop)
    def instruments(data):
        studio._verify(data)
        return link.request(data)
    ctx.cleanup(http.routes.register('POST','/api/needle/instruments',instruments))
    ctx.cleanup(http.routes.register('POST','/api/needle/reinject',studio.reinject))
    key = ctx.id+'-applied-scene'
    lock = RLock()
    closed = Event()
    default = json.loads((ROOT/'scene.json').read_text(encoding='utf-8'))
    scene = store.get(key) or default
    legacy_hash = hashlib.sha256(json.dumps(scene['map'],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    if scene.get('id')=='thread-the-needle-map' and scene.get('name')=='穿针引线仿真插件' and legacy_hash == '4cbb0a29177d968a57614c83ddc2dfdeefbe981e26da5a9ef05147572d7b7027': scene = default
    scene = {**scene,'map':{**scene['map'],'environment':'open_field'}}
    manifest(scene)

    def current(_):
        with lock:
            if closed.is_set(): raise RuntimeError('场地工作室已停用')
            return scene

    def apply(data):
        nonlocal scene
        with lock:
            if closed.is_set(): raise RuntimeError('场地工作室已停用')
            data = {**data,'map':{**data['map'],'environment':'open_field'}}
            validated = manifest(data)
            canonical = scene_data(validated)
            studio.stop_for_map()
            workbench.pause()
            if session.state != 'paused': raise RuntimeError('请先暂停仿真')
            selection = {k:v for k,v in session.selection.items() if k != 'scene'}
            previous = store.get(key)
            store.put(key,data)
            try:
                session.reconfigure(scene={'id':validated['id'],'data':canonical}, selection=selection, config={'mode':'demo'})
            except BaseException:
                if previous is None: store.delete(key)
                else: store.put(key,previous)
                raise
            scene = data
            return {'applied':True}

    # Kernel disposal holds its lifecycle lock. Never wait here for a route
    # that may be resolving session services through the same kernel lock.
    # Revoked routes reject new calls; already accepted calls may finish.
    ctx.cleanup(closed.set)
    for method, path, callback in [('GET','/api/needle/scene',current),('POST','/api/needle/apply',apply)]:
        ctx.cleanup(http.routes.register(method,path,callback))
    def transfer(data):
        studio._verify(data)
        return transfer_status()
    ctx.cleanup(http.routes.register('POST','/api/needle/transfer',transfer))
    def preferences(data):
        studio._verify(data)
        name=ctx.id+('-debug-settings-v1' if data.get('section')=='workspace' else '-vehicle-settings-v3')
        if 'value' in data:
            value=data['value']
            if not isinstance(value,dict) or len(json.dumps(value,allow_nan=False))>180000:raise ValueError('参数包过大')
            store.put(name,value)
        return {'value':store.get(name),'canRun':studio.player_available()}
    for suffix,fn in [('player',studio.command),('files',studio.files_api),('choose',studio.converter),('preferences',preferences)]:
        ctx.cleanup(http.routes.register('POST','/api/needle/'+suffix,fn))
    mime={'.js':'text/javascript; charset=utf-8','.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8',
          '.json':'application/json; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.glb':'model/gltf-binary','.woff2':'font/woff2','.wasm':'application/wasm'}
    files=[ROOT/'editor.js',ROOT/'map-editor.html']
    for folder in [ROOT/'studio',ROOT/'models'/'NeedleMini']:
        files.extend(p for p in folder.rglob('*') if p.is_file() and p.suffix in mime)
    assets={}
    for path in files:
        body=path.read_bytes()
        if path.suffix in ('.js','.html','.css','.json','.svg'):
            body=body.decode('utf-8-sig')
        if path.name=='editor.js':
            body=body.replace('__NEEDLE_TOKEN__',studio.cap)
            if not studio.player_available():body=body.replace('__NEEDLE_VIEW__','车模与回放')
            else:body=body.replace('__NEEDLE_VIEW__','物理试跑')
        assets[path.relative_to(ROOT).as_posix()]={'body':body,'mime':mime[path.suffix]}
    ctx.provide('ui.editor.needle', {
        'schema':'gatecar.ui.v1','kind':'editor','title':'穿针引线场地工作室',
        'slot':'panels','entry':'editor.js','order':20,
        'assets':assets
    })
