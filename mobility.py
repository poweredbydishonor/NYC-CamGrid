"""Timestamped public passenger services. Keep only the latest provider response."""
import json
import math
import os
import re
import threading
import time
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.parse import urlencode

from conditions import cached
from routes import ROOT, InputError, fetch_json, valid_point
from transit import NATIONAL, mbta_positions, metro_positions, national_positions, national_detail

AREAS = json.loads((ROOT / 'data/service-areas.json').read_bytes())
for area, source in NATIONAL.items():
    AREAS[area] = dict(name=source['name'], state=source['state'], point=source['point'],
                       transit=source['name'], modes=source['modes'], rail='train' in source['modes'])
    for key in ('statePoints','riderUrl'):
        if source.get(key):
            AREAS[area][key] = source[key]
    if source.get('key'):
        AREAS[area]['requiresKey'] = source['key']
for area in AREAS.values():
    if 'state' not in area:
        match = re.search(r', ([A-Z]{2})(?:$|\b)', area['name'])
        if match:
            area['state'] = match[1]


state_names = {v[0]:k for k,v in json.loads((ROOT/'data/regions.json').read_bytes()).items()}
for area in AREAS.values():
    if area.get('state') in state_names:
        area['stateName'] = state_names[area['state']]


def area_directory():
    return {key:dict(area, keyReady=bool(os.environ.get(area['requiresKey']))) if area.get('requiresKey') else area
            for key,area in AREAS.items()}


AIRLINES = {'AAL':'American','ASA':'Alaska','DAL':'Delta','UAL':'United','SWA':'Southwest',
            'JBU':'JetBlue','FFT':'Frontier','NKS':'Spirit','HAL':'Hawaiian','SCX':'Sun Country',
            'SKW':'SkyWest','ENY':'Envoy Air','RPA':'Republic','JIA':'PSA','PDT':'Piedmont',
            'EDV':'Endeavor','QXE':'Horizon','ASH':'Mesa','AAY':'Allegiant','MXY':'Breeze','VXP':'Avelo'}
FLIGHT_NUMBER = re.compile(r'([A-Z]{3})[1-9][0-9]{0,3}[A-Z]?\Z')
# Poll interval and maximum age of a displayable position, in seconds.
INTERVALS = {'rail':(60, 1200), 'transit':(45, 360), 'air':(180, 300)}
SOURCES = {'rail':'Amtraker · Amtrak', 'air':'adsb.lol'}
cache = {}
locks = {('rail', ''):threading.Lock()}
for area_id, config in AREAS.items():
    locks['air', area_id] = threading.Lock()
    if config.get('transit'):
        locks['transit', area_id] = threading.Lock()
air_budget_lock = threading.Lock()
air_wait_until = 0.
air_day = -1
air_calls = 0


def stamp(value):
    if isinstance(value, (float, int)):
        return int(value) if math.isfinite(value) else None
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            return int(parsed.timestamp()) if parsed.tzinfo else None
        except (ValueError, OverflowError, OSError):
            pass
    return None


def rail_positions():
    data = fetch_json('https://api-v3.amtraker.com/v3/trains', limit=5_000_000, timeout=9)
    rows = []
    for group in data.values():
        for train in group:
            if train.get('trainState') != 'Active' or train.get('providerShort') != 'AMTK':
                continue
            stations = train.get('stations') or []
            next_stop = next((s for s in stations if s.get('status') == 'Enroute'), {})
            rows.append(dict(id='amtrak-'+str(train.get('trainID')), mode='train',
                             name=train['routeName']+' '+str(train['trainNum']),
                             lat=train.get('lat'), lon=train.get('lon'), reported=stamp(train.get('lastValTS')),
                             origin=train.get('origName') or (stations[0].get('name') if stations else None),
                             destination=train.get('destName') or (stations[-1].get('name') if stations else None),
                             bearing=train.get('heading'), stop=next_stop.get('name'),
                             eta=stamp(next_stop.get('arr')), scheduled=stamp(next_stop.get('schArr'))))
    return rows


