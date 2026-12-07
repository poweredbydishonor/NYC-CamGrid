import gzip
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import playback
from providers import SOURCES, parse

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
REGIONS = json.loads((DATA/'regions.json').read_bytes())
HOSTS = json.loads((DATA/'hosts.json').read_bytes())
GROUPS = ('national', 'regional', 'oktraffic', 'algotraffic', 'wydot', 'mass511', 'nysdot', 'mo-images', 'mo-video', 'ohgo', 'nyc')
UA = 'CamGrid/2.0 (public traffic viewer)'

def read_group(group, directory=None):
    file = (directory or DATA) / (group + '.json.gz')
    bundled = DATA / (group + '.json.gz')
    if not file.exists() or (directory and bundled.exists() and bundled.stat().st_mtime > file.stat().st_mtime):
        file = bundled
    if not file.exists() and group == 'nyc':
        return []
    with gzip.open(file, 'rt', encoding='utf-8') as src:
        return json.load(src)

def read_catalog(directory=None):
    by_id = {}
    for group in GROUPS:
        for row in read_group(group,directory):
            by_id[row['id']] = row
    # Kansas City Scout and MoDOT publish two formats using the same device ID.
    snapshots = {Path(urlsplit(r['url']).path).stem.casefold(): r for r in by_id.values()
                 if urlsplit(r['url']).hostname == 'www.kcscout.net' and r['kind'] == 'image'}
    for r in list(by_id.values()):
        path = urlsplit(r['url']).path
        if r['agency'] == 'Missouri' and '/CameraStream/' in path:
            device = path.rsplit('/', 1)[-1].casefold()
            key = device[:-3] if device.endswith('-lq') else device
            still = snapshots.get(key)
            if still:
                r['still'] = still['url']
                by_id.pop(still['id'], None)
    playback.apply(by_id, DATA / "playback", (directory/"playback") if directory else None)
    return by_id

def allowed(group, row):
    hosts = HOSTS[group]
    return all(urlsplit(row[k]).hostname in hosts for k in ('url', 'still') if k in row)

class DirectoryRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = urlsplit(newurl)
        if (new.scheme != 'https' or new.hostname != urlsplit(req.full_url).hostname
                or new.port not in (None, 443) or new.username is not None or new.password is not None):
            raise ValueError('unsupported directory redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def refresh(group,directory=None):
    target=directory or DATA
    try:
        opener = build_opener(DirectoryRedirect())
        with opener.open(Request(SOURCES[group], headers={'User-Agent': UA}), timeout=20) as response:
            body = response.read(32_000_001)
        if len(body) > 32_000_000:
            raise ValueError('directory too large')
        rows = parse(group, body.decode() if group == 'wydot' else json.loads(body), REGIONS)
        old = {r['id']: r for r in read_group(group, directory)}
        updated = {}
        for c in rows:
            if not allowed(group, c):
                continue
            if group == 'national' and (c['agency'] in ('Alabama','Ohio','Missouri','Oklahoma') or urlsplit(c['url']).hostname=='webcams.nyctmc.org'):
                continue  # covered by the full agency directories
            previous = old.get(c['id'])
            if previous and previous['lat'] == c['lat'] and previous['lon'] == c['lon']:
                c['state'] = previous['state']
                if not c.get('area') and previous.get('area'):
                    c['area'] = previous['area']
            updated[c['id']] = c
        if not updated:
            raise ValueError('empty directory')
        raw = json.dumps(list(updated.values()), ensure_ascii=False, separators=(',', ':')).encode()
        with tempfile.NamedTemporaryFile(dir=target, delete=False) as tmp:
            temp = Path(tmp.name)
            try:
                tmp.write(gzip.compress(raw, mtime=0))
                tmp.flush()
            except BaseException:
                tmp.close()
                temp.unlink()
                raise
        try:
            os.replace(temp, target/(group+'.json.gz'))
        finally:
            if temp.exists():
                temp.unlink()
        return group, len(updated), None
    except Exception as e:
        return group, 0, str(e)

def refresh_playback(key,directory=None):
    opener = build_opener(DirectoryRedirect())
    def get_json(url):
        with opener.open(Request(url,headers={'User-Agent':UA}),timeout=20) as response:
            body = response.read(32_000_001)
        if len(body)>32_000_000:
            raise ValueError('Directory too large')
        return json.loads(body)
    try:
        rows = playback.fetch_group(key,get_json)
        if not rows and key not in playback.DISTRICTS:
            raise ValueError('Empty format directory')
        playback.save((directory or DATA)/'playback',key,rows)
        return key,len(rows),None
    except Exception as exc:
        return key,0,str(exc)


def update_catalog(directory=None):
    failed = False
    with ThreadPoolExecutor(max_workers=3) as pool:
        from itertools import chain
        jobs=chain(pool.map(lambda k:refresh(k,directory), SOURCES),
                   pool.map(lambda k:refresh_playback(k,directory),playback.GROUPS))
        for group,count,error in jobs:
            if error:
                print(f'{group}: retained existing catalog ({error})')
                failed = True
            else:
                print(f'{group}: refreshed {count:,} views')
    return 1 if failed else 0
