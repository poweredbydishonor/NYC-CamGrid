import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import catalog
import public_cctv as cctv


class PublicCameraTests(unittest.TestCase):
    def test_austin_keeps_operating_located_public_feeds(self):
        first = dict(camera_id='12',location_name='Main Street',camera_status='TURNED_ON',
                     location={'type':'Point','coordinates':[-97.7401213,30.26834]},
                     screenshot_address='https://cctv.austinmobility.io/image/12.jpg')
        rows = [first, dict(first,camera_status='REMOVED'), dict(first,location=None),
                dict(first,screenshot_address=''),dict(first,location={'type':'Point','coordinates':[0,0]})]
        with patch.object(cctv,'fetch_json',return_value=rows):
            result = cctv.austin_cameras()
        self.assertEqual(len(result),1)
        self.assertEqual((result[0]['lon'],result[0]['lat']),tuple(first['location']['coordinates']))
        self.assertEqual(result[0]['kind'],'image')

    def test_seattle_uses_individual_gis_location_and_published_player(self):
        response = {'features':[{'geometry':{'type':'Point','coordinates':[-122.35,47.62]},
                                 'properties':{'UNITID':'CMR-11'}}]}
        camera = {'Id':'CMR-11','ImageUrl':'Broad St.jpg','Description':'Broad St','Type':'sdot'}
        sites = {'Features':[{'PointCoordinate':[47.6,-122.3],
                              'Cameras':[camera,dict(camera,Id='unmapped')]}]}
        player = 'https://example.streamlock.net/live/{stream}/playlist.m3u8'
        with patch.object(cctv,'fetch_json',side_effect=[response,sites,player]):
            views = cctv.seattle_cameras()
        self.assertEqual(len(views),1)
        self.assertEqual((views[0]['lat'],views[0]['lon']),(47.62,-122.35))
        self.assertEqual(views[0]['url'],player.replace('{stream}','Broad%20St.stream'))
        self.assertTrue(views[0]['still'].endswith('Broad%20St.jpg'))

    def test_park_pages_are_paginated_and_deduplicated_by_publisher_id(self):
        row=dict(id='nps-1',title='Park webcam',longitude=-110.83,latitude=44.46,status='Active',
                 url='https://www.nps.gov/media/webcam/view.htm?id=1',relatedParks=[])
        a=[dict(row,url='https://www.nps.gov/subjects/air/webcams.htm?site=one'),dict(row,latitude=None)]
        # The park's claimed state must agree with a point on land, even in overlapping state bounding boxes.
        b=[row,dict(row,status='Inactive'),dict(row,id='outside',longitude=0,latitude=20),
           dict(row,id='wrong-state',longitude=-119.81,latitude=39.53,relatedParks=[{'states':'CA'}])]
        with patch.object(cctv,'fetch_json',side_effect=[{'data':a,'total':6},{'data':b,'total':6}]) as fetch:
            result=cctv.park_cameras()
        self.assertEqual(len(result),1)
        self.assertEqual((result[0]['state'],result[0]['publisher']),('Wyoming',row['url']))
        self.assertIn('start=2',fetch.call_args.args[0])

    def test_shared_feed_retains_bookmark_and_appears_once(self):
        url='https://cctv.austinmobility.io/image/123.jpg'
        traffic={'saved-id':dict(id='saved-id',name='Road camera',url=url,lat=30.2,lon=-97.7,kind='image')}
        row=cctv.mapped_camera('Main St','Texas',(-97.71,30.21),url,'image',cctv.AUSTIN,'new-id',
                               'https://data.austintexas.gov/d/b4k4-adkb')
        cctv.merge(traffic,[row])
        self.assertEqual(list(traffic),['saved-id'])
        self.assertFalse(traffic['saved-id'].get('cctvOnly'))
        self.assertEqual(traffic['saved-id']['publicCctv'],cctv.AUSTIN)

    def test_resolve_only_explicit_park_webcam_media(self):
        page='https://www.nps.gov/media/webcam/view.htm?id=1'
        def parse(html):
            parser=cctv.ParkPlayer(page)
            parser.feed('<img src="/thumbnail.jpg"><div class="Multimedia__WebcamContainer">'+html+'</div>')
            return parser.result
        self.assertEqual(parse('<img id="webcamRefreshImage" src="/webcams/now.jpg">'),
                         {'kind':'image','url':'https://www.nps.gov/webcams/now.jpg'})
        self.assertEqual(parse('<div><iframe src="https://www.youtube.com/embed/Abcd-EFG123"></iframe></div>'),
                         {'kind':'embed','videoId':'Abcd-EFG123'})
        self.assertEqual(parse('<img src="/poster.jpg"><script src="/player.js"></script>'),{'kind':'link'})
        self.assertEqual(parse('<img id="webcamRefreshImage" src="/webcams/inactive_webcam.png">'),{'kind':'offline'})

    def test_unavailable_directory_keeps_last_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            catalog.write_group(target,'cctv-parks',[{'id':'old'}])
            file=target/'cctv-parks.json.gz'
            old=file.read_bytes()
            with patch.dict(cctv.LOADERS,{'cctv-parks':lambda:[]}):
                _,n,error=catalog.refresh_public_cctv('cctv-parks',target)
            self.assertEqual(n,0)
            self.assertTrue(error)
            self.assertEqual(file.read_bytes(),old)
