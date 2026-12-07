"""Build CamGrid's bundled MBTiles file from public-domain cartography (maintainers only).

Requires GDAL 3.x with the MVT/MBTiles drivers. See README for the input layout.
The viewer itself only needs Python's standard library.
"""
import argparse
import gzip
import json
import os
import sqlite3
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def ogr(*args):
    subprocess.run(['ogr2ogr', *map(str, args)], check=True,
                   env=dict(os.environ, GDAL_NUM_THREADS='2'))

def archive(path):
    return '/vsizip/' + str(path.resolve())

def build(inputs, output, temp):
    gpkg = temp / 'source.gpkg'
    def layer(name, source, *options, append=False):
        if append:
            # With -append GDAL maps matching destination columns by name.
            args = ['-update','-append']
            if '-select' in options:
                pos=options.index('-select')
                options=options[:pos]+options[pos+2:]
        else:
            args = ['-update'] if gpkg.exists() else []
            args.extend(['-lco','SPATIAL_INDEX=NO'])
        ogr('-f','GPKG',*args,gpkg,source,'-nln',name,*options)

    layer('land', archive(inputs/'land.zip'), '-select', 'scalerank',
          '-clipsrc','-180','-84','180','84', '-simplify','.008', '-nlt','PROMOTE_TO_MULTI')
    layer('lakes', archive(inputs/'lakes.zip'), '-select','scalerank','-simplify','.005','-nlt','PROMOTE_TO_MULTI')
    layer('cities', archive(inputs/'places.zip'), '-select','name,min_zoom,pop_max')
    gazetteer = temp / 'towns.geojsonl'
    with gzip.open(ROOT/'data/places.json.gz','rt',encoding='utf-8') as src, gazetteer.open('w',encoding='utf-8') as dest:
        for name,_,lat,lon in json.load(src):
            feature = dict(type='Feature',properties={'name':name},
                           geometry=dict(type='Point',coordinates=[lon,lat]))
            dest.write(json.dumps(feature)+'\n')
    layer('towns',gazetteer)

    state_files=sorted((inputs/'states').glob('tl_2026_*_prisecroads.zip'))
    # Check all 50 states, D.C. and Puerto Rico before replacing the atlas.
    codes={f.name.split('_')[2] for f in state_files}
    required=set('01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56 72'.split())
    if not required.issubset(codes):
        raise ValueError('Missing state road archives: '+', '.join(sorted(required-codes)))
    for i,path in enumerate(state_files):
        layer('roads',archive(path),'-select','FULLNAME,MTFCC','-simplify','.00035',
              '-nlt','MULTILINESTRING','-t_srs','EPSG:4326',append=i>0)
    # Keep the overview lightweight. Detailed local roads are read from the level-6 tiles.
    layer('arteries',archive(inputs/'us-primary.zip'),'-select','FULLNAME',
          '-simplify','.009','-nlt','MULTILINESTRING','-t_srs','EPSG:4326')

    target=temp/'us-roads.mbtiles'
    config={'arteries':{'minzoom':2,'maxzoom':5},'roads':{'minzoom':6,'maxzoom':6},
            'towns':{'minzoom':6,'maxzoom':6}}
    ogr('-f','MBTiles',target,gpkg,'-dsco','MINZOOM=0','-dsco','MAXZOOM=6',
        '-dsco','EXTENT=65536','-dsco','SIMPLIFICATION=4',
        '-dsco','SIMPLIFICATION_MAX_ZOOM=1','-dsco','MAX_SIZE=1800000',
        '-dsco','NAME=CamGrid bundled map','-dsco','CONF='+json.dumps(config))
    with sqlite3.connect(target) as db:
        if db.execute('PRAGMA quick_check').fetchone()!=('ok',):
            raise ValueError('Invalid tile database')
    output.parent.mkdir(parents=True,exist_ok=True)
    target.replace(output)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('inputs',type=Path)
    cli.add_argument('--output',type=Path,default=ROOT/'data/us-roads.mbtiles')
    args=cli.parse_args()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        build(args.inputs,args.output,Path(tmp))
