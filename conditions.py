"""Public weather alerts, agency work-zone reports and state-level DeFlock counts."""
import bisect
import json
import math
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from urllib.parse import urlencode

from routes import DEG, MILE, ROOT, InputError, PointIndex, fetch_json

WORK = {
    'MO':('MoDOT','https://traveler.modot.org/timconfig/feed/desktop/mo_wzdx.json'),
    'OH':('OHGO','https://api.ohgo.com/Construction'),
    'IA':('Iowa DOT','https://iowa-atms.cloud-q-free.com/api/rest/dataprism/wzdx/wzdxfeed'),
    'MN':('Minnesota 511','https://mn.carsprogram.org/carsapi_v1/api/wzdx'),
    'WI':('Wisconsin 511','https://511wi.gov/api/wzdx'),
    'IN':('Indiana 511','https://in.carsprogram.org/carsapi_v1/api/wzdx'),
    'MD':('Maryland DOT','https://filter.ritis.org/wzdx_v4.1/mdot.geojson'),
    'AZ':('AZTech','https://wzdxapi.aztech.org/construction'),
    'KY':('Kentucky Transportation Cabinet','https://storage.googleapis.com/kytc-its-2020-openrecords/public/feeds/WZDx/kytc_wzdx_v4.1.geojson'),
}

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

cache=OrderedDict()
locks=[threading.Lock() for _ in range(32)]
cache_lock=threading.Lock()

def cached(key,ttl,get):
    """Remember last successful data independently from the last attempted check."""
    with locks[hash(key)%len(locks)]:
        with cache_lock:
            existing=cache.get(key)
        if existing and time.monotonic()<existing[0]:return existing[1]
        checked=now()
        try:
            data=get()
            result={'data':data,'received':checked,'checked':checked,'stale':False}
        except (OSError,ValueError,KeyError,IndexError,TypeError):
            result=dict(existing[1]) if existing else {'data':None,'received':None}
            result.update(checked=checked,stale=True)
        with cache_lock:
            cache[key]=(time.monotonic()+(min(120,ttl) if result['stale'] else ttl),result)
            cache.move_to_end(key)
            while len(cache)>128:cache.popitem(last=False)
        return result

def checkpoints(line):
    distances=[0.]
    for (x,y),(u,v) in zip(line,line[1:]):
        distances.append(distances[-1]+DEG*math.hypot((u-x)*math.cos(math.radians((v+y)/2)),v-y))
    count=max(2,min(7,math.ceil(distances[-1]/55000)+1))
    return [line[bisect.bisect_left(distances,distances[-1]*i/(count-1)) if i<count-1 else -1] for i in range(count)]

def weather(route):
    points=checkpoints(route['geometry']['coordinates'])
    def one(p):
        lon,lat=p
        q=f'{lat:.3f},{lon:.3f}'
        def load():
            data=fetch_json('https://api.weather.gov/alerts/active?point='+q,timeout=8)
            return [{'id':v['id'],'name':v['properties']['event'],'detail':v['properties'].get('headline',''),
                     'severity':v['properties'].get('severity'),'expires':v['properties'].get('expires')}
                    for v in data['features'] if v['properties'].get('status')=='Actual']
        return cached(('nws',q),300,load)
    rows={};sources=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i,(p,entry) in enumerate(zip(points,pool.map(one,points)),1):
            sources.append(dict(source=f'NWS point {i}',**{k:entry[k] for k in ('checked','received','stale')}))
            for v in entry['data'] or []:
                rows.setdefault(v['id'],dict(v,lat=p[1],lon=p[0],point=i))
    return dict(items=list(rows.values()),sources=sources,points=len(points))

@lru_cache(maxsize=1)
def state_boxes():
    states=json.loads((ROOT/'data/regions.json').read_bytes())
    data=json.loads((ROOT/'data/states.json').read_bytes())
    output={}
    for f in data['features']:
        code=states[f['properties']['name']][0]
        if code not in WORK:continue
        g=f['geometry'];polys=g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]
        xy=[point for p in polys for point in p[0]]
        output[code]=(min(p[0] for p in xy),min(p[1] for p in xy),max(p[0] for p in xy),max(p[1] for p in xy))
    return output

def vertices(geometry):
    typ=geometry.get('type');p=geometry.get('coordinates') or []
    if typ=='Point':return [p]
    if typ in ('MultiPoint','LineString'):return p
    if typ=='MultiLineString':return [v for line in p for v in line]
    return []

