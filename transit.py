"""Read public agency GTFS schedules and GTFS Realtime positions and arrivals."""
import csv
import gzip
import json
import os
import threading
from functools import lru_cache
import io
import re
import struct
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

from conditions import cached
from routes import ROOT, SameHost, fetch_bytes, fetch_json, valid_point

with gzip.open(ROOT/'data/transit-feeds.json.gz', 'rt', encoding='utf-8') as source:
    NATIONAL = json.load(source)


class ScheduleRedirect(SameHost):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if (old.hostname=='github.com' and new.scheme=='https' and new.port in (None,443)
                and new.hostname=='release-assets.githubusercontent.com' and not new.username and not new.password):
            return HTTPRedirectHandler.redirect_request(self,req,fp,code,msg,headers,newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def national_bytes(area, field, limit, timeout):
    source = NATIONAL[area]
    url = source[field]
    headers = {'User-Agent':'CamGrid public passenger transit viewer', 'Accept-Encoding':'identity'}
    key_for_host = {'api.goswift.ly':'SWIFTLY_API_KEY', 'api.wmata.com':'WMATA_API_KEY'}
    secret = source.get('key')
    # Credentials are for the named provider only. Some agencies host their schedule elsewhere.
    if secret and key_for_host.get(urlsplit(url).hostname) == secret:
        if not os.environ.get(secret):
            raise ValueError(f'Configure {secret} for this agency.')
        headers[source['authHeader']] = os.environ[secret]
    policy = ScheduleRedirect() if field=='static' and urlsplit(url).hostname=='github.com' else SameHost()
    with build_opener(policy).open(Request(url, headers=headers), timeout=timeout) as response:
        data = response.read(limit+1)
    if data.startswith(b'\x1f\x8b') and len(data) <= limit:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            data = stream.read(limit+1)
    if len(data)>limit:
        raise ValueError('Transit publisher response too large')
    return data


CINCY = 'https://tmgtfsprd.sorttrpcloud.com/TMGTFSRealTimeWebService/'
STL = 'https://gtfs.metrostlouis.org/'
AGENCIES = {
    'stl': ('Metro Transit', STL+'google_transit.zip',
            STL+'StlRealTimeVehicles.pb', STL+'StlRealTimeTrips.pb'),
    'cmh': ('COTA', 'https://www.cota.com/data/cota.gtfs.zip', 'https://www.cota.com/data/', 'cota'),
    'cle': ('GCRTA', 'https://www.riderta.com/sites/default/files/gtfs/latest/google_transit.zip',
            'https://www.riderta.com/developers', 'cleveland'),
    'cvg': ('Cincinnati Metro', 'https://www.go-metro.com/wp-content/uploads/2024/12/google_transit-1.zip',
            CINCY+'vehicle/vehiclepositions.pb', CINCY+'tripupdate/tripupdates.pb'),
}
MODES = {'0':'train','1':'train','2':'train','3':'bus','11':'bus'}


def route_mode(value):
    try:
        code = int(value)
    except (ValueError,TypeError):
        return None
    if code in (0,1,2,5,7,12) or 100 <= code <= 117 or 400 <= code <= 405 or 500 <= code <= 600 or 900 <= code <= 906:
        return 'train'
    if code in (3,11,800) or 200 <= code <= 209 or 700 <= code <= 716:
        return 'bus'
    return None


def varint(blob, offset):
    value = 0
    for shift in range(0, 70, 7):
        if offset >= len(blob):
            break
        byte = blob[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise ValueError('Invalid GTFS Realtime integer')


def fields(blob):
    """Yield proto2 field numbers and values, preserving repeated fields."""
    offset = 0
    while offset < len(blob):
        tag, offset = varint(blob, offset)
        field, wire = tag >> 3, tag & 7
        if field == 0:
            raise ValueError('Invalid field')
        if wire == 0:
            value, offset = varint(blob, offset)
        else:
            if wire == 2:
                size, offset = varint(blob, offset)
            elif wire in (1, 5):
                size = 8 if wire == 1 else 4
            else:
                raise ValueError('Unsupported wire type')
            if size > len(blob) - offset:
                raise ValueError('Truncated field')
            value = blob[offset:offset + size]
            offset += size
        yield field, value


def repeated(blob, tag):
    return (value for number, value in fields(blob) if number == tag)


def string(record, tag):
    value = record.get(tag, b'')
    return value.decode('utf-8', 'replace') if isinstance(value, bytes) else ''


def trip_endpoints(rows, trips, stops):
    """GTFS stop_times can interleave trips and arrive out of sequence."""
    ends = {}
    for row in rows:
        trip, stop = row.get('trip_id'), row.get('stop_id')
        if trip not in trips:
            continue
        try:
            sequence = int(row['stop_sequence'])
        except (ValueError, KeyError, TypeError):
            continue
        if trip not in ends:
            ends[trip] = [sequence, stop, sequence, stop]
        pair = ends[trip]
        if sequence < pair[0]:
            pair[:2] = sequence, stop
        if sequence > pair[2]:
            pair[2:] = sequence, stop
    return {trip:(stops.get(first), stops.get(last)) for trip, (_,first,__,last) in ends.items()}


def schedule(area):
    raw = (national_bytes(area, 'static', 42_000_000, 12) if area in NATIONAL
           else fetch_bytes(AGENCIES[area][1], 42_000_000, 12))
    member = NATIONAL.get(area,{}).get('zipMember')
    if member:
        with zipfile.ZipFile(io.BytesIO(raw)) as outer:
            if outer.getinfo(member).file_size > 42_000_000:
                raise ValueError('Nested agency schedule too large')
            raw = outer.read(member)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def table(name, max_bytes=32_000_000):
            info = next((f for f in archive.infolist() if f.filename.rsplit('/',1)[-1].lower() == name+'.txt'
                         and not f.filename.startswith('__MACOSX/')), None)
            if info is None:
                raise KeyError(name)
            if info.file_size > max_bytes:
                raise ValueError('Schedule table too large')
            with archive.open(info) as stream:
                yield from csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig'))
        routes = {r['route_id']:(route_mode(r['route_type']), ' · '.join(dict.fromkeys(filter(None,
                  (r.get('route_short_name'), r.get('route_long_name')))))) for r in table('routes')}
        trips = {r['trip_id']:(r['route_id'], r.get('trip_headsign', '')) for r in table('trips')}
        stops = {r['stop_id']:r['stop_name'] for r in table('stops')}
        try:
            endpoints = trip_endpoints(table('stop_times', 256_000_000), trips, stops)
        except (KeyError, ValueError, csv.Error, zipfile.BadZipFile):
            endpoints = {}
    return routes, trips, stops, endpoints


def feed_urls(area):
    _, _, position, updates = AGENCIES[area]
    if updates.startswith('https://'):
        return position, updates
    # These agencies publish rotating public feed URLs on their developer pages.
    page = fetch_bytes(position, 1_500_000, 7).decode('utf-8', 'replace')
    matches = re.findall(r'href=["\'](https://api\.goswift\.ly/[^"\'<>\s]+)["\']', page)
    result = []
    for endpoint in ('gtfs-rt-vehicle-positions', 'gtfs-rt-trip-updates'):
        expected = '/real-time/' + updates + '/' + endpoint
        result.append(next((s.replace('&amp;', '&') for s in matches if urlsplit(s).path == expected), None))
    if not result[0]:
        raise ValueError('Agency has not published vehicle positions')
    return tuple(result)


def realtime(url):
    return fetch_bytes(url, 9_000_000, 8) if url else b''


def upcoming(blob, now):
    """Choose the earliest still-upcoming prediction for each published trip."""
    arrivals = {}
    header = dict(fields(next(repeated(blob, 1), b'')))
    for entity in repeated(blob, 2):
        update = dict(fields(entity)).get(3)
        if not update:
            continue
        data = dict(fields(update))
        stamp = data.get(4) or header.get(3)
        if not stamp or not -60 <= now - stamp <= 600:
            continue
        trip = string(dict(fields(data.get(1, b''))), 1)
        for stop in repeated(update, 2):
            row = dict(fields(stop))
            if row.get(5, 0) in (1, 2):  # skipped or no data
                continue
            event = dict(fields(row.get(2) or row.get(3) or b''))
            eta = event.get(2, 0)
            if now <= eta <= now + 4*3600 and trip and (trip not in arrivals or eta < arrivals[trip][0]):
                arrivals[trip] = (eta, string(row, 4))
    return arrivals


def positions(blob, area, reference, arrivals, single_mode=None):
    routes, trips, stops = reference[:3]
    endpoints = reference[3] if len(reference) > 3 else {}
    rows = []
    header = dict(fields(next(repeated(blob, 1), b'')))
    for entity in repeated(blob, 2):
        vehicle = dict(fields(entity)).get(4)
        if not vehicle:
            continue
        record = dict(fields(vehicle))
        fix = dict(fields(record.get(2, b'')))
        if not all(isinstance(fix.get(i), bytes) and len(fix[i]) == 4 for i in (1, 2)):
            continue
        lat, lon = (struct.unpack('<f', fix[i])[0] for i in (1, 2))
        desc = dict(fields(record.get(1, b'')))
        trip_id = string(desc, 1)
        national = area in NATIONAL
        identity = trip_id or (string(dict(fields(record.get(8,b''))), 1) if national else '')
        reported = record.get(5) or (header.get(3) if national else None)
        if not identity or desc.get(4) == 3 or not valid_point(lon, lat) or not reported:
            continue
        route_id, destination = trips.get(trip_id, (string(desc, 5), ''))
        mode, name = routes.get(route_id, ('bus' if area == 'cmh' else single_mode, ''))
        if not mode:
            continue
        eta, stop = arrivals.get(trip_id, (None, ''))
        current_stop = stops.get(string(record, 7))
        origin, terminal = endpoints.get(trip_id, (None, None))
        raw_bearing = fix.get(3)
        bearing = struct.unpack('<f', raw_bearing)[0] if isinstance(raw_bearing, bytes) and len(raw_bearing)==4 else None
        rows.append(dict(id=area+'-'+identity, mode=mode, name=name or ('Route '+route_id if route_id else mode.title()),
                         lat=round(lat, 5), lon=round(lon, 5), reported=reported,
                         origin=origin, destination=terminal or destination,
                         bearing=bearing if bearing is not None and 0 <= bearing <= 360 else None, stop=stops.get(stop) or ('' if eta else current_stop),
                         eta=eta))
        if national:
            rows[-1].update(tripId=trip_id, stopId=string(record,7), feedTime=not bool(record.get(5)))
    return rows


def metro_positions(area):
    # Keep the schedule and feed discovery caches independent of the live feed.
    def reference():
        try:
            return schedule(area)
        except (zipfile.BadZipFile, csv.Error) as error:
            raise ValueError('Unreadable agency schedule') from error
    schedule_entry = cached(('schedule', area), 43200, reference)
    urls = cached(('transit-urls', area), 86400, lambda: feed_urls(area))['data']
    if not urls:
        raise ValueError('Agency feed URLs unavailable')
    with ThreadPoolExecutor(max_workers=2) as pool:
        prediction = pool.submit(realtime, urls[1])
        blob = realtime(urls[0])
        try:
            arrivals = upcoming(prediction.result(), time.time())
        except (OSError, ValueError, TypeError):
            arrivals = {}
    return positions(blob, area, schedule_entry['data'] or ({}, {}, {}), arrivals)


def mbta_positions():
    data = fetch_json('https://api-v3.mbta.com/vehicles?include=route,trip,stop', limit=4_000_000, timeout=8)
    included = {(r['type'], r['id']):r['attributes'] for r in data['included']}
    rows = []
    for item in data['data']:
        attrs = item['attributes']
        def related(key):
            link = item['relationships'].get(key, {}).get('data') or {}
            return included.get((key, link.get('id')), {})
        route, trip, stop = related('route'), related('trip'), related('stop')
        mode = MODES.get(str(route.get('type')))
        if not mode or not trip or attrs.get('revenue') == 'NON_REVENUE' or not valid_point(attrs['longitude'], attrs['latitude']):
            continue
        key = item['relationships']['trip']['data']['id']
        rows.append(dict(id='bos-'+key, mode=mode, name=route.get('short_name') or route.get('long_name'),
                         lat=attrs['latitude'], lon=attrs['longitude'], timestamp=attrs.get('updated_at'),
                         bearing=attrs.get('bearing'), destination=trip.get('headsign'), stop=stop.get('name')))
    return rows

# Bulk map requests use the bundled route table. Schedule and arrival lookups are shared
# by selected trips. A pair of large agency schedules bounds the working set.
schedule_slots = threading.BoundedSemaphore(2)


@lru_cache(maxsize=2)
def national_schedule(area, half_day):
    with schedule_slots:
        return schedule(area)


def national_positions(area):
    source = NATIONAL[area]
    if source.get('format')=='etrans':
        data = json.loads(national_bytes(area, 'vehicles', 2_000_000, 8))
        if not data.get('success'):
            raise ValueError('Passenger tracker unavailable')
        rows = []
        for v in data['result']:
            trip = v.get('gtfsTripId')
            if not trip or route_mode(v.get('routeType'))!='bus' or not valid_point(v.get('longitude'),v.get('latitude')):
                continue
            # The Advance Transit rider API emits UTC ISO timestamps without a suffix.
            stamp = v.get('timeStamp') or ''
            if re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?',stamp):
                stamp += 'Z'
            rows.append(dict(id=area+'-'+str(trip), tripId=str(trip), mode='bus',
                name=v.get('routeShortName') or v.get('headsign') or source['name'],
                destination=v.get('headsign'), lat=v['latitude'], lon=v['longitude'],
                timestamp=stamp, bearing=v.get('bearing'), stopId=str(v.get('gtfsStopId') or '')))
        return rows
    raw = national_bytes(area, 'vehicles', 9_000_000, 9)
    header = dict(fields(next(repeated(raw, 1), b'')))
    if not string(header,1).startswith(('1','2')) or header.get(2,0) != 0:
        raise ValueError('Expected a full GTFS Realtime position feed')
    routes = source['routes']
    reference = (routes, {}, {})
    if not source.get('singleMode'):
        # A GTFS-RT trip can omit route_id when its trip_id is in the schedule.
        for entity in repeated(raw,2):
            vehicle = dict(fields(entity)).get(4)
            if not vehicle:
                continue
            desc = dict(fields(dict(fields(vehicle)).get(1,b'')))
            if string(desc,1) and string(desc,5) not in routes:
                try:
                    live_routes, trips, stops, ends = national_schedule(area, int(time.time())//43200)
                    reference = {**routes, **live_routes}, trips, stops, ends
                except (OSError, ValueError, KeyError, csv.Error, zipfile.BadZipFile):
                    pass
                break
    return positions(raw, area, reference, {}, source.get('singleMode'))


def national_detail(area, row):
    source = NATIONAL[area]
    result = {'source':source['name']}
    trip = row.get('tripId')
    if not trip:
        return result
    try:
        _, trips, stops, ends = national_schedule(area, int(time.time())//43200)
    except (OSError, ValueError, KeyError, csv.Error, zipfile.BadZipFile):
        trips, stops, ends = {}, {}, {}
    origin, terminal = ends.get(trip, (None,None))
    result.update(origin=origin, destination=terminal or trips.get(trip, ('',None))[1], stop=stops.get(row.get('stopId')))
    if source.get('updates'):
        def predictions():
            return upcoming(national_bytes(area, 'updates', 9_000_000, 7), time.time())
        predictions_by_trip = cached(('national-arrivals',area),45,predictions)['data'] or {}
        if trip in predictions_by_trip:
            eta, stop = predictions_by_trip[trip]
            result.update(eta=eta,stop=stops.get(stop) or result['stop'])
    return result
