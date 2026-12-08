# CamGrid Road Operations

Explore public traffic cameras, plan a drive, and step through cameras in travel order. The U.S. directory includes all 50 states, Washington, D.C., and Puerto Rico. Missouri and Ohio have one-click filters. [Camera counts and playback checks](COVERAGE.md)

## Run in GitHub Codespaces

Open a Codespace on the branch containing this release. Run the following command in the repository terminal.

```sh
python3 NYC_CamGrid.py --no-browser
```

Open **Ports → 8777 → Open in Browser**. If the port does not appear automatically, choose **Forward a Port** and enter **8777**. Keep the port visibility **Private**. The app refreshes while its server is running. When a Codespace has stopped, restart the server after reopening it.

Locally, run `python3 NYC_CamGrid.py` or double-click **run_camgrid.bat** on Windows. Open **http://127.0.0.1:8777**. Use Python 3.8 or newer. Python dependencies and JavaScript package installs are unnecessary. Press **Ctrl+C** to stop the server.

## Bundled U.S. road map

CamGrid serves its default map from `data/us-roads.mbtiles`, included in the repository. It draws primary and secondary roads, populated places, coastlines, and major lakes as you pan and zoom. The app also draws the bundled state outlines, camera markers, and the active route. The map works as soon as the CamGrid server is reachable. In Codespaces your browser needs a connection to the running Codespace.

Detailed Esri streets and road labels are enabled by default, including neighborhood zoom. Change the setting under **Sources → Map**. The bundled map remains visible where online tiles are unavailable. Driving routes, address searches and live feeds require their respective services.

## Drive between camera points

In **Cameras → Camera path**, choose **Select stops** and click camera icons in driving order. Directory rows also select traffic cameras. Zoom into a cluster to choose an individual view. Each leg follows a driving route and shows its road miles and estimated time. The total appears when all legs are available. Use **Undo last**, **Fit path**, or **Retry leg** to adjust the path. **Done selecting** returns to normal map clicks. Camera details show reported facing where the publisher supplies it. Reader details show the mapped compass directions.

## Map layers and public services

Open **Map layers** from Cameras, Routes or Sources. Switches control the map immediately. Camera-type switches also filter the directory and the ordered camera list on a planned drive. The full-route GeoJSON export includes the complete public traffic-camera corridor. This browser remembers your layer switches, state and service area. The camera status switches apply to both traffic cameras and Public CCTV. They become available whenever either camera layer is on.

| Map symbol | Meaning |
| --- | --- |
| Green camera | Published video feed or video that played on this device |
| Orange camera | Published snapshot feed or a snapshot received as a fallback |
| Red camera | Playback failed in this browser on its most recent attempt within about two minutes |
| Gray camera | The publisher provides its own player |
| Purple camera | Imported reader location. Select it for the source’s brand, operator, surveillance zone and direction |
| Purple state outline and label | Count of mapped Flock-tagged devices across that state |
| T, B, aircraft | Passenger train, public bus, passenger-airline flight |

A small arrow shows a reported camera bearing. Reader arrows appear at street-level zoom and the popup lists all reported bearings in compass points and degrees. Roadway travel direction is labeled separately. A camera cluster has a colored ring showing the mix of feed types. Open a feed for its playback result. Catalog entries alone cannot establish whether a physical camera is operating.

### Florida cameras

