# server.py
# Serves the app window: a small web page plus the actions in api.py. Reachable
# from this computer only, and only with the key that the app puts in the window's
# address, so other programs and websites cannot read your dictations.

import hmac
import json
import logging
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .api import ROUTES, ApiError, ControlCenterApi

logger = logging.getLogger(__name__)

WEB_DIR = Path(__file__).parent / 'web'
FILES = {
    '/': ('index.html', 'text/html; charset=utf-8'),
    '/app.css': ('app.css', 'text/css; charset=utf-8'),
    '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
    '/icon.svg': ('icon.svg', 'image/svg+xml'),
}
KEY_HEADER = 'X-Mindwire-Key'
MAX_BODY = 1_000_000


class ControlCenterServer:
    def __init__(self, api: ControlCenterApi):
        self.api = api
        self.key = secrets.token_urlsafe(32)
        self.last_request = time.monotonic()
        self._requested_page = None
        self._http = ThreadingHTTPServer(('127.0.0.1', 0), self._make_handler())
        self._http.daemon_threads = True
        self.port = self._http.server_address[1]

    def start(self):
        threading.Thread(target=self._http.serve_forever, daemon=True, name='control-center').start()

    def stop(self):
        self._http.shutdown()
        self._http.server_close()

    # The key is after the "#", a part of the address that is never sent or logged.
    def address(self, page: str = 'home') -> str:
        return f'http://127.0.0.1:{self.port}/#{self.key}/{page}'

    # Asks a window that is already open to show another page.
    def request_page(self, page: str):
        self._requested_page = page

    def _run(self, method: str, name: str, fields: dict) -> dict:
        action = ROUTES.get((method, name))
        if not action:
            raise ApiError('Unknown request.')
        result = getattr(self.api, action)(**fields)
        if name == 'status':
            result['show_page'], self._requested_page = self._requested_page, None
        return result

    def _make_handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                url = urlsplit(self.path)
                if url.path.startswith('/api/'):
                    self._answer('GET', url.path[5:], lambda: dict(parse_qsl(url.query)))
                elif url.path in FILES and self._is_local_host():
                    name, content_type = FILES[url.path]
                    self._send(200, (WEB_DIR / name).read_bytes(), content_type)
                else:
                    self._send(404, b'', 'text/plain')

            def do_POST(self):
                self._answer('POST', urlsplit(self.path).path.removeprefix('/api/'), self._read_body)

            # A website could point its own name at this computer. Its requests would
            # carry that name here, so only the real address is accepted.
            def _is_local_host(self) -> bool:
                return self.headers.get('Host') == f'127.0.0.1:{server.port}'

            def _read_body(self) -> dict:
                length = int(self.headers.get('Content-Length') or 0)
                if length > MAX_BODY:
                    raise ApiError('That is too long.')
                fields = json.loads(self.rfile.read(length) or b'{}')
                if not isinstance(fields, dict):
                    raise ApiError('Unknown request.')
                return fields

            def _answer(self, method, name, read_fields):
                key = self.headers.get(KEY_HEADER) or ''
                if not self._is_local_host() or not hmac.compare_digest(key.encode(), server.key.encode()):
                    self.close_connection = True
                    self._send_json(403, {'error': 'Open this window from the Mindwire icon.'})
                    return
                server.last_request = time.monotonic()
                try:
                    self._send_json(200, server._run(method, name, read_fields()))
                except ApiError as e:
                    self._send_json(400, {'error': str(e)})
                except (TypeError, KeyError, ValueError) as e:
                    logger.warning(f"Bad request {name}: {e}")
                    self._send_json(400, {'error': 'That request was not understood.'})
                except Exception as e:
                    logger.error(f"Request {name} failed: {e}", exc_info=True)
                    self._send_json(500, {'error': 'Something went wrong. Details are in the log file.'})

            def _send_json(self, status: int, data: dict):
                self._send(status, json.dumps(data, ensure_ascii=False).encode('utf-8'), 'application/json')

            def _send(self, status: int, body: bytes, content_type: str):
                self.send_response(status)
                self.send_header('Content-Type', content_type)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('X-Frame-Options', 'DENY')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.send_header('Content-Security-Policy',
                                 "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
                self.end_headers()
                try:
                    self.wfile.write(body)
                except ConnectionError:
                    pass

        return Handler