def work_data(state):
    data=fetch_json(WORK[state][1],limit=28_000_000)
    rows={};points=[]
    if state=='OH':
        for v in data:
            sid=str(v['Id'])
            rows[sid]=dict(name=v['Location'],detail=v.get('Description',''),impact=v.get('Status',''),
                           expires=v.get('EndDate',''),lat=v['Latitude'],lon=v['Longitude'])
            points.append((sid,v['Longitude'],v['Latitude']))
    else:
        for i,feature in enumerate(data['features']):
            p=feature['properties'];core=p.get('core_details',p)
            path=[v for v in vertices(feature.get('geometry') or {}) if len(v)>=2]
            if not path:continue
            sid=str(feature.get('id') or i)
            names=core.get('road_names') or []
            rows[sid]=dict(name=' / '.join(names) or 'Road work',detail=core.get('description',''),
                           impact=p.get('vehicle_impact',''),expires=p.get('end_date',''),lat=path[0][1],lon=path[0][0])
            points.extend((sid,v[0],v[1]) for v in path)
    return rows,PointIndex(points)

def roadwork(route):
    line=route['geometry']['coordinates'];width=route['width']*MILE
    states=[s for s,(w,b,e,n) in state_boxes().items() if any(w-.15<=x<=e+.15 and b-.1<=y<=n+.1 for x,y in line)]
    sources=[];items=[]
    for state in states:
        name=WORK[state][0];entry=cached(('work',state),900,lambda:work_data(state))
        sources.append(dict(source=name,**{k:entry[k] for k in ('checked','received','stale')}))
        if entry['data'] is None:continue
        rows,index=entry['data']
        for v in index.along(line,width,route['meters'],with_point=True):
            items.append(dict(rows[v['id']],source=name,**v))
    return dict(items=sorted(items,key=lambda v:v['mile']),sources=sources)

def inventory(state):
    regions=json.loads((ROOT/'data/regions.json').read_bytes())
    if state and state not in regions:raise InputError('Choose a listed jurisdiction.')
    def load():
        if not state:
            try:
                d=fetch_json('https://cdn.deflock.me/alpr-counts.json',limit=100000,timeout=6)
                return {'count':int(d['us']),'source':'DeFlock','asOf':None}
            except (OSError,ValueError,KeyError,TypeError):
                pass
        path='north-america/us'
        if state=='Puerto Rico':path='north-america/us/puerto-rico'
        elif state:path+='/'+state.lower().replace(' ','-')
        url='https://taginfo.geofabrik.de/'+path+'/api/4/tag/stats?key=surveillance%3Atype&value=ALPR'
        data=fetch_json(url,limit=100000,timeout=8)
        count=next((r['count'] for r in data['data'] if r['type']=='nodes'),None)
        if count is None:raise ValueError('Incomplete count')
        return {'count':int(count),'source':'OpenStreetMap · Geofabrik Taginfo','asOf':data['data_until']}
    return cached(('inventory',state),3600,load)


def regional_tags(state):
    area = state.lower().replace(' ', '-')
    path = 'north-america/us' + ('/' + area if area else '')
    return 'https://taginfo.geofabrik.de/' + path + '/api/4/tag/'


def flock_devices(state):
    query = urlencode({'key':'manufacturer', 'value':'Flock Safety'})
    report = fetch_json(regional_tags(state) + 'stats?' + query, limit=50000, timeout=8)
    nodes = next((row['count'] for row in report['data'] if row['type'] == 'nodes'), None)
    if nodes is None:
        raise ValueError('Missing manufacturer count')
    return {'count':int(nodes), 'asOf':report['data_until'], 'readers':None}


def flock_count(state):
    """Count tagged devices. Show the ALPR subset only when the same dataset publishes it."""
    result = flock_devices(state)
    if result['count'] == 0:
        return dict(result, readers=0)
    query = urlencode({'key':'surveillance:type', 'value':'ALPR', 'filter':'nodes', 'page':1, 'rp':250})
    try:
        report = fetch_json(regional_tags(state) + 'combinations?' + query, limit=250000, timeout=8)
        if result['asOf'] == report['data_until']:
            result['readers'] = next((r['together_count'] for r in report['data']
                                      if r['other_key']=='manufacturer' and r['other_value']=='Flock Safety'), None)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return result


def flock_region(state):
    regions = json.loads((ROOT / 'data/regions.json').read_bytes())
    if not isinstance(state, str) or (state and state not in regions):
        raise InputError('Choose a listed jurisdiction.')
    return cached(('flock-region', state), 3600, lambda: flock_count(state))
