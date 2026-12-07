# Bundled map sources

The shipped atlas uses public-domain cartography. It is independent of the refreshing camera directory. Running CamGrid requires neither a tile-service key nor GIS tools.

| Input | Contents |
| --- | --- |
| U.S. Census Bureau TIGER/Line, 2026 | National primary roads at overview scales and state primary and secondary roads at closer scales. The build includes every available state and territory file. [National primary roads](https://www2.census.gov/geo/tiger/TIGER2026/PRIMARYROADS/) · [State primary and secondary roads](https://www2.census.gov/geo/tiger/TIGER2026/PRISECROADS/) |
| Natural Earth, 1:10m | Land 5.1.1, lakes 5.0.0, and populated places (simple) 5.1.2. [Natural Earth](https://www.naturalearthdata.com/) · [Public domain terms](https://www.naturalearthdata.com/about/terms-of-use/) |
| U.S. Census Bureau Gazetteer, 2024 | Place names and label positions from CamGrid's bundled place directory. [Gazetteer files](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html) |

## Rebuild

The release was built with GDAL 3.10.3. A maintainer can reproduce the atlas with Python, `ogr2ogr`, and the following input files.

| Input path | Source file |
| --- | --- |
| `land.zip` | [Natural Earth land](https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_land.zip) |
| `lakes.zip` | [Natural Earth lakes](https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_lakes.zip) |
| `places.zip` | [Natural Earth populated places](https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_populated_places_simple.zip) |
| `us-primary.zip` | [TIGER/Line national primary roads](https://www2.census.gov/geo/tiger/TIGER2026/PRIMARYROADS/tl_2026_us_primaryroads.zip) |
| `states/tl_2026_*_prisecroads.zip` | [TIGER/Line state road archives](https://www2.census.gov/geo/tiger/TIGER2026/PRISECROADS/) |

Run the build from the repository root. The published MBTiles file is replaced only after the new database passes its integrity check.

```sh
python3 tools/build_basemap.py /path/to/inputs
python3 -m unittest discover -s tests
```

The archive contains gzip-compressed Mapbox Vector Tiles at source zooms 0–6. The browser redraws the geometry at display zooms through 19. Land and roads are generalized, and zooming further cannot add streets absent from the source. The browser uses the bundled Protomaps Leaflet 5.1.0 distribution to style the data. Its license and dependency notices are in the `licenses` directory. [Protomaps Leaflet](https://github.com/protomaps/protomaps-leaflet)
