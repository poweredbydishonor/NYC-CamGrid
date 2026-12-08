"""Public camera directory parsers. Only names, coordinates and public viewing URLs are kept."""
import hashlib
import re
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

MO_ROOT = 'https://traveler.modot.org'
SOURCES = {
    'national': 'https://raw.githubusercontent.com/SysAdminDoc/StormScope/master/data/cameras.json',
    'algotraffic': 'https://api.algotraffic.com/v4.0/Cameras?take=1000',
    'ohgo': 'https://api.ohgo.com/Cameras',
    'oktraffic': 'https://oktraffic.org/api/MapCameras?filter=%7B%22include%22%3A%5B%22streamDictionary%22%2C%22offlineCamera%22%5D%7D',
    'mo-images': MO_ROOT + '/map/js/snapshot.json',
    'mo-video': MO_ROOT + '/timconfig/feed/desktop/StreamingCams2.json',
    'nysdot': 'https://nysdottg.carsprogram.org/cameras_v1/api/cameras',
    'mass511': 'https://matg.carsprogram.org/cameras_v1/api/cameras',
    'wydot': 'https://www.wyoroad.info/pls/Browse/WRR.Cameras',
    'nyc': 'https://webcams.nyctmc.org/api/cameras',
}

def florida_stream_host(host):
    return bool(re.fullmatch(r'dis-se(?:[1-9]|1[0-9]|2[0-5])\.divas\.cloud', host or ''))


def clean_url(value):
    if not isinstance(value, str):
        return ''
    try:
        p = urlsplit(value.strip())
        if p.scheme != 'https' or (p.port not in (None, 443) and not (p.port == 8200 and florida_stream_host(p.hostname))) or p.username is not None or p.password is not None:
            return ''
        if not re.fullmatch(r'(?:[a-z0-9-]+\.)+[a-z]{2,}', p.hostname or ''):
            return ''
        if re.search(r'[\\\x00-\x1f\x7f]', value) or re.search(r'(?:^|&)(?:api[-_]?key|key|token|signature)=', p.query, re.I):
            return ''
        return urlunsplit(('https', p.hostname + (':8200' if p.port == 8200 else ''), quote(p.path, safe="/:@%+;=,()!$&'~-"), p.query, ''))
    except (ValueError, UnicodeError):
        return ''

# A road's travel direction or a location such as "west of Exit 7" does not identify a lens bearing.
COMPASS_NAMES = dict(zip(
    'N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW'.split(),
    'North North-northeast Northeast East-northeast East East-southeast Southeast South-southeast South South-southwest Southwest West-southwest West West-northwest Northwest North-northwest'.split()))
COMPASS_LOOKUP = {key.casefold(): name for short, name in COMPASS_NAMES.items() for key in (short, name)}
COMPASS_TOKEN = '|'.join(sorted(COMPASS_LOOKUP, key=len, reverse=True))
LOOK_DIRECTION = re.compile(r'\b(?:looking|facing|view(?:s|ing)?)\s+(?:to the\s+)?(' + COMPASS_TOKEN + r')(?:bound)?\b', re.I)
WYDOT_VIEW = re.compile(r' - (' + COMPASS_TOKEN + r') on \S+', re.I)


FACING_FIELDS = ('cameraDirection', 'camera_direction', 'camera:direction', 'surveillance:direction',
                 'facing', 'lookDirection', 'view_direction', 'camera:azimuth', 'azimuth', 'bearing', 'heading', 'orientation')


def reported_facing(properties):
    for key in FACING_FIELDS:
        value = str(properties.get(key, '')).strip()
        if value.casefold() in COMPASS_LOOKUP:
            return COMPASS_LOOKUP[value.casefold()]
        if re.fullmatch(r'\d+(?:\.\d+)?°?', value) and 0 <= float(value.rstrip('°')) <= 360:
            return value.rstrip('°') + '°'
    return None


def camera_facing(camera):
    explicit = reported_facing(camera)
    if explicit:
        return explicit
    name = camera['name']
    match = LOOK_DIRECTION.search(name)
    if not match and camera.get('agency') == 'Wyoming':
        match = WYDOT_VIEW.search(name)
    if match:
        return COMPASS_LOOKUP[match[1].casefold()]
    if camera.get('agency') in ('Ohio', 'New York', 'Massachusetts', 'Kentucky', 'Nevada'):
        _, sep, suffix = name.rpartition(' · ')
        if sep:
            return COMPASS_LOOKUP.get(suffix.strip().casefold())
    return None


