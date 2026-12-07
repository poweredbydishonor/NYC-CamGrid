import unittest
from unittest.mock import patch

from providers import camera_facing
from routes import InputError, road_leg
from transit import trip_endpoints


class CameraPathTests(unittest.TestCase):
    def test_leg_returns_road_geometry_distance_and_drive_time(self):
        shape = {'type':'LineString','coordinates':[[-83,40],[-83.1,40],[-83.1,40.1]]}
        data = {'geometry':shape, 'distance':23500, 'duration':1100}
        with patch('routes.road', return_value=data) as router:
            leg = road_leg({'start':{'lon':-83,'lat':40}, 'end':{'lon':-83.1,'lat':40.1}})
        router.assert_called_once_with((-83,40),(-83.1,40.1))
        self.assertEqual(leg, {'geometry':shape, 'meters':23500, 'seconds':1100})

    def test_invalid_or_colocated_stops_do_not_query_router(self):
        point = {'lat':40,'lon':-83}
        for bad in [point, {'lat':None,'lon':-83}, 'Columbus', {}]:
            with self.subTest(bad=bad), patch('routes.road') as router, self.assertRaises(InputError):
                road_leg({'start':point,'end':bad})
            router.assert_not_called()

    def test_camera_facing_requires_view_metadata(self):
        self.assertEqual(camera_facing({'name':'SR 20 west of US 101 - Looking East'}), 'East')
        self.assertEqual(camera_facing({'name':'Main St · NW','agency':'Ohio'}), 'Northwest')
        self.assertIsNone(camera_facing({'name':'North Main St at I-70 WB'}))

    def test_scheduled_terminals_follow_sequence_even_if_rows_interleave(self):
        rows = [{'trip_id':trip,'stop_id':stop,'stop_sequence':seq}
                for trip,stop,seq in [('a','dest','10'),('b','other','1'),('a','first','2'),('a','middle','3')]]
        ends = trip_endpoints(rows, {'a'}, {'first':'Library','middle':'Park','dest':'Station'})
        self.assertEqual(ends, {'a':('Library','Station')})
