import gzip
import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from NYC_CamGrid import Handler

class BasemapTests(unittest.TestCase):
    def request(self, path):
        handler=SimpleNamespace(path=path,headers={'Host':'localhost:8777'},
            server=SimpleNamespace(viewer_hosts={'localhost:8777'}),send=Mock())
        with patch('NYC_CamGrid.media_fetch',side_effect=AssertionError('unexpected online tile request')):
            Handler.route(handler)
        return handler.send.call_args

    def test_roads_and_names_load_from_the_atlas(self):
        for lat,lon in [(39.96,-83.00),(39.10,-94.58),(61.21,-149.89),
                        (21.31,-157.86),(18.45,-66.06),(38.45188,-115.01271)]:
            with self.subTest(lat=lat,lon=lon):
                x=math.floor((lon+180)/360*64)
                y=math.floor((1-math.asinh(math.tan(math.radians(lat)))/math.pi)*32)
                reply=self.request(f'/basemap/us-2026-1/6/{x}/{y}.pbf')
                status,body,mime,headers=reply.args
                self.assertEqual((status,mime),(200,'application/vnd.mapbox-vector-tile'))
                self.assertEqual(headers['Content-Encoding'],'gzip')
                decoded=gzip.decompress(body)
                self.assertIn(b'roads',decoded)
                self.assertIn(b'FULLNAME',decoded)

    def test_unmapped_ocean_is_a_successful_empty_tile(self):
        with patch('NYC_CamGrid.bundled_tile',return_value=None):
            reply=self.request('/basemap/us-2026-1/6/4/30.pbf')
            self.assertEqual(reply.args,(200,b'','application/vnd.mapbox-vector-tile',None))

    def test_reject_invalid_zoom_and_coordinates(self):
        for path in ('7/0/0','4/16/0','0/0/1','6/-1/0','6/0/999999'):
            with self.subTest(path=path),patch('NYC_CamGrid.bundled_tile') as storage:
                self.assertEqual(self.request('/basemap/us-2026-1/'+path+'.pbf').args[0],404)
                storage.assert_not_called()
