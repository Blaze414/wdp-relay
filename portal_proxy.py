#!/usr/bin/env python3
"""Reach the phone's Device Portal from a modern browser.

Windows 10 Mobile's Device Portal only speaks TLS versions that current browsers refuse outright,
with no way past the warning. This relay listens on http://127.0.0.1:8097 (this Mac only) and talks
old TLS to the phone. You open the relay in your browser and pair and install there as usual.

    python3 portal_proxy.py 192.168.86.97

Nothing is logged except the method, path and status, plus the size and SHA-256 of any app
package you upload, to compare with the checksum of the file you built. Query strings (the pairing PIN
travels in one) are never printed.

/ serves the Apps manager page in portal/index.html, which drives the phone's REST
API through the relay. Every other path, including the phone's own pages at /default.htm, is relayed.
"""
import gzip
import hashlib
import os
import http.client
import http.server
import re
import select
import socket
import socketserver
import ssl
import sys
import warnings

LISTEN = ('127.0.0.1', 8097)
PORTAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'portal')
PAGE = os.path.join(PORTAL, 'index.html')
# Files under /__relay/ come from portal/; theme.css and theme.js restyle the phone's own pages.
ASSETS = {'/__relay/theme.css': ('theme.css', 'text/css; charset=utf-8'),
          '/__relay/theme.js': ('theme.js', 'text/javascript; charset=utf-8')}
INJECT = b'<link rel="stylesheet" href="/__relay/theme.css"><script src="/__relay/theme.js"></script>'


def restyle(data, headers):
    """Add the relay's theme to an HTML page from the phone. Returns the new body."""
    if headers.get('content-encoding', '').lower() == 'gzip':
        data = gzip.decompress(data)
    i = data.lower().find(b'</head>')
    # Only the main page (it has the header); tool pages are fragments loaded into it.
    return data[:i] + INJECT + data[i:] if i >= 0 and b'wdp-header' in data else data
HOP = {'connection', 'keep-alive', 'proxy-connection', 'proxy-authenticate', 'proxy-authorization',
       'te', 'trailer', 'transfer-encoding', 'upgrade'}


def legacy_context():
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # the phone's certificate is self-signed
    try:
        ctx.set_ciphers('DEFAULT:@SECLEVEL=0')  # OpenSSL: allow the phone's old ciphers
    except ssl.SSLError:
        ctx.set_ciphers('ALL')  # LibreSSL (macOS /usr/bin/python3) has no security levels
    ctx.options |= getattr(ssl, 'OP_LEGACY_SERVER_CONNECT', 0x4)
    return ctx


def package_digest(body):
    """Size and SHA-256 of the zip (.appx) inside an upload body, or None if there is none."""
    start, end = body.find(b'PK\x03\x04'), body.rfind(b'PK\x05\x06')
    if start < 0 or end < start or end + 22 > len(body):
        return None
    pkg = body[start:end + 22 + int.from_bytes(body[end + 20:end + 22], 'little')]  # + zip comment
    return len(pkg), hashlib.sha256(pkg).hexdigest()


