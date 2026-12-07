"""CamGrid • public U.S. traffic cameras. Run this file, then open the local address."""
import argparse
import base64
import gzip
import hashlib
import hmac
import http.server
import json
import re
import secrets
import threading
import webbrowser
from collections import OrderedDict
from time import monotonic
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from catalog import REGIONS, ROOT, UA, read_catalog, update_catalog
from providers import clean_url

PORT = 8777
ASSETS = {
    '/': ('web/index.html', 'text/html; charset=utf-8'),
    '/index.html': ('web/index.html', 'text/html; charset=utf-8'),
    '/app.js': ('web/app.js', 'text/javascript'),
    '/style.css': ('web/style.css', 'text/css'),
    '/vendor/leaflet.js': ('web/vendor/leaflet.js','text/javascript'),
    '/vendor/leaflet.css': ('web/vendor/leaflet.css','text/css'),
    '/vendor/hls.light.min.js': ('web/vendor/hls.light.min.js','text/javascript'),
    '/states.json': ('data/states.json', 'application/json'),
}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' blob: data: https://server.arcgisonline.com https://tile.openstreetmap.org; "
       "connect-src 'self'; media-src 'self' blob:; worker-src 'self' blob:; "
       "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
URI = re.compile(r'(?<=URI=")[^"]+(?=")')
SECRET = secrets.token_bytes(32)

def hosts_for(cam):
    hosts = {urlsplit(cam['url']).hostname, urlsplit(cam.get('still','')).hostname}
    if hosts.intersection({'nyctmc.org','webcams.nyctmc.org'}):
        hosts.update(('nyctmc.org','webcams.nyctmc.org'))
    if 'drivenc.gov' in hosts:
        hosts.add('www.drivenc.gov')
    return hosts

class MediaRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not clean_url(newurl) or urlsplit(newurl).hostname not in self.hosts:
            raise ValueError('unsupported publisher redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def media_fetch(url, cam, range_header=None):
    hosts = hosts_for(cam)
    if not clean_url(url) or urlsplit(url).hostname not in hosts:
        raise ValueError('unsupported media origin')
    headers = {'User-Agent': UA}
    if range_header and re.fullmatch(r'bytes=\d+-\d*', range_header):
        headers['Range'] = range_header
    with build_opener(MediaRedirect(hosts)).open(Request(url,headers=headers),timeout=9) as r:
        body = r.read(12_000_001)
        if not body or len(body) > 12_000_000:
            raise ValueError('invalid media size')
        return body, r.geturl(), r.status, r.headers.get('Content-Range')

def sign(cid, value):
    return hmac.new(SECRET, (cid+'/'+value).encode(), hashlib.sha256).hexdigest()[:32]

def local_uri(cid, base, ref, hosts):
    url = urljoin(base, ref)
    if not clean_url(url) or urlsplit(url).hostname not in hosts:
        raise ValueError('unsupported playlist origin')
    value = base64.urlsafe_b64encode(url.encode()).decode().rstrip('=')
    return '/part/'+cid+'/'+sign(cid,value)+'/'+value

def playlist(body, base, cam):
    if len(body)>1_000_000 or not body.startswith(b'#EXTM3U'):
        raise ValueError('invalid playlist')
    lines = []
    for line in body.decode('utf-8-sig').splitlines():
        line = line.strip()
        def rewrite(ref):
            return local_uri(cam['id'], base, ref, hosts_for(cam))
        if line.startswith('#'):
            line = URI.sub(lambda m: rewrite(m[0]), line)
        elif line:
            line = rewrite(line)
        lines.append(line)
    return ('\n'.join(lines)+'\n').encode()

def image_type(body):
    if body.startswith(b'\xff\xd8\xff'): return 'image/jpeg'
    if body.startswith(b'\x89PNG\r\n\x1a\n'): return 'image/png'
    if body.startswith((b'GIF87a',b'GIF89a')): return 'image/gif'
    if body.startswith(b'RIFF') and body[8:12]==b'WEBP': return 'image/webp'
    raise ValueError('publisher did not return an image')

class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address):
        super().__init__(address, Handler)
        self.cameras = read_catalog()
        public = []
        for c in self.cameras.values():
            row = {k:v for k,v in c.items() if k not in ('url','still')}
            row['hasStill'] = bool(c.get('still'))
            row['publisher'] = REGIONS[c['agency']][1]
            if c['kind']=='link': row['publisher'] = c['url']
            public.append(row)
        self.directory = json.dumps(public,ensure_ascii=False,separators=(',',':')).encode()
        self.compressed = gzip.compress(self.directory, compresslevel=4, mtime=0)
        self.slots = threading.BoundedSemaphore(24)
        self.tile_slots = threading.BoundedSemaphore(8)
        self.frames = OrderedDict()
        self.frame_lock = threading.Lock()

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, mime, headers=None, cache='no-store'):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control',cache)
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',CSP)
        self.send_header('Referrer-Policy','no-referrer')
        for k,v in (headers or {}).items():
            if v: self.send_header(k,v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            return self.route()
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception:
            try: self.send(502,b'Publisher feed unavailable','text/plain')
            except (BrokenPipeError,ConnectionResetError): pass

    def route(self):
        port = self.server.server_port
        if self.headers.get('Host') not in (f'127.0.0.1:{port}',f'localhost:{port}'):
            return self.send(403,b'Local access only','text/plain')
        path = urlsplit(self.path).path
        tile = re.fullmatch(r'/tiles/(base|labels)/([0-9]{1,2})/([0-9]{1,5})/([0-9]{1,5})', path)
        if tile:
            theme, z, x, y = tile.groups()
            if int(z)>16 or max(int(x),int(y)) >= 2**int(z):
                return self.send(404,b'Invalid map tile','text/plain')
            layer = 'Base' if theme=='base' else 'Reference'
            origin = 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas'
            url = f'{origin}/World_Dark_Gray_{layer}/MapServer/tile/{z}/{y}/{x}'
            with self.server.tile_slots:
                body, _, _, _ = media_fetch(url, {'url':url})
            return self.send(200, body, image_type(body), cache='public, max-age=86400')
        if path in ASSETS:
            file,mime = ASSETS[path]
            return self.send(200,(ROOT/file).read_bytes(),mime)
        if path == '/regions':
            return self.send(200,json.dumps(REGIONS).encode(),'application/json')
        if path == '/cams':
            if 'gzip' in self.headers.get('Accept-Encoding',''):
                return self.send(200,self.server.compressed,'application/json',{'Content-Encoding':'gzip'})
            return self.send(200,self.server.directory,'application/json')
        parts = path.strip('/').split('/')
        if len(parts) not in (2,4) or parts[0] not in ('img','stream','part'):
            return self.send(404,b'Not found','text/plain')
        action,cid = parts[:2]
        cam = self.server.cameras.get(cid)
        if not cam or (action=='part')!=(len(parts)==4):
            return self.send(404,b'Unknown feed','text/plain')
        if action == 'img':
            target = cam['url'] if cam['kind']=='image' else cam.get('still')
        elif cam['kind']=='hls':
            target = cam['url']
        else:
            target = None
        if not target:
            return self.send(404,b'Format unavailable','text/plain')
        if action=='part':
            signature,value = parts[2:]
            if len(value)>5500 or not hmac.compare_digest(sign(cid,value), signature):
                return self.send(403,b'Invalid media reference','text/plain')
            target = base64.urlsafe_b64decode(value + '='*(-len(value)%4)).decode()
        if action=='img':
            with self.server.frame_lock:
                hit = self.server.frames.get(cid)
            if hit and monotonic()-hit[0]<4:
                return self.send(200,hit[1],hit[2])
        if not self.server.slots.acquire(timeout=2):
            return self.send(503,b'Viewer busy','text/plain')
        try:
            body,base,status,crange = media_fetch(target,cam,self.headers.get('Range') if action=='part' else None)
            if action=='img':
                mime = image_type(body)
                if len(body)<1_000_000:
                    with self.server.frame_lock:
                        self.server.frames[cid]=(monotonic(),body,mime)
                        self.server.frames.move_to_end(cid)
                        if len(self.server.frames)>32: self.server.frames.popitem(last=False)
            elif body.startswith(b'#EXTM3U') or action=='stream':
                body = playlist(body,base,cam)
                mime = 'application/vnd.apple.mpegurl'
            else:
                if body.lstrip().startswith(b'<'):
                    raise ValueError('publisher returned markup')
                mime = 'application/octet-stream'
            return self.send(status,body,mime,{'Content-Range':crange})
        finally:
            self.server.slots.release()

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--no-browser', action='store_true')
    cli.add_argument('--port', type=int, default=PORT)
    cli.add_argument('--update',action='store_true',help='refresh supported camera directories and exit')
    args = cli.parse_args()
    if args.update: return update_catalog()
    with Server(('127.0.0.1',args.port)) as srv:
        url=f'http://127.0.0.1:{srv.server_port}'
        print(f'CamGrid US | {len(srv.cameras):,} listed views | {url}',flush=True)
        if not args.no_browser: threading.Timer(0.3,lambda:webbrowser.open(url)).start()
        try: srv.serve_forever()
        except KeyboardInterrupt: pass
    return 0

if __name__=='__main__':
    raise SystemExit(main())
