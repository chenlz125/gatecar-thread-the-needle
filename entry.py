"""One package: bundled training scene and an APP-embedded V2 editor."""
import hashlib
import json
from pathlib import Path
from threading import Event, RLock
from gatecar_plugins.scenario_plugins import manifest
from integrations.plugin_courses import scene_data

ROOT = Path(__file__).resolve().parent

def setup(ctx):
    http = ctx.require('transport.http')
    session = ctx.require('simulation.session')
    workbench = ctx.require('application.workbench')
    store = ctx.require('storage.documents')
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
    ctx.provide('ui.editor.needle', {
        'schema':'gatecar.ui.v1','kind':'editor','title':'穿针引线场地工作室',
        'slot':'panels','entry':'editor.js','order':20,
        'assets':{name:{'body':(ROOT/name).read_text(encoding='utf-8'),'mime':mime}
                  for name,mime in [('editor.js','text/javascript; charset=utf-8'),('map-editor.html','text/html; charset=utf-8')]}
    })
