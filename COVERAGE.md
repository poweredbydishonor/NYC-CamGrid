# Coverage and sources

The bundled index contains 40,242 public traffic-camera views. The totals below use camera location when coordinates are available. A site can publish multiple directions. Matching MoDOT and Kansas City Scout video and snapshot formats are combined when their device IDs agree.

An image or HLS playlist was requested through the local viewer for a sample in each jurisdiction on December 7, 2026. A successful media response verifies the sampled endpoint at the time of the check. The other entries may be offline, stale, or return publisher maintenance images. Missouri video and Missouri and Ohio snapshots were also tested in a browser.

| Jurisdiction | Listed views | Sample media check |
| --- | ---: | --- |
| [Alabama](https://algotraffic.com/) | 623 | HLS playlist received |
| [Alaska](https://511.alaska.gov/) | 223 | Image received |
| [Arizona](https://az511.gov/) | 743 | Image received |
| [Arkansas](https://www.idrivearkansas.com/) | 24 | HLS playlist received |
| [California](https://quickmap.dot.ca.gov/) | 3,074 | HLS playlist received |
| [Colorado](https://www.cotrip.org/) | 1,010 | Image received |
| [Connecticut](https://www.ctroads.org/map) | 347 | Image received |
| [Delaware](https://tmc.deldot.gov/datamap/) | 320 | HLS playlist received |
| [District of Columbia](https://www.trafficview.org/live_traffic/) | 133 | Publisher unavailable |
| [Florida](https://fl511.com/) | 4,884 | Image received |
| [Georgia](https://511ga.org/) | 840 | Image received |
| [Hawaii](https://goakamai.org/cameras/) | 467 | Image received |
| [Idaho](https://511.idaho.gov/) | 437 | Image received |
| [Illinois](https://idot.illinois.gov/travel-and-maps.html) | 325 | Image received |
| [Indiana](https://511in.org/) | 566 | Image received |
| [Iowa](https://iowadot.gov/travel-tools/iowa-511/511-data-feeds) | 1,112 | Image received |
| [Kansas](https://www.kandrive.gov/) | 409 | Image received |
| [Kentucky](https://goky.ky.gov/) | 246 | Image received |
| [Louisiana](https://www.511la.org/) | 330 | Image received |
| [Maine](https://www.newengland511.org/region/Maine) | 144 | Image received |
| [Maryland](https://chart.maryland.gov/DataFeeds/GetDataFeeds) | 511 | HLS playlist received |
| [Massachusetts](https://www.mass511.com/) | 313 | Image received |
| [Michigan](https://mdotjboss.state.mi.us/MiDrive/map) | 766 | Image received |
| [Minnesota](https://511mn.org/) | 1,681 | Image received |
| [Mississippi](https://www.mdottraffic.com/default.aspx?fullsite=1) | 154 | Image received |
| [Missouri](https://traveler.modot.org/map/) | 494 | Snapshot displayed and video played |
| [Montana](https://www.511mt.net/) | 23 | Image received |
| [Nebraska](https://www.511.nebraska.gov/) | 344 | Image received |
| [Nevada](https://www.nvroads.com/) | 657 | Image received |
| [New Hampshire](https://www.newengland511.org/) | 172 | Image received |
| [New Jersey](https://www.njta.gov/travel-resources/camera-list/) | 129 | HLS playlist received |
| [New Mexico](https://nmroads.com/) | 174 | Image received |
| [New York](https://511ny.org/) | 2,900 | HLS playlist received |
| [North Carolina](https://drivenc.gov/) | 1,107 | Image received |
| [North Dakota](https://travel.dot.nd.gov/) | 192 | Image received |
| [Ohio](https://www.ohgo.com/) | 1,172 | Snapshot displayed |
| [Oklahoma](https://oktraffic.org/) | 898 | HLS playlist received |
| [Oregon](https://www.tripcheck.com/) | 1,146 | Image received |
| [Pennsylvania](https://www.511pa.com/) | 1,501 | Image received |
| [Puerto Rico](https://its.act.pr.gov/) | 19 | Image received |
| [Rhode Island](https://www.dot.ri.gov/travel/) | 139 | Image received |
| [South Carolina](https://www.511sc.org/) | 729 | HLS playlist received |
| [South Dakota](https://www.sd511.org/) | 186 | Image received |
| [Tennessee](https://smartway.tn.gov/) | 623 | HLS playlist received |
| [Texas](https://drivetexas.org/) | 1,487 | Image received |
| [Utah](https://udottraffic.utah.gov/) | 2,054 | Image received |
| [Vermont](https://www.newengland511.org/region/Vermont) | 89 | Image received |
| [Virginia](https://511.vdot.virginia.gov/) | 1,671 | Image received |
| [Washington](https://wsdot.com/travel/real-time/traffic-map) | 1,298 | Image received |
| [West Virginia](https://www.wv511.org/) | 127 | HLS playlist received |
| [Wisconsin](https://511wi.gov/) | 454 | Image received |
| [Wyoming](https://www.wyoroad.info/pls/Browse/WRR.Cameras) | 775 | Image received |

## Where the catalog comes from

- Nationwide DOT records are drawn from StormScope’s traffic-camera data. Its July 12, 2026 index is the baseline for this release. The catalog updater can fetch newer eligible records from that project. Third-party library licenses and data compilation notices are in the licenses directory. [StormScope data at the bundled revision](https://github.com/SysAdminDoc/StormScope/tree/4abfce4a685f8bbfca7b25719485edb4c7b02f16/data)
- Missouri includes the MoDOT Traveler Information Map’s statewide video and still-image catalogs, plus Kansas City Scout views. Ohio includes the camera directions in OHGO’s published camera directory. Older publicly listed Missouri and Ohio endpoints were included as supplements only when a media request succeeded and the view was absent from the current catalog matching checks. [MoDOT](https://traveler.modot.org/map/) · [Kansas City Scout](https://www.kcscout.net/) · [OHGO](https://www.ohgo.com/)
- Statewide supplements include NYSDOT 511, Mass511, ALGO Traffic, and WYDOT. Wyoming’s public statewide table lists named road views and mileposts. Views in that table without coordinates can be opened from search and the paged directory. [511NY](https://511ny.org/) · [Mass511](https://www.mass511.com/) · [ALGO Traffic](https://algotraffic.com/) · [WYDOT statewide camera table](https://www.wyoroad.info/pls/Browse/WRR.Cameras)
- Regional supplements include Honolulu and GoAkamai views from OpenTrafficCamMap and the Hawaii Traffic Cameras GIS layer, and Houston TranStar images listed in the Texas Traffic Cameras GIS layer. D.C. listings use the public MATOC TrafficView map. [OpenTrafficCamMap](https://github.com/AidanWelch/OpenTrafficCamMap) · [Hawaii layer](https://services.arcgis.com/6I1ysurtNWNxkuwd/arcgis/rest/services/HawaiiTrafficCameras/FeatureServer) · [Texas layer](https://services7.arcgis.com/bF49JeI2xZRhCsD9/arcgis/rest/services/TxDoT_Cameras/FeatureServer) · [MATOC TrafficView](https://www.trafficview.org/live_traffic/)
- Arkansas entries include public cameras in the Memphis border region. The state selector also links to IDrive Arkansas, courtesy of the Arkansas Department of Transportation. Its acceptable-use policy restricts redistribution of the statewide system. [IDrive Arkansas policy](https://site.idrivearkansas.com/index.php/policies/acceptable-use)
- OKTraffic covers Oklahoma. The official directory supplied working streams after older listings stopped responding. D.C. sample snapshots timed out. Both areas have publisher links in the app. Other territory-wide traffic networks were not verified for this release. [OKTraffic](https://oktraffic.org/) · [TrafficView](https://www.trafficview.org/live_traffic/)
- Geographic assignments for the bundled data and the offline state outlines use U.S. Census cartographic boundaries. Borough assignments use NYC Open Data. [Census boundaries](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html) · [NYC boroughs](https://data.cityofnewyork.us/resource/gthc-hcne.geojson)
