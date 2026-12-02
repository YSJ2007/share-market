"""Start or reuse the local ECG backend and Vite dev server."""

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
HTTP = build_opener(ProxyHandler({}))


def read(url):
    try:
        with HTTP.open(url, timeout=2) as response:
            return response.read().decode("utf-8")
    except (URLError, OSError, UnicodeError):
        return ""


def healthy(url):
    try:
        response = json.loads(read(url + "/api/v1/health"))
        return response.get("status") == "ok"
    except (ValueError, AttributeError):
        return False


def ecg_backend(url):
    try:
        spec = json.loads(read(url + "/openapi.json"))
        return spec["info"]["title"] == "ECG 市场行情" and healthy(url)
    except (ValueError, KeyError, TypeError):
        return False


def ecg_frontend(url):
    home = read(url + "/")
    return "<title>ECG · 股票行情</title>" in home and "/@vite/client" in home


def listening(port):
    try:
        with socket.create_connection((HOST, port), timeout=0.3):
            return True
    except OSError:
        return False


def port_number(raw):
    port = int(raw)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("端口必须在 1 到 65535 之间")
    return port


def start(label, port, check, command, cwd, children, env=None):
    url = f"http://{HOST}:{port}"
    if listening(port):
        if check(url):
            print(f"复用 {label}  {url}", flush=True)
            return
        raise RuntimeError(f"{label}端口 {port} 已被其他服务占用。")

    process = subprocess.Popen(command, cwd=cwd, env=env)
    children.append(process)
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{label}启动失败，请查看上方日志（退出码 {process.returncode}）。")
        if listening(port) and check(url):
            print(f"{label}已就绪  {url}", flush=True)
            return
        time.sleep(0.25)
    raise RuntimeError(f"{label}在 25 秒内未就绪，请查看上方日志。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-port", type=port_number, default=8000)
    parser.add_argument("--frontend-port", type=port_number, default=5173)
    args = parser.parse_args()
    front = ROOT / "frontend"
    vite = front / "node_modules" / "vite" / "bin" / "vite.js"
    node = shutil.which("node")
    children = []

    try:
        if args.backend_port == args.frontend_port:
            raise RuntimeError("前端和后端需要使用不同端口。")
        if not listening(args.frontend_port) and (not node or not vite.is_file()):
            raise RuntimeError("找不到 Node.js 或 Vite。请按 README 安装前端依赖。")
        start(
            "后端", args.backend_port, ecg_backend,
            [sys.executable, "-m", "uvicorn", "backend.app.main:app",
             "--host", HOST, "--port", str(args.backend_port)],
            ROOT, children,
        )
        start(
            "前端", args.frontend_port, ecg_frontend,
            [node or "node", str(vite), "--port", str(args.frontend_port)],
            front, children, {**os.environ, "ECG_BACKEND_PORT": str(args.backend_port)},
        )
        url = f"http://{HOST}:{args.frontend_port}"
        if not healthy(url):
            raise RuntimeError(f"前端代理无法连接后端。请检查前后端端口是否对应。")
        entry = read(url + "/src/main.tsx")
        if not entry or entry.lstrip().startswith("<!doctype"):
            raise RuntimeError("Vite 无法加载前端入口，请查看前端日志。")
        print(f"ECG 可访问  {url}/", flush=True)
        if children:
            print("保持此终端打开，按 Ctrl+C 停止本次启动的服务。", flush=True)
            while all(p.poll() is None for p in children):
                time.sleep(0.5)
            raise RuntimeError("有服务已退出，请查看上方日志。")
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError) as exc:
        print(exc, file=sys.stderr, flush=True)
        return 1
    finally:
        for process in reversed(children):
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
