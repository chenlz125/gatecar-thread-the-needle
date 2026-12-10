"""Scene editing companion using the host's V1 panel and command contracts."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import json
from pathlib import Path
import socket
import threading
from urllib.parse import urlsplit
import webbrowser


def local_origin(value):
    if not isinstance(value, str):
        raise ValueError("请从插件面板打开编辑器")
    target = urlsplit(value)
    if (target.scheme != "http" or target.hostname not in ("127.0.0.1", "localhost")
            or target.port is None or target.username or target.password
            or target.path not in ("", "/") or target.query or target.fragment):
        raise ValueError("编辑器只能连接本机GateCar")
    return value.rstrip("/")


def setup(host):
    from gatecar_plugins.scenario_plugins import manifest

    current = manifest(json.loads((Path(host.root) / "scene.json").read_text(encoding="utf-8")))
    page = (Path(host.root) / "map-editor.html").read_bytes()
    bridge_id = host.id + "/bridge"
    origin = None
    server = None
    thread = None
    closed = False
    connections = set()
    resource_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)
            with resource_lock:
                connections.add(self.connection)
                if closed:
                    try:
                        self.connection.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

        def finish(self):
            try:
                super().finish()
            finally:
                with resource_lock:
                    connections.discard(self.connection)

        def handle(self):
            try:
                super().handle()
            except (OSError, http.client.HTTPException):
                pass

        def log_message(self, *args):
            pass

        def allowed(self):
            expected = "http://127.0.0.1:" + str(self.server.server_port)
            return (not closed and self.client_address[0] == "127.0.0.1"
                    and self.headers.get("Host") == urlsplit(expected).netloc
                    and self.headers.get("Origin", expected) == expected
                    and self.headers.get("Sec-Fetch-Site") != "cross-site")

        def send(self, status, value, mime="application/json; charset=utf-8"):
            body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.allowed():
                return self.send(403, {"error": "仅允许本机同源访问"})
            if self.path == "/":
                return self.send(200, page, "text/html; charset=utf-8")
            if self.path == "/api/scene":
                return self.send(200, deepcopy(current))
            return self.send(404, {"error": "页面不存在"})

        def do_POST(self):
            if not self.allowed():
                return self.send(403, {"error": "仅允许本机同源访问"})
            if self.path != "/api/apply":
                return self.send(404, {"error": "接口不存在"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 65536 or self.headers.get_content_type() != "application/json":
                    raise ValueError("请发送不超过64 KiB的场地JSON")
                candidate = manifest(json.loads(self.rfile.read(size)))
                target = origin
                status, catalog = self.forward(target, "GET", "/api/catalog")
                workbench = catalog.get("workbench") if isinstance(catalog, dict) else None
                if status == 200 and isinstance(workbench, dict) and workbench.get("endpoint"):
                    target = local_origin(workbench["endpoint"])
                status, result = self.forward(target, "POST", "/api/plugin-command",
                    {"id": bridge_id, "args": {"action": "apply", "scene": candidate}})
                return self.send(status, result)
            except (ValueError, OSError, http.client.HTTPException) as error:
                return self.send(400, {"error": str(error)})

        def forward(self, endpoint, method, path, payload=None):
            target = urlsplit(endpoint)
            connection = http.client.HTTPConnection(target.hostname, target.port, timeout=5)
            gateway_socket = None
            try:
                connection.connect()
                gateway_socket = connection.sock
                with resource_lock:
                    if closed:
                        raise ValueError("编辑器已停用")
                    connections.add(gateway_socket)
                connection.request(method, path,
                    body=None if payload is None else json.dumps(payload),
                    headers={"Content-Type": "application/json"})
                response = connection.getresponse()
                raw = response.read(1024 * 1024)
                return response.status, None if method == "GET" and response.status != 200 else json.loads(raw)
            finally:
                with resource_lock:
                    connections.discard(gateway_socket)
                connection.close()

    def command(sim, args):
        nonlocal current, origin, server, thread
        action = args.get("action") if isinstance(args, dict) else "read"
        if action == "read":
            return deepcopy(current)
        if action == "open":
            origin = local_origin(args.get("origin"))
            if server is None:
                server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
                server.daemon_threads = False
                thread = threading.Thread(target=server.serve_forever, name="thread-the-needle-editor", daemon=True)
                try:
                    thread.start()
                except BaseException:
                    server.server_close()
                    server = thread = None
                    raise
            endpoint = "http://127.0.0.1:" + str(server.server_port) + "/"
            try:
                opened = webbrowser.open(endpoint)
            except (webbrowser.Error, OSError):
                opened = False
            return {"url": endpoint, "opened": bool(opened)}
        if action == "apply":
            candidate = manifest(args.get("scene"))
            if candidate["kind"] != "map":
                raise ValueError("请选择地图场景清单")
            vehicle = getattr(sim, "vehicle", None)
            if vehicle is None:
                vehicle = sim
            state = vehicle.load_plugin(candidate)
            current = candidate
            return {"scene": deepcopy(current), "route_length_m": state.get("route_length_m"),
                    "drive_model": state.get("drive_model")}
        raise ValueError("未知编辑器操作")

    def close():
        nonlocal closed
        with resource_lock:
            closed = True
        if server is not None:
            server.shutdown()
            thread.join()
            with resource_lock:
                pending = list(connections)
            for connection in pending:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            server.server_close()

    host.cleanup(close)
    host.panel("editor", "穿针引线场地编辑器", "launcher.html")
    host.command("bridge", "读取当前编辑场地", command)
