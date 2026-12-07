"""Public road routing, place lookup, and distance-ordered camera corridors."""
import gzip
import json
import math
import re
import secrets
import threading
import time
import unicodedata
from collections import defaultdict, OrderedDict
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

MILE = 1609.344
DEG = math.pi * 6371008.8 / 180
CONTACT = 'CamGrid public road viewer (https://github.com/poweredbydishonor/NYC-CamGrid)'
ROOT = Path(__file__).resolve().parent

class InputError(ValueError):
    pass

class SameHost(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if (new.scheme,new.hostname,new.port) != ('https',old.hostname,old.port) or new.username or new.password:
            raise ValueError('Unexpected service redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch_bytes(url,limit,timeout,accept='*/*'):
    request=Request(url,headers={'User-Agent':CONTACT,'Accept':accept})
    with build_opener(SameHost()).open(request,timeout=timeout) as r:
        raw=r.read(limit+1)
    if len(raw)>limit:
        raise ValueError('Service response too large')
    return raw

def fetch_json(url,limit=12_000_000,timeout=14):
    return json.loads(fetch_bytes(url,limit,timeout,'application/json, application/geo+json'))

def norm(s):
    text=unicodedata.normalize('NFKD',s.casefold())
    return ' '.join(re.sub(r'[^a-z0-9 ]','',text.replace(',',' ')).split())

def valid_point(lon,lat):
    return (isinstance(lat,(int,float)) and isinstance(lon,(int,float))
            and math.isfinite(lat) and math.isfinite(lon) and -90<lat<90 and -180<=lon<=180)

def point_name(name,lon,lat):
    return {'label':name,'lon':round(lon,6),'lat':round(lat,6)}

@lru_cache(maxsize=1)
def places():
    states=json.loads((ROOT/'data/regions.json').read_bytes())
    full={norm(n):r[0].lower() for n,r in states.items()}
    by_name=defaultdict(list)
    with gzip.open(ROOT/'data/places.json.gz','rt',encoding='utf8') as f:
        for name,state,lat,lon in json.load(f):
            rec=point_name(name+', '+state,lon,lat)
            for spelling in {norm(name),norm(name)+' '+state.lower()}:
                by_name[spelling].append(rec)
    return full,by_name

@lru_cache(maxsize=1)
def zip_areas():
    with gzip.open(ROOT / 'data/zip-areas.json.gz', 'rt') as source:
        return json.load(source)


def local_city(query):
    states, names = places()
    key = norm(re.sub(r',?\s+(?:United States(?: of America)?|USA|US)$', '', query, flags=re.I))
    key = re.sub(r' \d{5}(?:\d{4})?$', '', key)
    for state in sorted(states, key=len, reverse=True):
        if key.endswith(' ' + state):
            key = key[:-len(state)] + states[state]
            break
    found = names.get(key) or names.get(re.sub(r'^saint ', 'st ', key)) or []
    return sorted(found, key=lambda point: point['label'])[:55]


def census_address(query):
    data = fetch_json('https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?' +
                      urlencode({'address': query, 'benchmark': 'Public_AR_Current', 'format': 'json'}),
                      limit=200000, timeout=6)
    return [dict(point_name(row['matchedAddress'], row['coordinates']['x'], row['coordinates']['y']),
                 source='U.S. Census address range') for row in data['result']['addressMatches'][:8]
            if valid_point(row['coordinates']['x'], row['coordinates']['y'])]


def landmark(query):
    name, comma, locality = query.partition(',')
    nearby = local_city(locality.strip()) if comma else []
    if len(nearby) != 1 or len(name.strip()) < 3:
        return []
    url = 'https://en.wikipedia.org/w/api.php?' + urlencode({
        'action':'query', 'titles':name.strip(), 'prop':'coordinates', 'format':'json', 'redirects':1})
    pages = fetch_json(url, limit=64000, timeout=5)['query']['pages']
    for page in pages.values():
        for coords in page.get('coordinates', []):
            lat, lon = coords['lat'], coords['lon']
            city = nearby[0]
            if valid_point(lon, lat) and abs(lat-city['lat']) < .5 and abs(lon-city['lon']) < .7:
                return [dict(point_name(page['title'] + ', ' + city['label'], lon, lat),
                             source='Wikipedia landmark', confirm=True)]
    return []


geo_lock = threading.Lock()
last_geo = 0.0


def osm_search(query):
    global last_geo
    with geo_lock:
        time.sleep(max(0, 1.1 - (time.monotonic() - last_geo)))
        try:
            rows = fetch_json('https://nominatim.openstreetmap.org/search?' +
                              urlencode({'q':query, 'format':'jsonv2', 'countrycodes':'us,pr', 'limit':5}),
                              limit=100000, timeout=6)
        finally:
            last_geo = time.monotonic()
    return [dict(point_name(row['display_name'], float(row['lon']), float(row['lat'])),
                 source='OpenStreetMap', confirm=True) for row in rows]


def photon_search(query):
    data = fetch_json('https://photon.komoot.io/api/?' + urlencode({'q':query, 'limit':6, 'lang':'en'}),
                      limit=150000, timeout=6)
    matches = []
    for feature in data['features']:
        props = feature['properties']
        if str(props.get('countrycode', '')).upper() not in ('US','PR'):
            continue
        lon, lat = feature['geometry']['coordinates'][:2]
        street = ' '.join(filter(None, (props.get('housenumber'), props.get('street'))))
        parts = (props.get('name'), street, props.get('city'), props.get('state'), props.get('postcode'))
        label = ', '.join(dict.fromkeys(filter(None, parts)))
        if label and valid_point(lon, lat):
            matches.append(dict(point_name(label, lon, lat), source='Photon / OpenStreetMap', confirm=True))
    return matches


class LookupMiss(Exception):
    pass


class AddressUnavailable(OSError):
    pass


@lru_cache(maxsize=256)
def online_place(query):
    numbered = re.match(r'^\d+[A-Za-z]?\s+\S', query)
    services = (census_address, osm_search, photon_search) if numbered else (landmark, osm_search, photon_search)
    failures = 0
    for service in services:
        try:
            matches = service(query)
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            failures += 1
            continue
        if matches:
            return matches
    if failures:
        raise AddressUnavailable('Address lookup was incomplete. Retry or use Pick on map.')
    raise LookupMiss()


def resolve(query):
    coord = re.fullmatch(r'\s*([+-]?\d+(?:\.\d+)?)\s*(?:[,;]|\s)\s*([+-]?\d+(?:\.\d+)?)\s*', query)
    if coord:
        lat, lon = map(float, coord.groups())
        if not valid_point(lon, lat):
            raise InputError('Enter valid latitude, longitude coordinates.')
        return [point_name(query, lon, lat)]
    postal = re.fullmatch(r'(\d{5})(?:-\d{4})?', query)
    if postal:
        code = postal.group(1)
        if code in zip_areas():
            lat, lon = zip_areas()[code]
            return [point_name('ZIP area ' + code, lon, lat)]
    local = local_city(query)
    if local:
        return local
    try:
        return online_place(query)
    except LookupMiss:
        return []


def resolve_input(value):
    if isinstance(value,dict):
        lat,lon=value.get('lat'),value.get('lon')
        if valid_point(lon,lat):return [point_name(str(value.get('label',''))[:250],lon,lat)]
    elif isinstance(value,str) and 2<=len(value.strip())<=220:
        return resolve(value.strip())
    raise InputError('Enter a city and state, street address, or latitude and longitude.')

@lru_cache(maxsize=16)
def road(start, end):
    coords=';'.join(f'{lon:.6f},{lat:.6f}' for lon,lat in (start,end))
    query='/route/v1/driving/'+coords+'?overview=full&geometries=geojson&steps=false'
    try:
        data=fetch_json('https://routing.openstreetmap.de/routed-car'+query)
    except (OSError,ValueError):
        data=fetch_json('https://router.project-osrm.org'+query)
    if data.get('code')!='Ok' or not data.get('routes'):
        raise InputError('The routing service found no driving route between these locations.')
    route=data['routes'][0]
    if any(w.get('distance',0)>10000 for w in data.get('waypoints',[])):
        raise InputError('An endpoint is over six miles from a routable road. Choose a closer location.')
    return route

def road_leg(body):
    endpoints = []
    for name in ('start', 'end'):
        point = body.get(name)
        if not isinstance(point, dict) or not valid_point(point.get('lon'), point.get('lat')):
            raise InputError('Select two cameras with mapped locations.')
        endpoints.append((point['lon'], point['lat']))
    if endpoints[0] == endpoints[1]:
        raise InputError('These views share a location. Select a different camera.')
    route = road(*endpoints)
    return {'geometry': route['geometry'], 'meters': route['distance'], 'seconds': route['duration']}


def cell(x):
    return math.floor(x*10)

class PointIndex:
    def __init__(self, rows):
        self.cells=defaultdict(list)
        for cid,lon,lat in rows:
            if valid_point(lon,lat):
                self.cells[cell(lon),cell(lat)].append((cid,lon,lat))

    def along(self, line, width, road_distance, with_point=False):
        """Project candidate points onto each nearby road segment in local metric coordinates."""
        best={}
        walked=0.0
        for (ax,ay),(bx,by) in zip(line,line[1:]):
            # Routes in the US can cross the 180th meridian in the Aleutians.
            dx=(bx-ax+180)%360-180
            end=ax+dx
            scale=DEG*max(.01,math.cos(math.radians((ay+by)*.5)))
            vx,vy=dx*scale,(by-ay)*DEG
            length=math.hypot(vx,vy)
            if not length:continue
            for x in range(cell(min(ax,end)-width/scale),cell(max(ax,end)+width/scale)+1):
                for y in range(cell(min(ay,by)-width/DEG),cell(max(ay,by)+width/DEG)+1):
                    for cid,lon,lat in self.cells.get(((x+1800)%3600-1800,y),()):
                        px=((lon-ax+180)%360-180)*scale
                        py=(lat-ay)*DEG
                        t=max(0,min(1,(px*vx+py*vy)/(length*length)))
                        off=math.hypot(px-t*vx,py-t*vy)
                        if off<=width and (cid not in best or off<best[cid][0]):
                            best[cid]=(off,walked+t*length,lon,lat)
            walked+=length
        factor=road_distance/walked if walked else 1
        stops=[]
        for cid,(off,dist,lon,lat) in sorted(best.items(),key=lambda item:(item[1][1],item[0])):
            stop={'id':cid,'mile':round(dist*factor/MILE,2),'offset':round(off/MILE,2)}
            if with_point:stop.update(lon=lon,lat=lat)
            stops.append(stop)
        return stops

class RoutePlanner:
    def __init__(self,cameras):
        self.index=PointIndex((c['id'],c['lon'],c['lat']) for c in cameras.values())
        self.lock=threading.Lock()
        self.recent=OrderedDict()

    def plan(self,body):
        start=resolve_input(body.get('start'));end=resolve_input(body.get('end'))
        if not start or not end:
            raise InputError(('Starting location' if not start else 'Destination')+' could not be found. Add a city and state, or use Pick on map.')
        if len(start)!=1 or len(end)!=1 or start[0].get('confirm') or end[0].get('confirm'):
            return {'choices':{'start':start,'end':end}}
        p,q=start[0],end[0]
        a,b=(p['lon'],p['lat']),(q['lon'],q['lat'])
        if a==b:raise InputError('Choose two different locations.')
        width=body.get('width',1)
        if width not in (.25,.5,1,2,5):raise InputError('Choose a supported corridor width.')
        data=road(a,b)
        line=data['geometry']['coordinates']
        dist=data['distance']
        stops=self.index.along(line,width*MILE,dist)
        route_id=secrets.token_urlsafe(12)
        result=dict(id=route_id,start=p,end=q,width=width,geometry=data['geometry'],meters=dist,
                    seconds=data['duration'],stops=stops)
        with self.lock:
            self.recent[route_id]=result
            while len(self.recent)>12:self.recent.popitem(last=False)
        return result

    def lookup(self,route_id):
        with self.lock:
            route=self.recent.get(route_id)
        if not route:raise InputError('Recalculate this route to refresh its conditions.')
        return route
