import copy
import unittest
from unittest.mock import patch

import conditions
import playback
from NYC_CamGrid import frame_info, hosts_for, viewer_hosts
from routes import InputError, MILE, PointIndex, resolve_input, RoutePlanner

class RouteTests(unittest.TestCase):
    def test_order_offset_and_return_direction(self):
        index=PointIndex([('a',-84.8,40),('b',-84.2,40.002),('far',-84.5,40.2),
                          ('unknown',None,None)])
        line=[[-85,40],[-84,40]]
        rows=index.along(line,MILE,88000)
        self.assertEqual([r['id'] for r in rows],['a','b'])
        self.assertAlmostEqual(rows[0]['mile'],.2*88000/MILE,places=2)
        self.assertEqual([r['id'] for r in index.along(line[::-1],MILE,88000)],['b','a'])
        self.assertGreater(rows[1]['offset'],0)

    def test_local_city_disambiguation_and_same_endpoint(self):
        self.assertGreater(len(resolve_input('Springfield')),1)
        self.assertEqual(resolve_input('Columbus, Ohio')[0]['label'],'Columbus, OH')
        with self.assertRaises(InputError):resolve_input('999, 999')
        with self.assertRaises(InputError):RoutePlanner({}).plan({'start':'Columbus, OH','end':'Columbus, OH'})

    def test_public_511_formats_and_pin_migration(self):
        site={'visible':True,'id':1,'roadway':'US 50','location':'Intersection',
              'latLng':{'geography':{'wellKnownText':'POINT (-115 38)'}},
              'images':[{'id':702,'imageUrl':'/map/Cctv/702','videoUrl':'https://d3wse1.its.nv.gov/v/playlist.m3u8',
                         'isVideoAuthRequired':False}]}
        row=playback.map_views('nv',[site])[0]
        self.assertEqual(row['kind'],'hls')
        old={'old':{'id':'old','lat':38.,'lon':-115.,'name':'Nevada Camera 12','state':'Nevada',
                    'agency':'Nevada','url':'https://nvroads.com/map/Cctv/12'}}
        playback.merge_map(old,'nv',[copy.deepcopy(row)])
        self.assertEqual(old['old']['previousName'],'Nevada Camera 12')
        self.assertEqual(old['old']['still'],'https://www.nvroads.com/map/Cctv/702')
        site['images'][0]['isVideoAuthRequired']=True
        self.assertEqual(playback.map_views('nv',[site])[0]['kind'],'image')
        self.assertIn('www.nvroads.com',hosts_for({'url':'https://nvroads.com/map/Cctv/12'}))

    def test_codespaces_host_is_specific_to_instance_and_port(self):
        with patch.dict('os.environ',{'CODESPACES':'true','CODESPACE_NAME':'test-box',
                                      'GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN':'app.github.dev'},clear=True):
            self.assertIn('test-box-8777.app.github.dev',viewer_hosts(8777))
            self.assertNotIn('other-8777.app.github.dev',viewer_hosts(8777))
            self.assertNotIn('test-box-8778.app.github.dev',viewer_hosts(8777))

    def test_cached_failure_keeps_data_and_its_original_timestamp(self):
        key=('test','stale')
        with patch.object(conditions,'now',side_effect=['first','second']):
            first=conditions.cached(key,0,lambda:[7])
            def fail():raise TimeoutError()
            second=conditions.cached(key,0,fail)
        self.assertEqual(first['received'],second['received'])
        self.assertEqual(second['checked'],'second');self.assertTrue(second['stale'])
        self.assertEqual(second['data'],[7])

    def test_offline_image_does_not_mark_feed_working(self):
        import hashlib
        body=b'\x89PNG\r\n\x1a\nplaceholder'
        with patch('NYC_CamGrid.OFFLINE_IMAGES',{hashlib.sha256(body).hexdigest()}):
            with self.assertRaisesRegex(ValueError,'offline'):frame_info(body)

    def test_caltrans_preserves_same_camera_alternate(self):
        view={'location':{'locationName':'Riego','latitude':'38.75','longitude':'-121.54'},
              'imageData':{'streamingVideoURL':'https://wzmedia.dot.ca.gov/d3/playlist.m3u8',
                           'static':{'currentImageURL':'https://cwwp2.dot.ca.gov/data/d3/image.jpg'}}}
        row=playback.pairs('cal3',{'data':[{'cctv':view}]})[0]
        self.assertEqual(row['kind'],'hls')
        self.assertEqual(row['still'],view['imageData']['static']['currentImageURL'])