def camera(name, state, lat, lon, url, kind, agency, stable=None, area='', alternate=''):
    url = clean_url(url)
    if not url or not name or not state or kind not in ('image', 'hls', 'link'):
        return None
    if lat is not None or lon is not None:
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            return None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == lon == 0):
            return None
        lat, lon = round(lat, 6), round(lon, 6)
    key = hashlib.sha256((stable or url).encode()).hexdigest()[:24]
    nyc = re.fullmatch(r'/api/cameras/([a-fA-F0-9-]{36})/image', urlsplit(url).path)
    if nyc and urlsplit(url).hostname in ('nyctmc.org','webcams.nyctmc.org'):
        key = nyc[1].lower()  # retains NYC wall pins saved by the original release
    row = dict(id=key, name=str(name).strip(), state=state, lat=lat, lon=lon,
               kind=kind, url=url, agency=agency)
    if area and str(area).lower() != 'other':
        row['area'] = str(area)
    if alternate and clean_url(alternate) and clean_url(alternate) != url:
        row['still'] = clean_url(alternate)
    return row

class WyomingDirectory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        href, title = a.get('href', ''), a.get('title', '')
        if tag == 'a' and href.startswith('/web-cam/cache?ref=') and title.startswith('View camera at '):
            name = title[len('View camera at '):]
            self.rows.append(camera(name, 'Wyoming', None, None, urljoin(SOURCES['wydot'], href),
                                    'image', 'Wyoming', stable='wydot:' + name))

def parse(source, data, states):
    rows = []
    if source == 'national':
        for c in data:
            if c['source'] == 'dot' and c['state'] in states:
                row = camera(c['name'], c['state'], c['lat'], c['lon'], c['url'],
                             'link' if c['type']=='embed' else c['type'], c['state'], area=c.get('county'))
                facing = reported_facing(c)
                if row and facing:
                    row['facing'] = facing
                rows.append(row)
    elif source == 'algotraffic':
        for c in data:
            if c.get('accessLevel') != 'Public':
                continue
            loc = c['location']
            video = (c.get('playbackUrls') or {}).get('hls')
            still = c.get('snapshotImageUrl')
            name = ' · '.join(x for x in (loc.get('displayRouteDesignator'),loc.get('displayCrossStreet'),loc.get('city')) if x)
            rows.append(camera(name, 'Alabama', loc['latitude'], loc['longitude'], video or still,
                               'hls' if video else 'image', 'Alabama', stable='algo:'+str(c['id']),
                               alternate=still if video else ''))
    elif source == 'oktraffic':
        for site in data:
            stream = (site.get('streamDictionary') or {}).get('streamSrc')
            rows.append(camera(site.get('location'), 'Oklahoma', site.get('latitude'), site.get('longitude'),
                               stream, 'hls', 'Oklahoma'))
    elif source == 'ohgo':
        for site in data:
            for view in site['Cameras']:
                name = site['Location']
                if view.get('Direction') and view['Direction'] != 'View':
                    name += ' · ' + view['Direction']
                rows.append(camera(name, 'Ohio', site['Latitude'], site['Longitude'],
                                   view.get('LargeURL') or view.get('SmallURL'), 'image', 'Ohio'))
    elif source == 'mo-images':
        for c in data['cameras']:
            rows.append(camera(c['caption'], 'Missouri', c['location']['y'], c['location']['x'],
                               urljoin(MO_ROOT, c['url']), 'image', 'Missouri'))
    elif source == 'mo-video':
        for c in data:
            if not c.get('err') and c.get('html'):
                rows.append(camera(c['location'], 'Missouri', c['y'], c['x'], c['html'], 'hls', 'Missouri'))
    elif source in ('nysdot', 'mass511'):
        state = 'New York' if source == 'nysdot' else 'Massachusetts'
        for site in data:
            if not site.get('public'):
                continue
            loc = site['location']
            for view in site['views']:
                name = site['name']
                if view.get('name') and view['name'] != name:
                    name += ' · ' + view['name']
                video = clean_url(view.get('url'))
                hls = urlsplit(video).path.lower().endswith('.m3u8')
                still = view.get('videoPreviewUrl') or (video if view.get('type')=='STILL_IMAGE' else '')
                rows.append(camera(name, state, loc['latitude'], loc['longitude'], video if hls else still,
                                   'hls' if hls else 'image', state, alternate=still if hls else ''))
    elif source == 'wydot':
        parser = WyomingDirectory()
        parser.feed(data)
        rows = parser.rows
    elif source == 'nyc':
        for c in data if isinstance(data, list) else data['cameras']:
            cid = str(c.get('id', ''))
            if re.fullmatch(r'[0-9a-fA-F-]{36}', cid):
                rows.append(camera(c['name'], 'New York', c['latitude'], c['longitude'],
                                   SOURCES['nyc']+'/'+cid+'/image', 'image', 'New York', area=c.get('area')))
    else:
        raise ValueError('Unknown source')
    return [r for r in rows if r]