Choose **Florida** in the camera directory, then choose **Video on publisher site** to list FL511 cameras that advertise video. Select a camera to open FDOT’s embedded traffic map at its coordinates. Select the camera icon inside that map and choose **Show Video** when offered. **Open this camera on FL511** takes you directly to the selected camera on the official website, including when your browser blocks the embed. **Open an FL511 camera** opens the first matching entry. A pinned Florida camera keeps its official link in the wall. [FL511 Embed Map tool](https://fl511.com/Map/EmbeddedMapSetup) · [FL511 video and data access](https://fl511.com/contact)

### Public CCTV

Open **Map layers → Camera layers** and enable **Public CCTV**. Choose a publisher and click **Show feeds** to see its coverage and camera list. Select a camera icon or a camera name to open the viewer. A numbered ring groups nearby cameras. Click it to zoom in or choose between views that share a location. To see this layer on its own, turn off **Traffic cameras**. Cameras listed by both sources appear once.

| Publisher | Views in the bundled directory | What opens |
| --- | ---: | --- |
| Seattle Department of Transportation | 395 | Live video from the city’s traffic player |
| Austin Transportation & Public Works | 824 | The city’s latest snapshot, checked every minute while open |
| National Park Service | 233 | An updating image, an embedded player or the park’s own webcam page |

The December 7, 2026 directory includes 1,452 views across 26 states. Each marker uses the publisher’s camera coordinates. Location precision and operating hours vary by source. The server refreshes these directories with the traffic catalog and keeps the previous copy if a publisher is unavailable. The map loads camera media when a viewer or pinned feed is open. An optional `NPS_API_KEY` gives directory refreshes a separate National Park Service quota. [Seattle Travelers Map](https://web.seattle.gov/Travelers/) · [Austin camera directory](https://data.austintexas.gov/d/b4k4-adkb) · [National Park Service webcam directory API](https://www.nps.gov/subjects/digital/nps-data-api.htm)

### Inventory and passenger services

**Flock inventory.** The main Cameras tab shows a dated regional total. Select a state or open **Regional inventory totals** for the subset also tagged as license plate readers. The map includes all 50 states, Washington, D.C., and Puerto Rico. It shows state boundaries and aggregate counts. The selected area is checked hourly while visible. A failed request keeps the bundled or most recently retrieved report. Geofabrik may omit small tag combinations, which the viewer marks unpublished. The separate DeFlock inventory in **Sources** covers multiple manufacturers. [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) · [Geofabrik Taginfo](https://taginfo.geofabrik.de/) · [DeFlock](https://deflock.me/)

**Passenger services.** In **Map layers → Passenger services**, enable **Buses** or **Trains**, choose a state and agency, then select **Show area**. Only the selected local agency is polled. The Trains switch also shows the nationwide Amtrak feed. **Use map center** selects the nearest listed area to the map center. Select a symbol or a service in the list to see its last reported position time and the destination or arrival information published for that service. Estimated times and scheduled times have separate labels. The viewer displays times in the browser’s time zone.

| Layer | Coverage | Checks while enabled |
| --- | --- | --- |
| Trains | Amtrak passenger trains across the U.S. and local rail from participating agencies in the selected area | Intercity every 60 seconds, local every 45 seconds |
| Buses | Participating local agencies in the state and agency selectors | Every 45 seconds |
| Airline flights | Reports with recognized passenger-airline flight numbers within 100 nautical miles of the selected area. The directory includes 643 U.S. metro and airport areas | Every 3 minutes, subject to the publisher’s quota |

The bundled registry adds 298 local feed connections across all 50 states and Washington, D.C. Some agencies publish separate bus and rail feeds, and several serve neighboring states. During the December 7 check, agencies serving 49 states returned recent positions without a key. Transit coverage follows the participating agencies’ routes, service hours and feed availability. Some states have no local passenger rail. Choose a rail agency or intercity train service where available.

**Nevada buses.** RTC Southern Nevada requires an agency-authorized Swiftly API key. Add it as a GitHub Codespaces secret named `SWIFTLY_API_KEY`, grant this fork access, restart the Codespace and relaunch CamGrid. **Map layers → Passenger services → Nevada → RTC Southern Nevada** shows whether a key is needed. The same variable is used for DART First State, Green Mountain Transit and Rutland’s The Bus, subject to the key’s agency permissions. WMATA’s feeds use `WMATA_API_KEY`. Agencies without a key requirement and the intercity train feed work independently. [Swiftly API](https://api.goswift.ly/docs) · [WMATA developer portal](https://developer.wmata.com/) · [Codespaces secrets](https://docs.github.com/en/codespaces/managing-your-codespaces/managing-your-account-specific-secrets-for-github-codespaces)

The map removes aircraft positions older than five minutes, local transit positions older than six minutes, and intercity train positions older than twenty minutes. Source failures and check times appear in the layer panel. The browser pauses polling when hidden. The viewer draws the coordinates reported by the provider without animating a guessed path between fixes.

Select a bus or train for its trip origin, destination, next reported stop and position time. A moving dashed line runs toward the vehicle along recent reported positions. With one position and a published heading, a short indicator shows that heading. Missing endpoints and stationary or unconfirmed movement are identified in the popup.

Selecting a flight checks adsbdb for its **listed route**. A callsign reference can differ from a particular day’s destination and supplies no arrival estimate. For scheduled and estimated arrivals from an active flight record, a Codespace owner can configure their own **AVIATIONSTACK_ACCESS_KEY** as a Codespaces secret and restart the app with that variable available. Results depend on the provider plan and its records. Flight positions work without that key. The anonymous adsb.lol service permits 500 requests per day per IP. CamGrid honors its quota and retry interval. [adsb.lol coverage and license](https://www.adsb.lol/docs/open-data/api) · [adsbdb](https://www.adsbdb.com/) · [aviationstack documentation](https://aviationstack.com/documentation)

## Plan and review a drive

1. Open **Routes** and enter a street address, named landmark with its city and state, city, ZIP code, or latitude and longitude. **Pick on map** sets either endpoint directly. Keyboard users can pan with the arrow keys and press Enter to choose the map center. Cities and ZIP area centers come from bundled U.S. Census files. Street addresses try the Census address-range service, then OpenStreetMap searches. Named landmarks with a city can use a matched Wikipedia coordinate. Review suggested matches and press **Use selected locations**. A ZIP endpoint represents the ZIP area center. For example, try **1 E Main St, Columbus, OH 43215** to **Ohio Statehouse, Columbus, OH**.
2. Choose a corridor width and click **Plan driving route**. OSRM calculates the driving path and a travel-time estimate using OpenStreetMap roads. Each camera with known coordinates inside the selected distance appears in road-mile order. The offset shows how far it lies from the route. Parallel roads, cross streets and opposite directions can appear. The drive estimate excludes live congestion.
3. Select a camera to open its viewer. Use **Previous**, **Next**, or **Play sequence** to review the route. Automatic stepping advances every 15 seconds. **Fit route** returns to the full trip.
4. Open **Route conditions** for NWS alerts at up to seven sampled locations and work-zone reports near the route. Toggle their map layers separately. Work-zone coverage includes Arizona, Indiana, Iowa, Kentucky, Maryland, Minnesota, Missouri, Ohio and Wisconsin. Roadwork follows published point or line-vertex locations and can include planned projects. Check the agency details and dates for each report. Weather between sampled points may differ. [NWS API](https://www.weather.gov/documentation/services-web-api) · [U.S. DOT work-zone registry](https://datahub.transportation.gov/d/69qe-yiui)
5. Add observations under **Route notes**. **Save route** keeps the endpoints, corridor width and notes in this browser. Opening a saved route requests the current directory and conditions. **Export GeoJSON** downloads the route, camera sequence, notes and any loaded condition layers, including their check times.

## Track your trip

Plan a driving route, then choose **My trip → Track my trip**. Allow browser location access. In Codespaces, open port 8777 in its own browser tab. **Center on me** moves the map to your device. The blue dot and surrounding circle show the reported position and its accuracy.

The panel shows miles along the road, miles remaining, and the device’s fix time. It pauses the mileage display when the fix is over 30 seconds old, its accuracy exceeds 100 meters, you leave the route, or several route sections fit the same fix. **Stop tracking**, leaving Routes, hiding the tab, or starting a different route ends the watch. Location fixes stay in tab memory and are excluded from saved routes and GeoJSON exports.

## Cameras, inventory and updates

- **Cameras** supports state, borough, road and feed-type filters. **Find a working feed** attempts up to eight distinct sites within the current results, checking actual playback or a decoded image. In video-only mode it looks for moving video. **Pin to wall** displays up to 12 views. **Patrol** cycles through the directory results.
- Video playback retries temporary failures and can switch to the same camera's published snapshot. The viewer identifies fallback images and unchanged snapshots. Capture times depend on what the publisher puts in the image. Ohio’s public OHGO directory and Alaska’s public 511 directory supply snapshots.
- **Sources → DeFlock inventory** shows aggregate counts of mapped license plate readers. Nationwide, CamGrid tries DeFlock's published count. The fallback and state inventories use OpenStreetMap ALPR-tagged nodes from Geofabrik Taginfo. The displayed source and dataset date identify what was retrieved. Public inventory data does not establish operational status. [DeFlock](https://deflock.me/) · [Geofabrik Taginfo](https://taginfo.geofabrik.de/) · [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)
- Open feeds refresh automatically. Ohio snapshots poll every five seconds and Alaska snapshots every 30 seconds. Route conditions are checked every five minutes while the route tab is in view. Agency work-zone responses are cached for 15 minutes. The inventory is checked hourly while its tab is in view. Publishers update on their own schedules.
- The server checks catalog directories on startup when due, then daily after a successful update. Partial refreshes retry after three hours. Each successful source replaces an individual cache file atomically. Curated regional supplements ship with the release. Failed sources retain their previous directory. Open viewers check for directory changes every minute. The cache lives in the ignored `.camgrid-cache/` directory. A stopped server resumes its checks on the next launch.

## Update the existing GitHub fork

The FL511 viewer patch applies to `poweredbydishonor/US-CamGrid` at commit `4efbc4a`, which includes the nationwide transit layers. Upload `camgrid-fl511-viewer.patch` beside `NYC_CamGrid.py` in the Codespace Explorer. From a clean `main` checkout, run the following in its terminal.

```sh
git pull --ff-only &&
git apply --check --index camgrid-fl511-viewer.patch &&
git apply --index camgrid-fl511-viewer.patch &&
python3 -m unittest discover -s tests &&
git commit -m "Open Florida cameras in the official FL511 viewer" &&
git push origin main
```

To restart the app, stop the old server with **Ctrl+C** in its terminal and run the command below. Open **Ports → 8777 → Open in Browser** and refresh the map.

```sh
python3 NYC_CamGrid.py --no-browser
```

## Sources and credits

CamGrid's linked map, layers and detail panels take design cues from Palantir's public descriptions of Map and Workshop. The application runs independently. [Foundry Map](https://www.palantir.com/docs/foundry/map/overview/) · [Foundry Workshop](https://www.palantir.com/docs/foundry/workshop/overview/)

City lookup uses the U.S. Census Bureau's 2024 Gazetteer places. The local map uses 2026 Census TIGER/Line roads and Natural Earth geography. OSRM uses OpenStreetMap routing data. [Map sources and rebuild instructions](tools/BASEMAP.md) · [U.S. Census Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html) · [OSRM](https://project-osrm.org/) · [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)

The ZIP area reference uses the U.S. Census 2024 national ZCTA gazetteer. U.S. scheduled-service airport areas use public-domain OurAirports coordinates. The bundled regional counts in `data/flock-regions.json` are derived from OpenStreetMap via Geofabrik and distributed under ODbL 1.0. The dataset date is included for each area. [Census Gazetteer files](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html) · [OurAirports data](https://ourairports.com/data/) · [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/)

Local feed discovery and agency matching use Transitland Atlas (CC BY 4.0), the Mobility Database and FTA’s National Transit Database. CamGrid’s bundled registry selects feeds, associates service areas and summarizes routes from agency schedules. Its feed metadata and credits are available in `data/transit-feeds.json.gz`. [Transitland Atlas source](https://github.com/transitland/transitland-atlas/tree/d1da211) · [Transitland Atlas license](licenses/Transitland-Atlas.txt) · [Mobility Database](https://mobilitydatabase.org/) · [National Transit Database](https://datahub.transportation.gov/d/2u7n-ub22)

Public passenger information comes from the respective agencies and publishers. [Amtraker API](https://api-v3.amtraker.com/) · [St. Louis Metro Transit](https://www.metrostlouis.org/developer-resources/) · [COTA](https://www.cota.com/data/) · [GCRTA](https://www.riderta.com/developers) · [Cincinnati Metro](https://www.go-metro.com/about/developer-data/) · [MBTA](https://www.mbta.com/developers/v3-api)

Original NYC CamGrid © Alex Popov, MIT license. Traffic media belongs to its publishers. Regional and national data notices and frontend library licenses are included in `licenses/`. [Security policy](SECURITY.md)
