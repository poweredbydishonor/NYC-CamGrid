"""Alternate formats and current image IDs from public agency camera directories."""
import gzip
import json
import os
import re
import tempfile
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from providers import camera, clean_url, reported_facing

# The viewer only uses media on these reviewed agency or publisher CDN hosts.
MAPS = {
    'ak': ('Alaska', '511.alaska.gov', ()),
    'nv': ('Nevada', 'www.nvroads.com', (
        'd1wse1.its.nv.gov','d1wse2.its.nv.gov','d1wse3.its.nv.gov','d1wse4.its.nv.gov',
        'd1wse5.its.nv.gov','d2wse1.its.nv.gov','d2wse2.its.nv.gov','d3wse1.its.nv.gov')),
    'wi': ('Wisconsin', '511wi.gov', ('cctv1.dot.wi.gov','cctv2.dot.wi.gov')),
    'la': ('Louisiana', 'www.511la.org', (
        'itsstreamingno.dotd.la.gov','itsstreamingbr.dotd.la.gov','itsstreamingbr2.dotd.la.gov')),
    'fl': ('Florida', 'fl511.com', ()),
    'ut': ('Utah', 'udottraffic.utah.gov', ()),
    'id': ('Idaho', '511.idaho.gov', ()),
    'az': ('Arizona', 'az511.gov', ()),
    'ct': ('Connecticut', 'www.ctroads.org', ()),
    'pa': ('Pennsylvania', '511pa.com', ()),
    'nc': ('North Carolina', 'www.drivenc.gov', ()),
}
CARS = {
    'ia': ('Iowa','iatg.carsprogram.org','video.iowadot.gov','atmsqf.iowadot.gov'),
    'mn': ('Minnesota','mntg.carsprogram.org','video.dot.state.mn.us','public.carsprogram.org'),
}
FERRY = ('ubwk93C3','XogzbMib','FsOGfNId','lxHUe3TN','hN4hXxOq','7964lNnn')
DISTRICTS = tuple('cal'+str(i) for i in range(1,13))
GROUPS = (*MAPS, *CARS, *DISTRICTS, 'ferry')


def public_video(value, hosts):
    url = clean_url(value)
    p = urlsplit(url)
    return url if p.hostname in hosts and p.path.lower().endswith('.m3u8') else ''


def map_views(key, sites):
    state, host, media_hosts = MAPS[key]
    rows = []
    for site in sites:
        if not site.get('visible'):
            continue
        wkt = site['latLng']['geography']['wellKnownText']
        point = re.fullmatch(r'POINT\s*\(\s*([-\d.]+)\s+([-\d.]+)\s*\)', wkt or '', re.I)
        lon,lat=(float(point[1]),float(point[2])) if point else (None,None)
        if lon==0 and lat==0:
            lon,lat=None,None
        place = site.get('location')
        if not place or place.strip().upper()=='N/A':
            place = site.get('roadway') or f'{state} camera {site["id"]}'
        for view in site['images']:
            if view.get('disabled') or view.get('blocked'):
                continue
            path = view.get('imageUrl') or ''
            if not re.fullmatch(r'/map/Cctv/\d+', path, re.I):
                continue
            still = 'https://'+host+path
            video = ''
            if view.get('isVideoAuthRequired') is False and not view.get('videoDisabled'):
                video = public_video(view.get('videoUrl'), media_hosts)
            name = place
            if len(site['images']) > 1:
                desc = (view.get('description') or '').strip()
                angle = desc if desc and desc.upper()!='N/A' else f'view {view["id"]}'
                name = f'{place} · {angle}'
            row = camera(name, state, lat, lon, video or still,
                         'hls' if video else 'image', state, stable='511:'+key+':'+str(view['id']), alternate=still if video else '')
            if row:
                if key == 'fl' and str(site['id']).isdigit():
                    row['publisher'] = 'https://fl511.com/map#camera-' + str(site['id'])
                    roadway = str(site.get('direction') or '').strip()
                    if roadway.lower() in ('northbound','southbound','eastbound','westbound'):
                        row['roadDirection'] = roadway.lower()
                    channel = re.fullmatch(r'/chan-(\d+)_h/index\.m3u8', urlsplit(view.get('videoUrl') or '').path)
                    if channel:
                        row['flChannel'] = channel[1]
                    if view.get('videoUrl') and not view.get('videoDisabled'):
                        row['publisherVideo'] = True
                facing = reported_facing(view) or reported_facing(site)
                if facing:
                    row['facing'] = facing
                row['siteId'] = str(site['id'])
                rows.append(row)
    return rows


