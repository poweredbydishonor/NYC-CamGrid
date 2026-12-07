# Security policy

## Report a vulnerability

On this repository’s GitHub page, open **Security → Report a vulnerability** if private vulnerability reporting is enabled. Include the commit or release you tested, your operating system, your Python and browser versions, the affected route or feature, what you observed, and the impact. A minimal example using a local fixture is welcome.

If the **Report a vulnerability** button is missing, use a private contact method listed on the repository owner’s GitHub profile. If there is no private contact listed, open an issue asking for a private reporting channel. Keep vulnerability details, credentials, private camera addresses, and personal information out of public issues.

A public feed going offline or moving to a different URL can be reported as a regular issue. Include the publisher, state, camera label, and time of observation.

## Security model

CamGrid starts an HTTP server on the IPv4 loopback address. It is intended for one user on a local computer or a private Codespaces port. In Codespaces the host check recognizes the assigned forwarding hostname for the current port. Keep port visibility private. It has no login system. Exposing this server through a reverse proxy or changing its bind address changes that trust model.

The local media routes accept catalog IDs. The server restricts outbound media requests to HTTPS publisher hosts, checks redirects, validates image signatures, and signs the local references it creates for HLS playlists. Map tile requests use fixed map services. The browser loads the bundled copies of Leaflet and hls.js. Opening a publisher link navigates to that external site.

The route API accepts bounded JSON requests. Place searches, routing and alert requests go to fixed public services. External address lookup sends the entered search text to Nominatim. The router receives endpoint coordinates. NWS receives sampled route coordinates. Saved routes and notes stay in browser storage. Exported GeoJSON contains route and note details. The DeFlock inventory requests aggregate counts.

Automatic catalog updates read data from sources defined in the repository and atomically replace per-source files in the local cache. Camera directories and media are external inputs. The program keeps a short in-memory frame cache and stores pinned camera IDs in the browser. It does not record video. Anyone who can modify the program or its local catalog files can change its behavior.

## Maintaining a fork

GitHub’s private reporting setting is managed separately for each fork. A maintainer can enable it in the repository’s security settings. Review changes to publisher hosts in `data/hosts.json` and `playback.py`, and to media routing in `NYC_CamGrid.py` before merging them. When updating the bundled JavaScript libraries, verify the published package integrity and retain the license notices in `licenses/`.
