"""CamGrid • public U.S. traffic cameras. Run this file, then open the local address."""
import argparse
import base64
import gzip
import hashlib
import hmac
import http.server
import json
import os
import re
import secrets
import sqlite3
import threading
import webbrowser
from contextlib import closing
from collections import OrderedDict
from time import monotonic, time
from pathlib import Path
from routes import RoutePlanner, InputError, PointIndex, AddressUnavailable, road_leg
import conditions
import mobility
import public_cctv
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from catalog import REGIONS, ROOT, UA, read_catalog, update_catalog
from providers import clean_url, camera_facing

PORT = 8777
ASSETS = {
    '/vendor/protomaps-leaflet.js': ('web/vendor/protomaps-leaflet.js','text/javascript'),
    '/basemap.js': ('web/basemap.js','text/javascript'),
    '/': ('web/index.html', 'text/html; charset=utf-8'),
    '/index.html': ('web/index.html', 'text/html; charset=utf-8'),
    '/trip-progress.js': ('web/trip-progress.js', 'text/javascript'),
    '/workspace.js': ('web/workspace.js','text/javascript'),
    '/layers.js': ('web/layers.js', 'text/javascript'),
    '/flock-regions.json': ('data/flock-regions.json', 'application/json'),
    '/us-nodes.geojson': ('web/us-nodes.geojson', 'application/geo+json'),
    '/camera-symbols.js': ('web/camera-symbols.js','text/javascript'),
    '/camera-path.js': ('web/camera-path.js', 'text/javascript'),
    '/app.js': ('web/app.js', 'text/javascript'),
    '/style.css': ('web/style.css', 'text/css'),
    '/vendor/leaflet.js': ('web/vendor/leaflet.js','text/javascript'),
    '/vendor/leaflet.css': ('web/vendor/leaflet.css','text/css'),
    '/vendor/hls.light.min.js': ('web/vendor/hls.light.min.js','text/javascript'),
    '/states.json': ('data/states.json', 'application/json'),
}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' blob: data:; "
       "connect-src 'self'; media-src 'self' blob:; worker-src 'self' blob:; "
       "frame-src https://www.youtube-nocookie.com https://fl511.com/Map/EmbeddedMap; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
URI = re.compile(r'(?<=URI=")[^"]+(?=")')
SECRET = secrets.token_bytes(32)

def hosts_for(cam):
    hosts = {urlsplit(cam['url']).netloc, urlsplit(cam.get('still','')).netloc}
    if hosts.intersection({'nyctmc.org','webcams.nyctmc.org'}):
        hosts.update(('nyctmc.org','webcams.nyctmc.org'))
    if 'nvroads.com' in hosts:
        hosts.add('www.nvroads.com')
    if 'drivenc.gov' in hosts:
        hosts.add('www.drivenc.gov')
    return hosts

class MediaRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not clean_url(newurl) or urlsplit(clean_url(newurl)).netloc not in self.hosts:
            raise ValueError('unsupported publisher redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def media_fetch(url, cam, range_header=None):
    hosts = hosts_for(cam)
    if not clean_url(url) or urlsplit(clean_url(url)).netloc not in hosts:
        raise ValueError('unsupported media origin')
    headers = {'User-Agent': UA, 'Cache-Control': 'no-cache'}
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
    if not clean_url(url) or urlsplit(clean_url(url)).netloc not in hosts:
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

# Alaska 511 serves this identical PNG with HTTP 200 when a camera is offline.
OFFLINE_IMAGES = {'e608c39b77e5480ce13682b571638e4246ff519dd6c79402c393db5e273aab19'}

def frame_info(body):
    mime = image_type(body)
    digest = hashlib.sha256(body).hexdigest()
    if digest in OFFLINE_IMAGES:
        raise ValueError('Publisher reports this camera is offline')
    return mime, digest

def segment_type(body, url):
    path = urlsplit(url).path.lower()
    if body.startswith(b'G') and len(body) > 188 and body[188:189]==b'G':
        return 'video/mp2t'
    if body[4:8] in (b'ftyp',b'styp',b'moof',b'mdat') or path.endswith(('.m4s','.mp4')):
        return 'video/mp4'
    if body.startswith(b'WEBVTT'):
        return 'text/vtt'
    return 'application/octet-stream'

def viewer_hosts(port):
    hosts = {f'127.0.0.1:{port}',f'localhost:{port}'}
    name = os.environ.get('CODESPACE_NAME','')
    domain = os.environ.get('GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN','')
    if (os.environ.get('CODESPACES')=='true' and re.fullmatch(r'[a-z0-9-]+',name)
            and re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+',domain)):
        forwarded = f'{name}-{port}.{domain}'
        hosts.update((forwarded,forwarded+':443'))
    return hosts

def publisher_error(exc):
    if isinstance(exc,HTTPError):
        if exc.code in (401,403): return 403, 'Publisher restricted playback'
        if exc.code in (404,410): return 404, 'Publisher removed this feed'
        if exc.code==429: return 429, 'Publisher is limiting requests'
        return 502, f'Publisher returned HTTP {exc.code}'
    if isinstance(exc,TimeoutError) or isinstance(getattr(exc,'reason',None),TimeoutError):
        return 504, 'Publisher timed out'
    if isinstance(exc,ValueError):
        if str(exc)=='Publisher reports this camera is offline': return 503, str(exc)
        return 502, 'Publisher returned unsupported media'
    return 502, 'Could not reach publisher'

def bundled_tile(z, x, y):
    """Leaflet requests XYZ. MBTiles stores rows from the south edge of the world."""
    uri = (ROOT/'data/us-roads.mbtiles').as_uri()+'?mode=ro&immutable=1'
    with closing(sqlite3.connect(uri,uri=True)) as db:
        return db.execute(
            'SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?',
            (z,x,(1<<z)-1-y)
        ).fetchone()

class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address):
        super().__init__(address, Handler)
        self.viewer_hosts = viewer_hosts(self.server_port)
        self.cache_path = ROOT/'.camgrid-cache'/'v1'
        self.refresh_status = {'checked':None,'state':'Bundled directory'}
        self.shutdown_event = threading.Event()
        self.route_slots = threading.BoundedSemaphore(4)
        self.layer_slots = threading.BoundedSemaphore(6)
        self.planner = None
        self.install_catalog(read_catalog(self.cache_path))
        self.slots = threading.BoundedSemaphore(24)
        self.tile_slots = threading.BoundedSemaphore(8)
        self.frames = OrderedDict()
        self.frame_lock = threading.Lock()

    @property
    def cameras(self):
        return self.catalog_snapshot[0]

    def install_catalog(self, cameras):
        public = []
        for c in cameras.values():
            row = {k:v for k,v in c.items() if k not in ('url','still')}
            facing = camera_facing(c)
            if facing:
                row['facing'] = facing
            row['hasStill'] = bool(c.get('still'))
            row['publisher'] = c.get('publisher') or REGIONS[c['agency']][1]
            if c['kind']=='link': row['publisher'] = c['url']
            public.append(row)
        directory = json.dumps(public,ensure_ascii=False,separators=(',',':')).encode()
        compressed = gzip.compress(directory, compresslevel=4, mtime=0)
        self.catalog_snapshot=(cameras,directory,compressed,hashlib.sha256(directory).hexdigest())
        road_cameras = {cid:c for cid,c in cameras.items() if not c.get('cctvOnly') or c.get('publicCctv') != public_cctv.PARKS}
        if self.planner is None:
            self.planner=RoutePlanner(road_cameras)
        else:
            self.planner.index=PointIndex((c['id'],c['lon'],c['lat']) for c in road_cameras.values())

    def auto_refresh(self):
        stamp=self.cache_path/'refresh.json'
        try:
            self.refresh_status=json.loads(stamp.read_bytes())
        except (OSError,ValueError):
            pass
        while not self.shutdown_event.is_set():
            delay=max(0,self.refresh_status.get('next',0)-time())
            if self.shutdown_event.wait(max(5,min(86400,delay))):return
            if self.refresh_status.get('next',0)>time():continue
            self.refresh_status=dict(self.refresh_status,state='Checking directories')
            try:
                self.cache_path.mkdir(parents=True,exist_ok=True)
                failed=update_catalog(self.cache_path)
                self.install_catalog(read_catalog(self.cache_path))
                self.refresh_status=dict(checked=conditions.now(),state='Some sources retained' if failed else 'Directories updated',
                                         next=time()+(3 if failed else 24)*3600)
                temp=stamp.with_suffix('.tmp')
                temp.write_text(json.dumps(self.refresh_status))
                os.replace(temp,stamp)
            except (OSError,ValueError):
                self.refresh_status=dict(checked=conditions.now(),state='Directory refresh failed',next=time()+3600)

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

    def do_POST(self):
        host=self.headers.get('Host')
        if host not in self.server.viewer_hosts:
            return self.send(403,b'Unknown viewer host','text/plain')
        origin=self.headers.get('Origin')
        if origin and origin not in {scheme+h for h in self.server.viewer_hosts for scheme in ('https://','http://')}:
            return self.send(403,b'Origin mismatch','text/plain')
        if self.headers.get_content_type()!='application/json':
            return self.send(415,b'Expected JSON','text/plain')
        layer_request = self.path in ('/api/mobility', '/api/service-detail', '/api/flock-region')
        if not layer_request and self.path not in ('/api/route','/api/road-leg','/api/weather','/api/work','/api/inventory'):
            return self.send(404,b'Unknown route','text/plain')
        slots = self.server.layer_slots if layer_request else self.server.route_slots
        if not slots.acquire(timeout=3):
            return self.send(503,b'Service busy. Try again shortly.','text/plain')
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=4096:raise InputError('Invalid request size.')
            body=json.loads(self.rfile.read(length))
            if not isinstance(body,dict):raise InputError('Expected a JSON object.')
            if self.path=='/api/route':
                result=self.server.planner.plan(body)
            elif self.path == '/api/road-leg':
                result = road_leg(body)
            elif self.path == '/api/mobility':
                result = mobility.report(body.get('source'), body.get('area', ''))
            elif self.path == '/api/service-detail':
                result = mobility.service_detail(body.get('area'), body.get('mode'), body.get('id'))
            elif self.path == '/api/flock-region':
                result = conditions.flock_region(body.get('state'))
            elif self.path=='/api/inventory':
                result=conditions.inventory(body.get('state'))
            else:
                route=self.server.planner.lookup(body.get('route'))
                result=conditions.weather(route) if self.path=='/api/weather' else conditions.roadwork(route)
            self.send(200,json.dumps(result,separators=(',',':')).encode(),'application/json')
        except (BrokenPipeError,ConnectionResetError):
            pass
        except AddressUnavailable as err:
            self.send(503,str(err).encode(),'text/plain')
        except InputError as err:
            self.send(400,str(err).encode(),'text/plain')
        except (KeyError,IndexError,TypeError,ValueError,OSError):
            self.send(502,b'Service unavailable. Try again shortly.','text/plain')
        finally:
            slots.release()

    def do_GET(self):
        try:
            return self.route()
        except (BrokenPipeError,ConnectionResetError):
            pass
        except (HTTPError,URLError,OSError,ValueError) as exc:
            status, message = publisher_error(exc)
            try: self.send(status,message.encode(),'text/plain')
            except (BrokenPipeError,ConnectionResetError): pass

    def route(self):
        if self.headers.get('Host') not in self.server.viewer_hosts:
            return self.send(403,b'Local access only','text/plain')
        path = urlsplit(self.path).path
        if path.startswith('/basemap/'):
            match = re.fullmatch(r'/basemap/us-2026-1/([0-6])/(\d{1,2})/(\d{1,2})\.pbf',path)
            if not match:
                return self.send(404,b'Unknown map tile','text/plain')
            z,x,y=map(int,match.groups())
            if x>=1<<z or y>=1<<z:
                return self.send(404,b'Invalid map coordinates','text/plain')
            try:
                row=bundled_tile(z,x,y)
            except sqlite3.Error:
                return self.send(503,b'Bundled map is missing or damaged. Restore data/us-roads.mbtiles.','text/plain')
            # An empty protobuf tile is valid for ocean with no mapped features.
            return self.send(200,row[0] if row else b'','application/vnd.mapbox-vector-tile',
                             {'Content-Encoding':'gzip'} if row else None,cache='public, max-age=86400')
        tile = re.fullmatch(r'/tiles/(streets|base|labels)/([0-9]{1,2})/([0-9]{1,7})/([0-9]{1,7})', path)
        if tile:
            theme, z, x, y = tile.groups()
            if int(z) > (20 if theme=='streets' else 16) or max(int(x),int(y)) >= 2**int(z):
                return self.send(404,b'Invalid map tile','text/plain')
            service = {'streets':'World_Street_Map', 'base':'Canvas/World_Dark_Gray_Base',
                       'labels':'Canvas/World_Dark_Gray_Reference'}[theme]
            url = f'https://server.arcgisonline.com/ArcGIS/rest/services/{service}/MapServer/tile/{z}/{y}/{x}'
            with self.server.tile_slots:
                body, _, _, _ = media_fetch(url, {'url':url})
            return self.send(200, body, image_type(body), cache='public, max-age=86400')
        if path == '/service-areas.json':
            return self.send(200,json.dumps(mobility.area_directory()).encode(),'application/json')
        if path in ASSETS:
            file,mime = ASSETS[path]
            return self.send(200,(ROOT/file).read_bytes(),mime)
        if path == '/status':
            return self.send(200,json.dumps(dict(self.server.refresh_status,version=self.server.catalog_snapshot[3])).encode(),'application/json')
        if path == '/regions':
            return self.send(200,json.dumps(REGIONS).encode(),'application/json')
        if path == '/cams':
            _,directory,compressed,_=self.server.catalog_snapshot
            if 'gzip' in self.headers.get('Accept-Encoding',''):
                return self.send(200,compressed,'application/json',{'Content-Encoding':'gzip'})
            return self.send(200,directory,'application/json')
        parts = path.strip('/').split('/')
        if len(parts)==2 and parts[0]=='park-player':
            cam = self.server.cameras.get(parts[1])
            if not cam or cam.get('publicCctv') != public_cctv.PARKS:
                return self.send(404,b'Unknown park webcam','text/plain')
            if not self.server.slots.acquire(timeout=2):
                return self.send(503,b'Viewer busy','text/plain')
            try:
                media = public_cctv.park_player(cam)
                public = {k:v for k,v in media.items() if k in ('kind','videoId')}
                return self.send(200,json.dumps(public).encode(),'application/json')
            finally:
                self.server.slots.release()
        if len(parts) not in (2,4) or parts[0] not in ('img','stream','part'):
            return self.send(404,b'Not found','text/plain')
        action,cid = parts[:2]
        cam = self.server.cameras.get(cid)
        if not cam or (action=='part')!=(len(parts)==4):
            return self.send(404,b'Unknown feed','text/plain')
        park_image = action=='img' and cam.get('publicCctv')==public_cctv.PARKS
        if action == 'img':
            target = cam['url'] if cam['kind']=='image' else cam.get('still')
        elif cam['kind']=='hls':
            target = cam['url']
        else:
            target = None
        if not target and not park_image:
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
                return self.send(200,hit[1],hit[2],{'X-Frame-Digest':hit[3]})
        if not self.server.slots.acquire(timeout=2):
            return self.send(503,b'Viewer busy','text/plain')
        try:
            if park_image:
                media = public_cctv.park_player(cam)
                if media['kind'] != 'image':
                    return self.send(404,b'Use the publisher player for this webcam','text/plain')
                target = media['url']
                cam = {**cam, 'url':target}
            body,base,status,crange = media_fetch(target,cam,self.headers.get('Range') if action=='part' else None)
            headers = {'Content-Range':crange}
            if action=='img':
                mime, digest = frame_info(body)
                headers['X-Frame-Digest'] = digest
                if len(body)<1_000_000:
                    with self.server.frame_lock:
                        self.server.frames[cid]=(monotonic(),body,mime,digest)
                        self.server.frames.move_to_end(cid)
                        if len(self.server.frames)>32: self.server.frames.popitem(last=False)
            elif body.startswith(b'#EXTM3U') or action=='stream':
                body = playlist(body,base,cam)
                mime = 'application/vnd.apple.mpegurl'
            else:
                if body.lstrip().startswith(b'<'):
                    raise ValueError('publisher returned markup')
                mime = segment_type(body,base)
            return self.send(status,body,mime,headers)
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
        threading.Thread(target=srv.auto_refresh,daemon=True).start()
        try: srv.serve_forever()
        except KeyboardInterrupt: pass
        finally: srv.shutdown_event.set()
    return 0

if __name__=='__main__':
    raise SystemExit(main())