def pairs(key, data):
    """Only combine formats published together for the same view."""
    result = []
    if key in CARS:
        state, _, video_host, image_host = CARS[key]
        candidates = ((v.get('url'),v.get('videoPreviewUrl'),v.get('name') or s['name'],
                       s['location']['latitude'],s['location']['longitude'])
                      for s in data if s.get('public') for v in s['views'])
    elif key in DISTRICTS:
        state='California'
        video_host, image_host = 'wzmedia.dot.ca.gov', 'cwwp2.dot.ca.gov'
        entries=(item['cctv'] for item in data['data'])
        candidates = ((c['imageData'].get('streamingVideoURL'),c['imageData']['static'].get('currentImageURL'),
                       c['location']['locationName'],c['location']['latitude'],c['location']['longitude']) for c in entries)
    else:
        for media_id, item in data.items():
            if media_id not in FERRY:
                continue
            for entry in item.get('playlist', []):
                if entry.get('mediaid')!=media_id or entry.get('duration')!=0:
                    continue
                for source in entry['sources']:
                    video = public_video(source.get('file'), {'5b18e54927a82.streamlock.net'})
                    if video:
                        result.append([f'https://cdn.jwplayer.com/players/{media_id}-wHOfzSFM.html', video])
                        break
        return result
    for raw_video, raw_image, name, lat, lon in candidates:
        video = public_video(raw_video, (video_host,))
        image = clean_url(raw_image)
        if video and urlsplit(image).hostname == image_host:
            view=camera(name,state,lat,lon,video,'hls',state,alternate=image)
            if view:result.append(view)
    return result


def fetch_group(key, get_json):
    if key in MAPS:
        host = MAPS[key][1]
        rows = []
        while True:
            query = dict(draw=1,start=len(rows),length=600,columns=[],order=[],search={'value':'','regex':False})
            args = urlencode({'query':json.dumps(query,separators=(',',':')), 'lang':'en'})
            page = get_json(f'https://{host}/List/GetData/Cameras?{args}')
            if not page['data'] or not 0 < int(page['recordsTotal']) <= 25000:
                raise ValueError('Incomplete camera list')
            rows.extend(page['data'])
            if len(rows)>=int(page['recordsTotal']):
                break
        if len({r['id'] for r in rows})!=len(rows) or len(rows)!=int(page['recordsTotal']):
            raise ValueError('Inconsistent camera list')
        return map_views(key,rows)
    if key in DISTRICTS:
        d = int(key[3:])
        data = get_json(f'https://cwwp2.dot.ca.gov/data/d{d}/cctv/cctvStatusD{d:02}.json')
        if not data.get('data'):
            raise ValueError('Empty Caltrans directory')
    elif key in CARS:
        data = get_json(f'https://{CARS[key][1]}/cameras_v1/api/cameras')
    else:
        data = {mid:get_json('https://cdn.jwplayer.com/v2/media/'+mid) for mid in FERRY}
    return pairs(key,data)


def save(directory, key, rows):
    directory.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        raw = json.dumps(rows, ensure_ascii=False, separators=(',',':')).encode()
        path.write_bytes(gzip.compress(raw,mtime=0))
        os.replace(path,directory/(key+'.json.gz'))
    finally:
        if path.exists():
            path.unlink()


def location(row):
    return (row['lat'],row['lon'])


