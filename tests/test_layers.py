import json
import struct
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import conditions
import mobility
import routes
import transit


def varint(value):
    data = bytearray()
    while value >= 128:
        data.append(128 | (value & 127))
        value >>= 7
    data.append(value)
    return bytes(data)


def msg(tag, value):
    if isinstance(value, int):
        return varint(tag << 3) + varint(value)
    if isinstance(value, str):
        value = value.encode()
    return varint((tag << 3) | 2) + varint(len(value)) + value


class TransportTests(unittest.TestCase):
    def test_vehicle_report_joins_agency_schedule_and_next_stop(self):
        desc = msg(1, 'trip10') + msg(5, 'route2')
        coords = bytes([13]) + struct.pack('<f',39.1) + bytes([21]) + struct.pack('<f',-84.5)
        vehicle = msg(1,desc) + msg(2,coords) + msg(5,1000) + msg(7,'A')
        feed = msg(2,msg(4,vehicle))
        def update(stop, time, relationship=0):
            return msg(2, msg(2,msg(2,time)) + msg(4,stop) + msg(5,relationship))
        updates = msg(1,msg(3,1000)) + msg(2,msg(3,msg(1,desc) +
                  update('A',990) + update('B',1020,1) + update('C',1050) + update('D',1200)))
        reference = ({'route2':('bus','Route 2')},{'trip10':('route2','Central Station')},{'C':'Library'})
        row = transit.positions(feed,'cmh',reference,transit.upcoming(updates,1000))[0]
        self.assertEqual((row['destination'],row['stop'],row['eta'],row['reported']),
                         ('Central Station','Library',1050,1000))
        self.assertFalse(transit.upcoming(updates,1700))
        self.assertAlmostEqual(row['lat'],39.1,4)
        with self.assertRaises(ValueError):
            list(transit.fields(bytes([10,150,6,0])))

    def test_missing_schedule_does_not_guess_rail_or_destination(self):
        blob = msg(2,msg(4,msg(1,msg(1,'trip')+msg(5,'2')) +
                   msg(2,bytes([13])+struct.pack('<f',39.1)+bytes([21])+struct.pack('<f',-84.5))+msg(5,100)))
        self.assertEqual(transit.positions(blob,'cle',({}, {}, {}),{}),[])
        bus = transit.positions(blob,'cmh',({}, {}, {}),{})[0]
        self.assertEqual((bus['name'],bus['destination'],bus['eta']),('Route 2','',None))

    def test_aircraft_projection_retains_only_airline_service_fields(self):
        plane = dict(flight='UAL123 ',lat=39.5,lon=-94.1,alt_baro=30000,seen_pos=4,
                     r='registration',hex='airframe',squawk='0000')
        data = {'now':1800000000000,'ac':[plane,dict(plane,flight='N000AA'),dict(plane,dbFlags=1),
                                         dict(plane,emergency='general'),dict(plane,alt_baro='ground')]}
        with patch.object(mobility,'fetch_json',return_value=data),patch.object(mobility,'air_wait_until',0):
            rows = mobility.airline_positions('mci')
        self.assertEqual(len(rows),1)
        self.assertEqual(set(rows[0]),{'id','name','mode','lat','lon','reported'})
        self.assertEqual((rows[0]['id'],rows[0]['reported']),('UAL123',1799999996))

    def test_position_cache_expires_and_failed_refresh_keeps_original_times(self):
        row = dict(id='test',mode='train',name='Passenger train',reported=1000,lat=39,lon=-94)
        with patch.dict(mobility.cache,clear=True),patch.object(mobility,'load',side_effect=[[row],OSError(),OSError()]) as load:
            with patch.object(mobility.time,'time',return_value=1000):
                first = mobility.report('rail','')
                self.assertEqual(mobility.report('rail','')['items'],[row])
                self.assertEqual(load.call_count,1)
            with patch.object(mobility.time,'time',return_value=1062):
                cached = mobility.report('rail','')
                self.assertTrue(cached['stale'])
                self.assertEqual(cached['received'],first['received'])
                self.assertEqual(cached['items'][0]['reported'],1000)
            with patch.object(mobility.time,'time',return_value=2250):
                self.assertEqual(mobility.report('rail','')['items'],[])

    def test_flight_quota_and_inactive_flight(self):
        error = HTTPError('https://api.adsb.lol/',429,'quota',{'Retry-After':'7200'},None)
        with patch.object(mobility.time,'time',return_value=1800000000),patch.object(mobility,'air_wait_until',0),                 patch.object(mobility,'fetch_json',side_effect=error) as fetch:
            with self.assertRaises(HTTPError):mobility.airline_positions('stl')
            with self.assertRaises(ValueError):mobility.airline_positions('cmh')
            self.assertEqual(fetch.call_count,1)
            self.assertEqual(mobility.air_wait_until,1800007200)
        with patch.object(mobility,'report',return_value={'items':[]}),patch.object(mobility,'fetch_json') as fetch:
            with self.assertRaises(routes.InputError):mobility.airline_detail('stl','UAL123')
            fetch.assert_not_called()

    def test_published_flight_schedule_is_separate_from_reference_route(self):
        def uncached(key,ttl,get):
            return dict(data=get(),stale=False,checked='now')
        status = {'data':[{'flight':{'icao':'UAL123'},'departure':{'actual':'2026-12-07T12:00:00+00:00','iata':'STL'},
                  'arrival':{'estimated':'2026-12-07T15:15:00+00:00','scheduled':'2026-12-07T15:00:00+00:00','iata':'BOS'}}]}
        reference = {'response':{'flightroute':{'callsign_icao':'UAL123',
                     'origin':{'iata_code':'STL'},'destination':{'iata_code':'BOS'}}}}
        with patch.object(mobility,'report',return_value={'items':[{'id':'UAL123'}]}),patch.object(mobility,'cached',side_effect=uncached):
            with patch.dict('os.environ',{'AVIATIONSTACK_ACCESS_KEY':'test-fixture'}),                     patch.object(mobility,'fetch_json',return_value=status),                     patch.object(mobility.time,'time',return_value=mobility.stamp('2026-12-07T14:00:00Z')):
                detail=mobility.airline_detail('stl','UAL123')
                self.assertFalse(detail['reference'])
                self.assertEqual(detail['eta']-detail['scheduled'],900)
            with patch.dict('os.environ',{},clear=True),patch.object(mobility,'fetch_json',return_value=reference):
                detail=mobility.airline_detail('stl','UAL123')
                self.assertTrue(detail['reference'])
                self.assertNotIn('eta',detail)

    def test_invalid_source_and_area_rejected_before_network(self):
        with patch.object(mobility,'load') as load:
            for source,area in [('air',[]),('air','https://example.org'),('invalid','stl'),('transit','anc')]:
                with self.assertRaises(routes.InputError):mobility.report(source,area)
            load.assert_not_called()


