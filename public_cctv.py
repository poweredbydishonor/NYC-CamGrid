"""Publisher directories for geolocated public cameras and their advertised players."""
import json
import os
import re
from functools import lru_cache
from html.parser import HTMLParser
from urllib.parse import quote, urlencode, urljoin, urlsplit

from conditions import cached
from providers import camera, clean_url
from routes import ROOT, fetch_bytes, fetch_json

AUSTIN = 'Austin Transportation & Public Works'
SEATTLE = 'Seattle Department of Transportation'
PARKS = 'National Park Service'
AUSTIN_DATA = 'https://data.austintexas.gov/resource/b4k4-adkb.json'
SEATTLE_MAP = 'https://web.seattle.gov/Travelers/'
SEATTLE_GIS = ('https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/'
               'SDOT_Traffic_Cameras/FeatureServer/0/query')
PARK_DATA = 'https://developer.nps.gov/api/v1/webcams'
GROUPS = ('cctv-austin', 'cctv-seattle', 'cctv-parks')


def coordinates(point):
    if not isinstance(point, dict) or point.get('type') != 'Point':
        return None
    values = point.get('coordinates')
    if not isinstance(values, (list, tuple)) or len(values) < 2:
        return None
    try:
        lon, lat = map(float, values[:2])
    except (ValueError, TypeError):
        return None
    if not (-180 <= lon <= 180 and -90 < lat < 90) or (lon == 0 and lat == 0):
        return None
    return lon, lat


def mapped_camera(name, state, xy, feed, kind, agency, identity, publisher, **options):
    row = camera(name, state, xy[1], xy[0], feed, kind, agency, stable=identity, **options)
    if row is None:
        raise ValueError('Invalid published camera')
    row.update(lon=xy[0], lat=xy[1], publicCctv=agency, publisher=publisher)
    return row


def austin_cameras():
    rows = []
    offset = 0
    while True:
        query = urlencode({'$where':"camera_status='TURNED_ON'", '$order':'camera_id',
                           '$select':'camera_id,location_name,location,camera_status,screenshot_address',
                           '$limit':2000, '$offset':offset})
        page = fetch_json(AUSTIN_DATA+'?'+query)
        for item in page:
            cid = str(item.get('camera_id', ''))
            url = clean_url(item.get('screenshot_address'))
            xy = coordinates(item.get('location'))
            if (item.get('camera_status') != 'TURNED_ON' or not xy or not item.get('location_name')
                    or region_for(xy, {'Texas'}) != 'Texas' or not cid.isdigit()
                    or url != f'https://cctv.austinmobility.io/image/{cid}.jpg'):
                continue
            rows.append(mapped_camera(item['location_name'], 'Texas', xy, url, 'image', AUSTIN,
                        'austin-cctv:'+cid, 'https://data.austintexas.gov/d/b4k4-adkb'))
        if len(page) < 2000:
            return rows
        offset += len(page)


def seattle_cameras():
    sites = {}
    offset = 0
    while True:
        query = urlencode({'where':"SERVSTAT='ACTV'", 'outFields':'UNITID', 'orderByFields':'OBJECTID',
                           'outSR':4326, 'f':'geojson', 'resultRecordCount':1000, 'resultOffset':offset})
        response = fetch_json(SEATTLE_GIS+'?'+query)
        page = response['features']
        for item in page:
            point = coordinates(item.get('geometry'))
            if point and region_for(point, {'Washington'}) == 'Washington':
                sites[item['properties']['UNITID']] = point
        more = response.get('exceededTransferLimit') or response.get('properties',{}).get('exceededTransferLimit')
        if not more and len(page) < 1000:
            break
        if not page:
            raise ValueError('Incomplete Seattle GIS directory')
        offset += len(page)

    map_data = fetch_json(SEATTLE_MAP+'api/Map/Data?zoomId=18&type=2')
    # This is the HLS template used by the city's public "Video" control.
    template = fetch_json(SEATTLE_MAP+'api/Map/WowsaUrl')
    address = urlsplit(template)
    if (address.scheme != 'https' or not (address.hostname or '').endswith('.streamlock.net')
            or address.path != '/live/{stream}/playlist.m3u8' or address.query):
        raise ValueError('Seattle published a different player format')
    rows = []
    for group in map_data['Features']:
        for item in group.get('Cameras', []):
            cid, image = item.get('Id'), item.get('ImageUrl', '')
            if (item.get('Type') != 'sdot' or cid not in sites or not item.get('Description')
                    or not re.fullmatch(r'[\w .()&-]+\.jpg', image, re.I)):
                continue
            # The map groups nearby views. Join by ID to the individual camera's GIS point.
            stream = template.replace('{stream}', quote(image[:-4]+'.stream'))
            still = 'https://www.seattle.gov/trafficcams/images/'+quote(image)
            rows.append(mapped_camera(item['Description'], 'Washington', sites[cid], stream, 'hls',
                        SEATTLE, 'seattle-cctv:'+cid, SEATTLE_MAP, alternate=still))
    return rows


@lru_cache(maxsize=1)
def state_polygons():
    polygons = []
    for feature in json.loads((ROOT/'data/states.json').read_bytes())['features']:
        geometry = feature['geometry']
        parts = geometry['coordinates'] if geometry['type']=='MultiPolygon' else [geometry['coordinates']]
        for rings in parts:
            xs, ys = zip(*(point[:2] for point in rings[0]))
            polygons.append((feature['properties']['name'], (min(xs),min(ys),max(xs),max(ys)), rings))
    return polygons