def merge_map(cameras, key, rows):
    state, host, _ = MAPS[key]
    hosts = {host,host[4:] if host.startswith('www.') else host}
    if key=='az':
        hosts.add('az511.com')
    previous = defaultdict(list)
    retired = []
    if key=='fl':
        # The legacy DIVAS image directory has been withdrawn. Keep a pin alias
        # only when the state directory identifies the same published view.
        for cid, row in list(cameras.items()):
            if row['agency']==state and urlsplit(row['url']).hostname in ('images-dim.divas.cloud','snapshots.divas.cloud'):
                retired.append(cameras.pop(cid))
    aliases = defaultdict(list)
    if retired:
        for field in ('flChannel','name'):
            index = defaultdict(list)
            for row in rows:
                if row.get(field):
                    index[row[field]].append(row)
            for old in retired[:]:
                channel = re.search(r'chan-(\d+)\.jpg$',urlsplit(old['url']).path,re.I)
                value = old['name'] if field=='name' else (channel[1] if channel else None)
                matches = index.get(value,[])
                if len(matches)==1 and None not in (*location(matches[0]),*location(old)):
                    target = matches[0]
                    if max(abs(target[k]-old[k]) for k in ('lat','lon'))<.004:
                        aliases[target['id']].append(old['id'])
                        retired.remove(old)
    for cid, row in list(cameras.items()):
        url = urlsplit(row['url'])
        if row['agency']==state and url.hostname in hosts and url.path.lower().startswith('/map/cctv/'):
            previous[location(row)].append(row)
            del cameras[cid]
    sites_at = defaultdict(set)
    for row in rows:
        sites_at[location(row)].add(row['siteId'])
    single_previous = {loc for loc, entries in previous.items() if len(entries)==1}
    for row in rows:
        site_id = row.pop('siteId')
        row.pop('flChannel',None)
        if row['id'] in aliases:
            row['aliases'] = aliases[row['id']]
        loc = location(row)
        old = previous.get(loc, [])
        image_id = urlsplit(row.get('still') or row['url']).path.rsplit('/',1)[-1]
        match = next((r for r in old if urlsplit(r['url']).path.rsplit('/',1)[-1]==image_id),None)
        # Older catalogs used site IDs, and Alaska's old URLs used retired IDs.
        if not match and loc!=(None,None) and len(sites_at[loc])==1 and loc in single_previous and old:
            match = old[0]
        if match:
            row.update(id=match['id'],state=match['state'],previousName=match['name'])
            old.remove(match)
        if key == 'fl':
            # Match old view IDs before discarding the legacy image/stream addresses.
            site = str(site_id)
            row['publisher'] = 'https://fl511.com/map#camera-' + site if site.isdecimal() else 'https://fl511.com/cctv'
            row.update(kind='link', url=row['publisher'], fl511Map=True)
            row.pop('still', None)
        cameras[row['id']] = row


def apply(cameras, directory, override=None):
    formats = {}
    new_views = {}
    for key in GROUPS:
        path = directory/(key+'.json.gz')
        if override:
            cached=override/path.name
            if cached.exists() and (not path.exists() or cached.stat().st_mtime >= path.stat().st_mtime):
                path=cached
        if not path.exists():
            continue
        with gzip.open(path,'rt',encoding='utf8') as src:
            rows = json.load(src)
        if (key=='fl' and override and path.parent==override and (directory/path.name).exists()
                and (not rows or 'publisher' not in rows[0])):
            with gzip.open(directory/path.name,'rt',encoding='utf-8') as src:
                rows = json.load(src)
        if key in MAPS:
            if rows:
                merge_map(cameras,key,rows)
        elif key=='ferry':
            for other,video in rows:
                formats[other]=(other,video)
        else:
            for view in rows:
                other,video=view['still'],view['url']
                formats[other]=formats[video]=(other,video)
                new_views[video]=view
    for row in cameras.values():
        pair = formats.get(row['url'])
        if pair:
            other, row['url'] = pair
            if row['kind']=='link':
                row['publisher'] = other
            else:
                row['still'] = other
            row['kind'] = 'hls'
            new_views.pop(row['url'],None)
    for view in new_views.values():
        cameras.setdefault(view['id'],view)
