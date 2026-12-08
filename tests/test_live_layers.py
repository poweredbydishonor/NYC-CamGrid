import gzip
import io
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mobility
import playback
import transit
from providers import clean_url
from routes import InputError
from test_layers import msg


class FloridaPlaybackTests(unittest.TestCase):
    def setUp(self):
        self.stream = 'https://dis-se25.divas.cloud:8200/chan-135_h/index.m3u8'
        self.site = dict(id=71, visible=True, location='Example Ave', direction='Northbound',
                         latLng={'geography': {'wellKnownText': 'POINT (-82 28)'}})

    def views(self, **params):
        view = dict(id=1234, imageUrl='/map/Cctv/1234', videoUrl=self.stream)
        return playback.map_views('fl', [dict(self.site, images=[dict(view, **params)])])

    def test_all_florida_formats_open_the_official_player(self):
        for auth in (True, False, None):
            cars = {}
            playback.merge_map(cars, 'fl', self.views(isVideoAuthRequired=auth, azimuth=0))
            row, = cars.values()
            self.assertEqual(row['publisher'], 'https://fl511.com/map#camera-71')
            self.assertTrue(row['fl511Map'])
            self.assertTrue(row['publisherVideo'])
            self.assertEqual((row['kind'], row['url']), ('link', row['publisher']))
            self.assertEqual((row['facing'], row['roadDirection']), ('0°', 'northbound'))
            self.assertNotIn('still', row)
        cars = {}
        playback.merge_map(cars, 'fl', self.views(videoDisabled=True))
        row, = cars.values()
        self.assertTrue(row['fl511Map'])
        self.assertNotIn('publisherVideo', row)
        self.assertNotIn('facing', row)

    def test_previously_bundled_hls_and_snapshot_preserve_pinned_view_id(self):
        view, = self.views(isVideoAuthRequired=False)
        still = 'https://fl511.com/map/Cctv/1234'
        for old_format in (dict(kind='hls', url=self.stream, still=still), dict(kind='image', url=still)):
            preexisting = dict(view, url=still, kind='image', id='pinned-id')
            cameras = {'pinned-id':preexisting}
            playback.merge_map(cameras, 'fl', [dict(view, **old_format)])
            row, = cameras.values()
            self.assertEqual(row['id'], 'pinned-id')
            self.assertEqual(row['kind'], 'link')
            self.assertEqual(row['url'], 'https://fl511.com/map#camera-71')
            self.assertNotIn('still', row)
        self.assertEqual(clean_url(self.stream), '')

    def test_old_cache_cannot_hide_the_publisher_viewer(self):
        with tempfile.TemporaryDirectory() as temp:
            bundled = Path(temp) / 'bundle'
            cache = Path(temp) / 'local'
            bundled.mkdir()
            cache.mkdir()
            current = self.views(isVideoAuthRequired=True)
            playback.save(bundled, 'fl', current)
            older = [{k:v for k,v in current[0].items() if k not in ('publisher', 'publisherVideo')}]
            playback.save(cache, 'fl', older)
            cameras = {}
            playback.apply(cameras, bundled, cache)
            row, = cameras.values()
            self.assertTrue(row['publisherVideo'] and row['fl511Map'])
            self.assertEqual(row['kind'], 'link')


class NationalTransitTests(unittest.TestCase):
    def test_registry_covers_all_states_and_keeps_secrets_on_the_server(self):
        expected = set('AK AL AR AZ CA CO CT DE FL GA HI IA ID IL IN KS KY LA MA MD ME MI MN MO MS MT NC ND NE NH NJ NM NV NY OH OK OR PA RI SC SD TN TX UT VA VT WA WI WV WY DC'.split())
        self.assertEqual({r['state'] for r in transit.NATIONAL.values()}, expected)
        area = 'gtfs-f-rtcsnv-rt'
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(mobility.area_directory()[area]['keyReady'])
        with patch.dict(os.environ, SWIFTLY_API_KEY='test-only-credential'):
            listing = mobility.area_directory()
            self.assertTrue(listing[area]['keyReady'])
            self.assertNotIn('test-only-credential', json.dumps(listing))
            self.assertNotIn('vehicles', listing[area])

    def test_key_goes_only_to_its_provider_and_expanded_feed_is_bounded(self):
        area = 'gtfs-f-rtcsnv-rt'
        source = dict(transit.NATIONAL[area], static='https://agency.example.org/routes.zip')
        with patch.dict(transit.NATIONAL, {area:source}), patch('transit.build_opener') as make:
            opener = make.return_value
            def read(field, limit):
                opener.open.return_value = io.BytesIO(gzip.compress(b'feed'*25))
                return transit.national_bytes(area, field, limit, 5)
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaisesRegex(ValueError, 'SWIFTLY_API_KEY'):
                    read('vehicles', 100)
                opener.open.assert_not_called()
            with patch.dict(os.environ, SWIFTLY_API_KEY='test-only'):
                self.assertEqual(read('vehicles', 100), b'feed'*25)
                self.assertEqual(opener.open.call_args[0][0].get_header('Authorization'), 'test-only')
                self.assertEqual(read('static', 100), b'feed'*25)
                self.assertIsNone(opener.open.call_args[0][0].get_header('Authorization'))
                with self.assertRaisesRegex(ValueError, 'too large'):
                    read('vehicles', 60)

    def test_positions_require_a_real_fix_and_distinguish_feed_and_vehicle_times(self):
        area = 'gtfs-septa-rail'
        coords = bytes([13]) + struct.pack('<f', 39.9) + bytes([21]) + struct.pack('<f', -75.2)
        def vehicle(name, extra=b'', cancelled=False):
            trip = msg(1, name) + msg(5, 'route') + (msg(4, 3) if cancelled else b'')
            return msg(2, msg(4, msg(1, trip) + msg(2, coords) + extra))
        blob = (msg(1, msg(1, '2.0') + msg(3, 1000)) + vehicle('live', msg(5, 995)) +
                vehicle('feed-time') + vehicle('old', msg(5, 200)) + vehicle('cancelled', cancelled=True) +
                msg(2, msg(4, msg(1, msg(1, 'no-position')))))
        with patch('transit.national_bytes', return_value=blob), patch.dict(transit.NATIONAL, {area:dict(routes={'route':['train','Rail']}, singleMode='train')}), patch.object(mobility.time,'time',return_value=1000), patch.dict(mobility.cache, clear=True):
            result = mobility.report('transit', area)
            self.assertEqual([(r['tripId'],r['reported'],r['feedTime']) for r in result['items']],
                             [('live',995,False),('feed-time',1000,True)])
            with self.assertRaises(InputError):
                mobility.service_detail(area, 'train', area+'-old')

    def test_advance_transit_shows_scheduled_buses_with_utc_report_times(self):
        bus = dict(gtfsTripId='blue', routeType=3, latitude=43.6, longitude=-72.3,
                   timeStamp='2026-12-07T23:40:00', headsign='White River Junction')
        data = dict(success=True, result=[bus,dict(bus,gtfsTripId=None),dict(bus,routeType=4)])
        with patch('transit.national_bytes', return_value=json.dumps(data).encode()):
            row, = transit.national_positions('advance-transit')
            self.assertEqual((row['destination'],row['timestamp']), ('White River Junction','2026-12-07T23:40:00Z'))
