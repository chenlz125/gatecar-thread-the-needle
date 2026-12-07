"""Assemble and run the optional simulator in its own writable runtime."""
from pathlib import Path
import json
import re
import shutil
import time
from urllib.request import ProxyHandler, build_opener
import subprocess
import sys

PLUGIN = Path(__file__).resolve().parent
BASE = PLUGIN.parents[1]
BASE_PYTHON = BASE / '.venv' / 'Scripts' / 'python.exe'
PYTHON = str(BASE_PYTHON) if BASE_PYTHON.is_file() else sys.executable
RUNTIME = PLUGIN / 'runtime'
OVERLAY = PLUGIN / 'overlay'
opener = build_opener(ProxyHandler({}))
BASE_FILES = (
    'start.py', 'server.py', 'simulation.py', 'course.py', 'room_course.py',
    'reference_course.py', 'native_core.py', 'user_controller.py', 'room_track.json',
    'core_bridge.c', 'requirements.txt', 'requirements-dev.txt',
)
BASE_DIRS = ('web', 'control_src', 'sdk', 'examples', 'docs')


def prepare():
    RUNTIME.mkdir(exist_ok=True)
    for name in BASE_FILES:
        shutil.copy2(BASE / name, RUNTIME / name)
    for name in BASE_DIRS:
        shutil.copytree(BASE / name, RUNTIME / name, dirs_exist_ok=True)
    for path in BASE.glob('*.html'):
        shutil.copy2(path, RUNTIME / path.name)
    shutil.copytree(OVERLAY, RUNTIME, dirs_exist_ok=True)


def base_url():
    status = BASE / 'build' / 'server_status.json'
    try:
        address = json.loads(status.read_text(encoding='utf-8'))['url']
        if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}', address):
            return None
    except (OSError, KeyError, TypeError, ValueError):
        return None
    return address if base_ready(address) else None


def base_ready(address):
    try:
        with opener.open(address + '/api/info', timeout=1) as response:
            defaults = json.load(response)['defaults']
            return defaults['course'] == 'room' and 'custom_map' not in defaults
    except (OSError, KeyError, TypeError, ValueError):
        return False


def serve(address, args):
    with subprocess.Popen([PYTHON, str(RUNTIME / 'start.py'), '--port', '8880', *args], cwd=RUNTIME) as process:
        misses = 0
        try:
            while process.poll() is None:
                misses = 0 if base_ready(address) else misses + 1
                if misses >= 3:
                    print('本体已离线，穿针引线插件已停止。', flush=True)
                    return 0
                time.sleep(1)
            return process.returncode
        finally:
            if process.poll() is None:
                if sys.platform == 'win32':
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
                else:
                    process.terminate()
                process.wait(timeout=10)


def main():
    args = sys.argv[1:]
    if args == ['--test']:
        prepare()
        return subprocess.call([PYTHON, '-m', 'unittest', 'discover', '-s', 'tests', '-v'], cwd=RUNTIME)
    address = base_url()
    if address is None:
        print('请先运行 E 盘仿真器本体的 Start.cmd，等网页启动后再打开穿针引线插件。', flush=True)
        return 1
    prepare()
    return serve(address, args)


if __name__ == '__main__':
    sys.exit(main())
