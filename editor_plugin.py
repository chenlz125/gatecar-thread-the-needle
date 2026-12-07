from pathlib import Path


def setup(host):
    page = (Path(host.root) / 'map-editor.html').read_bytes()
    host.provide('map.tool:编辑场地', lambda: page)