def make_handler(upstream, ctx):
    local = 'http://%s:%d' % LISTEN
    origin = 'https://' + upstream

    class Relay(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, fmt, *args):
            pass

        def handle(self):
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                pass  # the browser closed the connection first, e.g. by leaving the page

        def page(self, path=PAGE, ctype='text/html; charset=utf-8'):
            with open(path, 'rb') as f:
                data = f.read()
            self.send_response(200)
            self.send_header('Content-Type', ctype)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)

        def tunnel(self):
            """Pass a WebSocket through: send the upgrade request to the phone, then copy bytes both ways."""
            try:
                raw = socket.create_connection((upstream, 443), timeout=10)
                phone = ctx.wrap_socket(raw, server_hostname=upstream)
            except OSError:
                self.send_error(502, 'Cannot reach the phone')
                return
            lines = ['%s %s HTTP/1.1' % (self.command, self.path), 'Host: ' + upstream]
            for k, v in self.headers.items():
                lk = k.lower()
                if lk == 'host':
                    continue
                if lk in ('origin', 'referer'):
                    v = v.replace(local, origin)
                lines.append('%s: %s' % (k, v))
            phone.sendall(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1'))
            print('%s %s -> websocket' % (self.command, self.path.split('?')[0]), flush=True)
            browser = self.connection
            phone.settimeout(None)
            browser.settimeout(None)
            try:
                while True:
                    # TLS may hold decrypted bytes that select() can't see.
                    ready = [phone] if phone.pending() else select.select([browser, phone], [], [], 300)[0]
                    if not ready:
                        break
                    for src in ready:
                        data = src.recv(65536)
                        if not data:
                            return
                        (phone if src is browser else browser).sendall(data)
            except OSError:
                pass
            finally:
                self.close_connection = True
                phone.close()

        def relay(self):
            if self.headers.get('Upgrade', '').lower() == 'websocket':
                self.tunnel()
                return
            if self.command in ('GET', 'HEAD') and self.path.split('?')[0] in ('/', '/index.html'):
                self.page()
                return
            asset = ASSETS.get(self.path.split('?')[0])
            if asset and self.command in ('GET', 'HEAD'):
                self.page(os.path.join(PORTAL, asset[0]), asset[1])
                return
            length = int(self.headers.get('Content-Length') or 0)
            body = self.rfile.read(length) if length else None
            digest = package_digest(body) if body else None
            if digest:
                print('upload: package %d bytes, sha256 %s' % digest, flush=True)
            headers = {}
            for k, v in self.headers.items():
                lk = k.lower()
                if lk in HOP or lk == 'host':
                    continue
                if lk in ('origin', 'referer'):
                    v = v.replace(local, origin)
                headers[k] = v
            headers['Host'] = upstream
            try:
                # A sleeping phone fails fast; an app upload and install may take minutes.
                conn = http.client.HTTPSConnection(upstream, context=ctx, timeout=10)
                conn.connect()
                conn.sock.settimeout(300)
                conn.request(self.command, self.path, body=body, headers=headers)
                resp = conn.getresponse()
                data = resp.read()
            except (OSError, http.client.HTTPException) as e:
                msg = ('Cannot reach the phone at %s (%s). Wake the phone, keep the screen on, and check '
                       'Device Portal is on in Settings > Update & security > For developers.\n' % (upstream, e)).encode()
                self.send_response(502)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Content-Length', str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)
                print('%s %s -> unreachable' % (self.command, self.path.split('?')[0]), flush=True)
                return
            rh = {k.lower(): v for k, v in resp.getheaders()}
            # The phone often sends no Content-Type, so .htm pages count as HTML too.
            html = resp.status == 200 and ('text/html' in rh.get('content-type', '') or
                                           self.path.split('?')[0].lower().endswith(('.htm', '.html')))
            if html:
                data = restyle(data, rh)
            self.send_response(resp.status, resp.reason)
            for k, v in resp.getheaders():
                lk = k.lower()
                if lk in HOP or lk in ('content-length', 'server', 'date'):  # send_response adds its own
                    continue
                if html and lk in ('content-encoding', 'etag', 'last-modified'):
                    continue  # the body was changed
                if lk == 'location':
                    v = v.replace(origin, local)
                if lk == 'set-cookie':
                    # Browsers drop Secure cookies on plain http (Safari even on 127.0.0.1).
                    v = re.sub(r';\s*(Secure|Domain=[^;]*|SameSite=None)(?=;|$)', '', v, flags=re.I)
                self.send_header(k, v)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)
            print('%s %s -> %d' % (self.command, self.path.split('?')[0], resp.status), flush=True)

        do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_OPTIONS = relay

    return Relay


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    upstream = sys.argv[1] if len(sys.argv) > 1 else '192.168.86.97'
    server = Server(LISTEN, make_handler(upstream, legacy_context()))
    print('Device Portal relay: open http://%s:%d in your browser (phone: %s)' % (LISTEN + (upstream,)), flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