def in_ring(lon, lat, ring):
    inside = False
    previous = ring[-1]
    for point in ring:
        x, y = point[:2]
        px, py = previous[:2]
        if (y > lat) != (py > lat) and lon < (px-x)*(lat-y)/(py-y)+x:
            inside = not inside
        previous = point
    return inside


def region_for(point, declared_states):
    # Assign a region to the published point. Coastal webcams can be just outside a simplified shoreline.
    lon, lat = point
    coastal = None
    for name, (w,s,e,n), rings in state_polygons():
        if w <= lon <= e and s <= lat <= n and in_ring(lon,lat,rings[0]) and not any(in_ring(lon,lat,r) for r in rings[1:]):
            return name if not declared_states or name in declared_states else None
        if declared_states == {name} and w-.15 <= lon <= e+.15 and s-.15 <= lat <= n+.15:
            coastal = name
    return coastal


def park_cameras():
    regions = json.loads((ROOT/'data/regions.json').read_bytes())
    by_code = {v[0]:name for name,v in regions.items()}
    rows = {}
    start = 0
    while True:
        query = urlencode({'api_key':os.environ.get('NPS_API_KEY') or 'DEMO_KEY', 'limit':500, 'start':start})
        response = fetch_json(PARK_DATA+'?'+query)
        for item in response['data']:
            point = coordinates({'type':'Point','coordinates':[item.get('longitude'),item.get('latitude')]})
            url = clean_url(item.get('url'))
            if (item.get('status') != 'Active' or not point or not item.get('id') or not item.get('title')
                    or urlsplit(url).hostname not in ('www.nps.gov','nps.gov')):
                continue
            parks = item.get('relatedParks') or []
            states = {by_code.get(abbr.strip()) for park in parks for abbr in park.get('states','').split(',')}
            state = region_for(point, states - {None})
            if not state:
                continue
            row = mapped_camera(item['title'], state, point, url, 'link', PARKS, 'nps-webcam:'+item['id'], url)
            row['parkName'] = ', '.join(dict.fromkeys(p['fullName'] for p in parks if p.get('fullName')))
            previous = rows.get(row['id'])
            if not previous or urlsplit(url).path == '/media/webcam/view.htm':
                rows[row['id']] = row
        start += len(response['data'])
        if start >= int(response['total']):
            return list(rows.values())
        if not response['data']:
            raise ValueError('Incomplete park webcam directory')


LOADERS = dict(zip(GROUPS, (austin_cameras, seattle_cameras, park_cameras)))


def merge(cameras, rows):
    # Keep existing IDs (wall pins and route stops) when both directories advertise the same feed.
    by_url = {url:c for c in cameras.values() for url in (c['url'],c.get('still')) if url}
    for row in rows:
        existing = by_url.get(row['url']) or by_url.get(row.get('still'))
        if existing:
            existing.update(publicCctv=row['publicCctv'], publisher=row['publisher'], lat=row['lat'], lon=row['lon'])
            if 'parkName' in row:
                existing['parkName'] = row['parkName']
            if row['kind']=='hls' and existing['kind']=='image':
                existing.update(kind='hls',url=row['url'],still=existing['url'])
        else:
            existing = dict(row, cctvOnly=True)
            cameras[row['id']] = existing
        for url in (row['url'],row.get('still')):
            if url:
                by_url[url] = existing


class ParkPlayer(HTMLParser):
    """Read only the webcam media the park explicitly publishes on its viewer page."""
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.container_depth = 0
        self.result = {'kind':'link'}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get('class') or '').split()
        if 'Multimedia__WebcamStatus--Inactive' in classes:
            self.result = {'kind':'offline'}
        if tag == 'div':
            if self.container_depth or 'Multimedia__WebcamContainer' in classes:
                self.container_depth += 1
            return
        if not self.container_depth or not a.get('src') or self.result['kind']=='offline':
            return
        url = clean_url(urljoin(self.page, a.get('src') or ''))
        host = urlsplit(url).hostname or ''
        if tag == 'img' and a.get('id') == 'webcamRefreshImage':
            path = urlsplit(url).path
            if path.endswith('/inactive_webcam.png'):
                self.result = {'kind':'offline'}
            elif (host.endswith(('.nps.gov','.usgs.gov')) or
                  (host == 'assets1.webcam.io' and re.fullmatch(r'/w/[A-Za-z0-9]+/latest\.jpg',path))):
                self.result = {'kind':'image','url':url}
        elif tag == 'iframe' and host in ('www.youtube.com','www.youtube-nocookie.com'):
            video = re.fullmatch(r'/embed/([\w-]{11})/?', urlsplit(url).path, re.ASCII)
            if video:
                self.result = {'kind':'embed','videoId':video[1]}

    def handle_endtag(self, tag):
        if tag == 'div' and self.container_depth:
            self.container_depth -= 1


def park_player(camera):
    url = camera['publisher']
    def resolve():
        parser = ParkPlayer(url)
        parser.feed(fetch_bytes(url, 1_500_000, 6, 'text/html').decode('utf-8','replace'))
        parser.close()
        return parser.result
    return cached(('park-webcam',url), 3600, resolve)['data'] or {'kind':'link'}
