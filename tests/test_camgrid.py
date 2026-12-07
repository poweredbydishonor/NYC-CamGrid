import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import catalog
from NYC_CamGrid import image_type, playlist
from providers import camera, clean_url, parse

class CatalogTests(unittest.TestCase):
    def test_all_jurisdictions_have_views_and_known_media_origins(self):
        rows = catalog.read_catalog()
        self.assertEqual(set(catalog.REGIONS), {r['state'] for r in rows.values()})
        for group in catalog.GROUPS:
            self.assertTrue(all(catalog.allowed(group, r) for r in catalog.read_group(group)))

    def test_nyc_pin_id_and_multiple_ohio_views(self):
        cid = '8a6bc417-4877-4ebe-8052-88c1b261baf1'
        c = camera('Central Park West','New York',40,-74,
                   'https://nyctmc.org/api/cameras/'+cid+'/image','image','New York')
        self.assertEqual(c['id'],cid)
        site = {'Location':'I-70','Latitude':40,'Longitude':-83,'Cameras':[
            {'Direction':side,'LargeURL':f'https://itscameras.dot.state.oh.us/{side}.jpg'}
            for side in ('east','west')]}
        rows = parse('ohgo',[site],catalog.REGIONS)
        self.assertEqual(len({r['id'] for r in rows}),2)

    def test_media_validation_and_playlist_resolution(self):
        self.assertFalse(clean_url('http://publisher.example/a'))
        self.assertFalse(clean_url('https://publisher.example:8443/a'))
        with self.assertRaises(ValueError):
            image_type(b'<html>feed offline</html>')
        cam = {'id':'abc','url':'https://publisher.example/live/main.m3u8'}
        result = playlist(b'#EXTM3U\nseg.ts\n',cam['url'],cam)
        self.assertIn(b'/part/abc/',result)
        with self.assertRaises(ValueError):
            playlist(b'#EXTM3U\nhttps://another.example/seg.ts\n',cam['url'],cam)

    def test_failed_update_retains_last_directory(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(catalog, 'DATA', Path(tmp)):
            f=Path(tmp)/'ohgo.json.gz'
            before=gzip.compress(json.dumps([{'id':'existing'}]).encode())
            f.write_bytes(before)
            with patch.object(catalog, 'build_opener', side_effect=OSError('network unavailable')):
                group, size, error=catalog.refresh('ohgo')
            self.assertEqual((group,size),('ohgo',0))
            self.assertTrue(error)
            self.assertEqual(f.read_bytes(),before)
