# CamGrid Road Operations

Explore public traffic cameras, plan a drive, and step through cameras in travel order. The U.S. directory includes all 50 states, Washington, D.C., and Puerto Rico. Missouri and Ohio have one-click filters. [Camera counts and playback checks](COVERAGE.md)

## Run in GitHub Codespaces

Open a Codespace on the branch containing this release. Run the following command in the repository terminal.

```sh
python3 NYC_CamGrid.py --no-browser
```

Open **Ports → 8777 → Open in Browser**. If the port does not appear automatically, choose **Forward a Port** and enter **8777**. Keep the port visibility **Private**. The app refreshes while its server is running. When a Codespace has stopped, restart the server after reopening it.

Locally, run `python3 NYC_CamGrid.py` or double-click **run_camgrid.bat** on Windows. Open **http://127.0.0.1:8777**. Use Python 3.8 or newer. Python dependencies and JavaScript package installs are unnecessary. Press **Ctrl+C** to stop the server.

## Plan and review a drive

1. Open **Routes**. Enter two cities with states, street addresses, or latitude and longitude pairs. Try **Columbus, OH** and **Cincinnati, OH**. City centers come from the bundled U.S. Census place directory. Address searches use OpenStreetMap Nominatim when needed. Choose among ambiguous matches before calculating the route.
2. Choose a corridor width and click **Plan driving route**. OSRM calculates the driving path and a travel-time estimate using OpenStreetMap roads. Each camera with known coordinates inside the selected distance appears in road-mile order. The offset shows how far it lies from the route. Parallel roads, cross streets and opposite directions can appear. The drive estimate excludes live congestion.
3. Select a camera to open its viewer. Use **Previous**, **Next**, or **Play sequence** to review the route. Automatic stepping advances every 15 seconds. **Fit route** returns to the full trip.
4. Open **Route conditions** for NWS alerts at up to seven sampled locations and work-zone reports near the route. Toggle their map layers separately. Work-zone coverage includes Arizona, Indiana, Iowa, Kentucky, Maryland, Minnesota, Missouri, Ohio and Wisconsin. Roadwork follows published point or line-vertex locations and can include planned projects. Check the agency details and dates for each report. Weather between sampled points may differ. [NWS API](https://www.weather.gov/documentation/services-web-api) · [U.S. DOT work-zone registry](https://datahub.transportation.gov/d/69qe-yiui)
5. Add observations under **Route notes**. **Save route** keeps the endpoints, corridor width and notes in this browser. Opening a saved route requests the current directory and conditions. **Export GeoJSON** downloads the route, camera sequence, notes and any loaded condition layers, including their check times.

## Cameras, inventory and updates

- **Cameras** supports state, borough, road and feed-type filters. **Find a working feed** attempts up to eight distinct sites within the current results, checking actual playback or a decoded image. In video-only mode it looks for moving video. **Pin to wall** displays up to 12 views. **Patrol** cycles through the directory results.
- Video playback retries temporary failures and can switch to the same camera's published snapshot. The viewer identifies fallback images and unchanged snapshots. Capture times depend on what the publisher puts in the image. Ohio's public OHGO camera directory and Alaska's public 511 camera directory supply snapshots.
- **Sources → DeFlock inventory** shows aggregate counts of mapped license plate readers. Nationwide, CamGrid tries DeFlock's published count. The fallback and state inventories use OpenStreetMap ALPR-tagged nodes from Geofabrik Taginfo. The displayed source and dataset date identify what was retrieved. Public inventory data does not establish operational status. [DeFlock](https://deflock.me/) · [Geofabrik Taginfo](https://taginfo.geofabrik.de/) · [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)
- Open feeds refresh automatically. Ohio snapshots poll every five seconds and Alaska snapshots every 30 seconds. Route conditions are checked every five minutes while the route tab is in view. Agency work-zone responses are cached for 15 minutes. The inventory is checked hourly while its tab is in view. Publishers update on their own schedules.
- The server checks catalog directories on startup when due, then daily after a successful update. Partial refreshes retry after three hours. Each successful source replaces an individual cache file atomically. Curated regional supplements ship with the release. Failed sources retain their previous directory. Open viewers check for directory changes every minute. The cache lives in the ignored `.camgrid-cache/` directory. A stopped server resumes its checks on the next launch.

## Update the existing GitHub fork

The accompanying **CamGrid-road-operations.patch** applies to the nationwide update merged into `poweredbydishonor/NYC-CamGrid` at commit `1e251e5`. Upload the patch beside `NYC_CamGrid.py` in your Codespace's Explorer. Start from your fork's clean main branch and run these commands.

```sh
git switch main
git pull --ff-only
git switch -c road-operations
git apply --check CamGrid-road-operations.patch && git apply --index CamGrid-road-operations.patch
python3 -m unittest discover -s tests
python3 NYC_CamGrid.py --no-browser
```

After testing the app, press **Ctrl+C**. Commit the staged changes and push them to your fork.

```sh
git commit -m "Add route planning, public road conditions and camera playback updates"
git push -u origin road-operations
```

On GitHub, select **Compare & pull request**. Set the base to **your fork's main** and the compare branch to **road-operations**. Review the changes and merge. If the patch check reports a conflict with your own edits, the full ZIP contains the complete files for comparison.

## Sources and credits

CamGrid's linked map, layers and detail panels take design cues from Palantir's public descriptions of Map and Workshop. The application runs independently. [Foundry Map](https://www.palantir.com/docs/foundry/map/overview/) · [Foundry Workshop](https://www.palantir.com/docs/foundry/workshop/overview/)

City lookup uses the U.S. Census Bureau's 2024 Gazetteer places. Routing and map data have external publishers and require internet access. [U.S. Census Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html) · [OSRM](https://project-osrm.org/) · [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)

Original NYC CamGrid © Alex Popov, MIT license. Traffic media belongs to its publishers. Regional and national data notices and frontend library licenses are included in `licenses/`. [Security policy](SECURITY.md)
