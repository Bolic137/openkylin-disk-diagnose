#!/usr/bin/env python3
"""Loopback-only web UI for the disk diagnosis scanner."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading
import webbrowser

from disk_diagnose import DiagnosisError, scan

PAGE = Path(__file__).resolve().parents[1] / 'web/index.html'


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=8765):
        super().__init__(('127.0.0.1', port), Handler)
        self.token = secrets.token_urlsafe(32)
        self.scan_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Avoid logging user paths.

    def respond(self, status, body, content_type='application/json; charset=utf-8'):
        data = body.encode('utf-8') if isinstance(body, str) else json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def valid_host(self):
        return self.headers.get('Host') in ('127.0.0.1:{}'.format(self.server.server_port), 'localhost:{}'.format(self.server.server_port))

    def do_GET(self):
        if not self.valid_host():
            self.respond(403, {'error': {'message': '请通过本机地址打开'}})
            return
        if self.path != '/':
            self.respond(404, {'error': {'message': '页面不存在'}})
            return
        suggested = Path.home() / 'Downloads'
        if not suggested.is_dir():
            suggested = Path.home()
        # JSON escapes keep the inserted data outside HTML/script syntax.
        config = json.dumps({'token': self.server.token, 'suggested_path': str(suggested)}, ensure_ascii=True).replace('<', '\\u003c')
        self.respond(200, PAGE.read_text(encoding='utf-8').replace('__APP_CONFIG__', config), 'text/html; charset=utf-8')

    def do_POST(self):
        origin = self.headers.get('Origin')
        valid_origin = origin is None or origin in ('http://127.0.0.1:{}'.format(self.server.server_port), 'http://localhost:{}'.format(self.server.server_port))
        if not self.valid_host() or not valid_origin or self.headers.get('X-Scan-Token') != self.server.token:
            self.respond(403, {'error': {'message': '请求校验失败，请刷新本地页面'}})
            return
        if self.path != '/api/scan':
            self.respond(404, {'error': {'message': '接口不存在'}})
            return
        if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
            self.respond(415, {'error': {'message': '需要JSON请求'}})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 16384:
                raise ValueError('请求大小超出限制')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('参数需要为JSON对象')
            if set(data) - {'path', 'top_n', 'min_size', 'metric', 'timeout'}:
                raise ValueError('存在未知参数')
        except (ValueError, UnicodeError) as exc:
            self.respond(400, {'error': {'message': str(exc)}})
            return
        if not self.server.scan_lock.acquire(blocking=False):
            self.respond(409, {'error': {'message': '已有扫描正在进行，请稍后重试'}})
            return
        try:
            report = scan(data.get('path', ''), top_n=data.get('top_n', 10),
                          min_size=data.get('min_size', 0), metric=data.get('metric', 'auto'),
                          timeout=data.get('timeout', 30))
            self.respond(200, report)
        except DiagnosisError as exc:
            self.respond(400, {'status': 'error', 'error': {'code': exc.code, 'message': str(exc)}})
        except Exception:
            self.respond(500, {'error': {'message': '扫描服务遇到异常，请查看目录权限后重试'}})
        finally:
            self.server.scan_lock.release()


def main():
    parser = argparse.ArgumentParser(description='启动本地磁盘诊断界面')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    try:
        server = LocalServer(args.port)
    except (OSError, OverflowError) as exc:
        parser.exit(1, '无法启动本地服务：{}。可用 --port 8766 更换端口。\n'.format(exc))
    url = 'http://127.0.0.1:{}/'.format(server.server_port)
    print('界面地址 {}\n按 Ctrl+C 退出。'.format(url), flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