class AddressAndInventoryTests(unittest.TestCase):
    def setUp(self):
        routes.online_place.cache_clear()

    def test_zip_and_local_city_alias_do_not_contact_external_geocoder(self):
        with patch.object(routes,'fetch_json',side_effect=AssertionError('unexpected geocoder')):
            self.assertEqual(routes.resolve('43215-1234')[0]['label'],'ZIP area 43215')
            self.assertEqual(routes.resolve('Saint Louis, Missouri, USA')[0]['label'],'St. Louis, MO')
            self.assertEqual(routes.resolve('39.96 -83.00')[0]['lon'],-83)

    def test_address_fallback_and_confirmation(self):
        candidate = dict(label='Example match',lat=40,lon=-83,confirm=True,source='Photon')
        with patch.object(routes,'census_address',return_value=[]),patch.object(routes,'osm_search',side_effect=TimeoutError()),                 patch.object(routes,'photon_search',return_value=[candidate]):
            result=routes.RoutePlanner({}).plan({'start':'123 Example Street, OH','end':'Columbus, OH'})
        self.assertEqual(result['choices']['start'],[candidate])
        self.assertNotIn('confirm',routes.resolve_input(candidate)[0])

    def test_lookup_miss_can_recover(self):
        with patch.object(routes,'census_address',side_effect=[[],[{'label':'Matched address'}]]),                 patch.object(routes,'osm_search',return_value=[]),patch.object(routes,'photon_search',return_value=[]):
            self.assertEqual(routes.resolve('123 Example, OH'),[])
            self.assertEqual(routes.resolve('123 Example, OH')[0]['label'],'Matched address')

    def test_sparse_region_does_not_present_unpublished_subset_as_zero(self):
        stats={'data_until':'2026-11-30','data':[{'type':'nodes','count':27}]}
        subset={'data_until':'2026-11-30','data':[]}
        with patch.object(conditions,'fetch_json',side_effect=[stats,subset]):
            self.assertEqual(conditions.flock_count('Alaska'),{'count':27,'asOf':'2026-11-30','readers':None})
        snapshot=json.loads((routes.ROOT/'data/flock-regions.json').read_bytes())
        areas=json.loads((routes.ROOT/'data/regions.json').read_bytes())
        self.assertEqual(set(snapshot),set(areas)|{''})
        self.assertTrue(all(isinstance(r['count'],int) and r['asOf'] for r in snapshot.values()))
