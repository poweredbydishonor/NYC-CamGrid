"""Read public agency GTFS schedules and GTFS Realtime positions and arrivals."""
import csv
import io
import re
import struct
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from conditions import cached
from routes import fetch_bytes, fetch_json, valid_point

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
    url = AGENCIES[area][1]
    raw = fetch_bytes(url, 42_000_000, 12)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def table(name, max_bytes=32_000_000):
            info = archive.getinfo(name + '.txt')
            if info.file_size > max_bytes:
                raise ValueError('Schedule table too large')
            with archive.open(info) as stream:
                yield from csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig'))
        routes = {r['route_id']:(MODES.get(r['route_type']), ' · '.join(dict.fromkeys(filter(None,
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


def positions(blob, area, reference, arrivals):
    routes, trips, stops = reference[:3]
    endpoints = reference[3] if len(reference) > 3 else {}
    rows = []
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
        if not trip_id or desc.get(4) == 3 or not valid_point(lon, lat) or not record.get(5):
            continue
        route_id, destination = trips.get(trip_id, (string(desc, 5), ''))
        mode, name = routes.get(route_id, ('bus' if area == 'cmh' else None, ''))
        if not mode:
            continue
        eta, stop = arrivals.get(trip_id, (None, ''))
        current_stop = stops.get(string(record, 7))
        origin, terminal = endpoints.get(trip_id, (None, None))
        raw_bearing = fix.get(3)
        bearing = struct.unpack('<f', raw_bearing)[0] if isinstance(raw_bearing, bytes) and len(raw_bearing)==4 else None
        rows.append(dict(id=area+'-'+trip_id, mode=mode, name=name or 'Route '+route_id,
                         lat=round(lat, 5), lon=round(lon, 5), reported=record[5],
                         origin=origin, destination=terminal or destination,
                         bearing=bearing if bearing is not None and 0 <= bearing <= 360 else None, stop=stops.get(stop) or ('' if eta else current_stop),
                         eta=eta))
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