def pause_air(value):
    global air_wait_until
    try:
        wait = int(value)
    except (TypeError, ValueError):
        try:
            wait = parsedate_to_datetime(value).timestamp() - time.time()
        except (TypeError, ValueError, OverflowError):
            wait = 180
    with air_budget_lock:
        air_wait_until = time.time() + max(60, min(wait, 86400))


def airline_positions(area):
    global air_day, air_calls, air_wait_until
    with air_budget_lock:
        now = time.time()
        day = int(now // 86400)
        if day != air_day:
            air_day, air_calls = day, 0
        if air_calls >= 500:
            air_wait_until = max(air_wait_until, (day + 1) * 86400)
        if now < air_wait_until:
            raise ValueError('Airline feed paused by publisher')
        air_calls += 1
    lat, lon = AREAS[area]['point']
    try:
        data = fetch_json(f'https://api.adsb.lol/v2/lat/{lat}/lon/{lon}/dist/100', limit=5_000_000, timeout=8)
    except HTTPError as error:
        if error.code == 429:
            pause_air(error.headers.get('Retry-After'))
        raise
    clock = float(data['now'])
    if clock > 10 ** 12:
        clock /= 1000
    rows = []
    for plane in data['ac']:
        flight = str(plane.get('flight', '')).strip()
        match = FLIGHT_NUMBER.fullmatch(flight)
        if not match or match[1] not in AIRLINES or plane.get('alt_baro') == 'ground':
            continue
        if (plane.get('emergency') or 'none') != 'none' or int(plane.get('dbFlags') or 0) & 1:
            continue
        age = plane.get('seen_pos')
        if not isinstance(age, (float,int)) or not math.isfinite(age) or age < 0:
            continue
        rows.append(dict(id=flight, name=AIRLINES[match[1]]+' · '+flight, mode='air',
                         lat=plane.get('lat'), lon=plane.get('lon'), reported=int(clock-age)))
    return rows


def load(source, area):
    if source == 'rail':
        return rail_positions()
    if source == 'air':
        return airline_positions(area)
    if area in NATIONAL:
        return national_positions(area)
    return mbta_positions() if area == 'bos' else metro_positions(area)


def report(source, area):
    if not isinstance(source, str) or not isinstance(area, str):
        raise InputError('Choose a listed service area and layer.')
    key = (source, '' if source == 'rail' else area)
    if key not in locks:
        raise InputError('No position feed is configured for this service area.')
    poll, max_age = INTERVALS[source]
    with locks[key]:
        current = time.time()
        entry = cache.get(key)
        if not entry or current >= entry['nextCheck']:
            try:
                rows = load(source, area)
                for item in rows:
                    item['reported'] = stamp(item.get('reported') or item.pop('timestamp', None))
                entry = dict(rows=rows, received=int(time.time()), stale=False)
            except (OSError, TypeError, ValueError, KeyError, IndexError):
                entry = dict(entry or {'rows':[], 'received':None}, stale=True)
            entry['checked'] = int(time.time())
            entry['nextCheck'] = entry['checked'] + poll
            if source == 'air':
                entry['nextCheck'] = max(entry['nextCheck'], int(air_wait_until))
            cache[key] = entry
        current = time.time()
        rows = [r for r in entry['rows'] if r['reported'] and -60 <= current-r['reported'] <= max_age
                and valid_point(r.get('lon'), r.get('lat'))]
        return dict(items=rows, source=SOURCES.get(source) or AREAS[area]['transit'],
                    checked=entry['checked'], received=entry['received'], stale=entry['stale'],
                    nextCheck=entry['nextCheck'], maxAge=max_age, omitted=len(entry['rows'])-len(rows))


def airline_detail(area, flight):
    if not isinstance(area, str) or area not in AREAS or not isinstance(flight, str):
        raise InputError('Select a flight on the map.')
    if not any(row['id'] == flight for row in report('air', area)['items']):
        raise InputError('This flight is no longer in the current area report.')

    def reference():
        data = fetch_json('https://api.adsbdb.com/v0/callsign/'+flight, limit=40000, timeout=5)
        route = data['response']['flightroute']
        if route.get('callsign_icao') != flight:
            raise ValueError('Unmatched callsign')
        return {key:' · '.join(filter(None,(route[key].get('iata_code'), route[key].get('municipality'))))
                for key in ('origin','destination')}

    def flight_status():
        query = urlencode({'access_key':os.environ['AVIATIONSTACK_ACCESS_KEY'],
                           'flight_icao':flight, 'flight_status':'active', 'limit':5})
        data = fetch_json('https://api.aviationstack.com/v1/flights?'+query, limit=120000, timeout=6)
        for row in data['data']:
            if row['flight'].get('icao') != flight:
                continue
            dep, arr = row['departure'], row['arrival']
            departed = stamp(dep.get('actual') or dep.get('estimated') or dep.get('scheduled'))
            if departed and -3600 < time.time()-departed < 86400:
                return {'origin':dep.get('iata'), 'destination':arr.get('iata'),
                        'scheduled':stamp(arr.get('scheduled')), 'eta':stamp(arr.get('estimated'))}
        return None

    if os.environ.get('AVIATIONSTACK_ACCESS_KEY'):
        live = cached(('flight-status',flight), 180, flight_status)
        if live['data'] and not live['stale']:
            return dict(live['data'], source='aviationstack flight status', reference=False, checked=live['checked'])
    known = cached(('flight-reference',flight), 3600, reference)
    return dict(known['data'] or {}, source='adsbdb route reference', reference=True, checked=known['checked'])

def service_detail(area, mode, identity):
    if mode == 'air':
        return airline_detail(area, identity)
    if isinstance(area,str) and area in NATIONAL and mode in ('train','bus') and isinstance(identity,str):
        row = next((r for r in report('transit',area)['items'] if r['id']==identity and r['mode']==mode), None)
        if not row:
            raise InputError('This trip is no longer in the agency report.')
        return national_detail(area,row)
    if area != 'bos' or mode not in ('bus', 'train') or not isinstance(identity, str):
        raise InputError('Choose a local MBTA trip or a listed airline flight.')
    rows = report('transit', 'bos')['items']
    if not any(r['id'] == identity and r['mode'] == mode for r in rows):
        raise InputError('This trip is no longer in the current service report.')

    def prediction():
        query = urlencode({'filter[trip]':identity[4:], 'include':'stop', 'sort':'time', 'page[limit]':25})
        data = fetch_json('https://api-v3.mbta.com/predictions?'+query, limit=150000, timeout=6)
        stops = {r['id']:r['attributes']['name'] for r in data.get('included', []) if r['type']=='stop'}
        for record in data['data']:
            attrs = record['attributes']
            when = stamp(attrs.get('arrival_time') or attrs.get('departure_time'))
            if when and time.time() <= when <= time.time()+4*3600:
                stop = record['relationships']['stop']['data']['id']
                return {'stop':stops.get(stop), 'eta':when}
        return {}
    def endpoints():
        query = urlencode({'filter[trip]':identity[4:], 'include':'stop', 'sort':'stop_sequence',
                           'page[limit]':200})
        data = fetch_json('https://api-v3.mbta.com/schedules?'+query, limit=1_500_000, timeout=6)
        stops = {s['id']:s['attributes']['name'] for s in data.get('included',[]) if s['type']=='stop'}
        ordered = sorted(data['data'], key=lambda s:s['attributes']['stop_sequence'])
        if not ordered:
            return {}
        def name(record):
            return stops.get(record['relationships']['stop']['data']['id'])
        return {'origin':name(ordered[0]), 'destination':None if data.get('links',{}).get('next') else name(ordered[-1])}

    result = cached(('mbta-prediction', identity), 45, prediction)
    termini = cached(('mbta-endpoints', identity), 3600, endpoints)
    return dict(termini['data'] or {}, **({} if result['stale'] else result['data']),
                source='MBTA schedule and predictions', checked=result['checked'])
