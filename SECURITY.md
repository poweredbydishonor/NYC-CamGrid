# Security policy

## Report a vulnerability

On this repository’s GitHub page, open **Security → Report a vulnerability** if private vulnerability reporting is enabled. Include the commit or release you tested, your operating system, your Python and browser versions, the affected route or feature, what you observed, and the impact. A minimal example using a local fixture is welcome.

If the **Report a vulnerability** button is missing, use a private contact method listed on the repository owner’s GitHub profile. If there is no private contact listed, open an issue asking for a private reporting channel. Keep vulnerability details, credentials, private camera addresses, and personal information out of public issues.

A public feed going offline or moving to a different URL can be reported as a regular issue. Include the publisher, state, camera label, and time of observation.

## Security model

CamGrid starts an HTTP server on the IPv4 loopback address. It is intended for one user on a local computer or a private Codespaces port. In Codespaces the host check recognizes the assigned forwarding hostname for the current port. Keep port visibility private. It has no login system. Exposing this server through a reverse proxy or changing its bind address changes that trust model.

The local media routes accept catalog IDs. The server restricts outbound media requests to HTTPS publisher hosts, checks redirects, validates image signatures, and signs the local references it creates for HLS playlists. The default map reads vector tiles from a local, read-only MBTiles database. The optional street-detail layer uses fixed Esri services. The browser loads bundled copies of Leaflet, Protomaps Leaflet, and hls.js. Florida camera maps load in a first-party FL511 iframe using published coordinates and the traffic-camera layer. FDOT handles camera media and access in that frame or on its own website. CamGrid’s media proxy serves no FL511 streams or images. Opening a publisher link navigates to that external site.

Opening a park webcam requests its National Park Service page. CamGrid recognizes the page’s published webcam image or YouTube embed and otherwise links to the park’s player. An embedded player connects the browser to YouTube’s privacy-enhanced domain.

The route API accepts bounded JSON requests. Place searches, routing and alert requests go to fixed public services. Local city and ZIP matches use bundled data. External address searches can send the entered text to the U.S. Census geocoder, Nominatim or Photon. Named landmark searches with a city can request a Wikipedia page coordinate. Choose a map point to supply coordinates directly. The router receives endpoint coordinates. NWS receives sampled route coordinates. Saved routes and notes stay in browser storage. Exported GeoJSON contains route and note details. The DeFlock inventory requests aggregate counts.

Trip progress uses the browser’s Geolocation API after the user requests tracking. The tracker matches fixes to the planned road in tab memory. The server, saved routes and route exports receive no device fixes. Hiding the tab or leaving the route panel clears the watch.

Passenger-service endpoints accept listed area IDs and source names. The server reads fixed HTTPS agency feeds, bounds compressed and expanded schedule data, and normalizes passenger reports before returning them. Local trip details and flight details are available for services in a recent area report. Configured Swiftly and WMATA feeds read `SWIFTLY_API_KEY` and `WMATA_API_KEY` from the server environment. Each key is sent only to its own provider. The layer list exposes the key name and whether it is configured. Store provider keys in Codespaces secrets. When configured, the optional aviationstack key is read from the server environment and used only in a server-to-provider HTTPS request. Keep it in Codespaces secrets. Layer preferences in browser storage contain toggle selections and a public service-area ID.

Automatic catalog updates read data from sources defined in the repository and atomically replace per-source files in the local cache. Camera directories and media are external inputs. The program keeps a short in-memory frame cache and stores pinned camera IDs in the browser. It does not record video. Anyone who can modify the program or its local catalog files can change its behavior.

## Maintaining a fork

GitHub’s private reporting setting is managed separately for each fork. A maintainer can enable it in the repository’s security settings. Review changes to publisher hosts in `data/hosts.json` and `playback.py`, and to media routing in `NYC_CamGrid.py` before merging them. When updating the bundled JavaScript libraries, verify the published package integrity and retain the license notices in `licenses/`.
