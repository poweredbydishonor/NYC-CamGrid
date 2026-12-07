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

def fetch_json(url,limit=12_000_000,timeout=14):
    request=Request(url,headers={'User-Agent':CONTACT,'Accept':'application/json, application/geo+json'})
    with build_opener(SameHost()).open(request,timeout=timeout) as r:
        raw=r.read(limit+1)
    if len(raw)>limit:
        raise ValueError('Service response too large')
    return json.loads(raw)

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

geo_lock=threading.Lock()
last_geo=0.0

@lru_cache(maxsize=256)
def resolve(query):
    global last_geo
    coord=re.fullmatch(r'\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*',query)
    if coord:
        lat,lon=map(float,coord.groups())
        if not valid_point(lon,lat):raise InputError('Enter valid latitude, longitude coordinates.')
        return [point_name(query,lon,lat)]
    lookup,local=places()
    key=norm(query)
    for name,code in lookup.items():
        if key.endswith(' '+name):
            key=key[:-len(name)]+code
            break
    if key in local:
        return sorted(local[key],key=lambda p:p['label'])[:55]
    with geo_lock:
        time.sleep(max(0,1.1-(time.monotonic()-last_geo)))
        try:
            rows=fetch_json('https://nominatim.openstreetmap.org/search?'+urlencode(
                {'q':query,'format':'jsonv2','countrycodes':'us,pr','limit':5}),limit=100000)
        finally:
            last_geo=time.monotonic()
    return [point_name(r['display_name'],float(r['lon']),float(r['lat'])) for r in rows]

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
            raise InputError(('Starting location' if not start else 'Destination')+' could not be found. Try adding a state or ZIP code.')
        if len(start)!=1 or len(end)!=1:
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
