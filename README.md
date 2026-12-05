# CamGrid // NYC

**A live, map-based viewer for New York City's public traffic camera network.**

CamGrid puts all ~980 NYC Department of Transportation cameras on one dark map. Click any dot to watch that intersection live, pin several feeds to a control-room wall, or turn on Patrol and let it jump across the city by itself. It's a single Python file with no installs.

![CamGrid: Central Park West @ 72 St](docs/images/central-park-west.jpg)

<p align="center">
  <img src="docs/images/bqe-congress-st.jpg" width="32%" alt="BQE westbound at Congress St, Brooklyn">
  <img src="docs/images/7th-ave-57th-st.jpg" width="32%" alt="7 Ave @ 57 St, Manhattan">
  <img src="docs/images/flushing-ave.jpg" width="32%" alt="Flushing Ave @ Fresh Pond Rd, Queens">
</p>
<p align="center"><sub>BQE at Congress St (Brooklyn) · 7 Ave @ 57 St (Manhattan) · Flushing Ave @ Fresh Pond Rd (Queens)</sub></p>

---

## Contents

1. [Quick start](#quick-start)
2. [Using CamGrid](#using-camgrid)
3. [How it works](#how-it-works) ← the educational part
4. [Why the feeds update every ~2 seconds](#why-the-feeds-update-every-2-seconds)
5. [Tour of the code](#tour-of-the-code)
6. [Try it yourself: poke at the raw data](#try-it-yourself-poke-at-the-raw-data)
7. [Glossary](#glossary)
8. [Roadmap](#roadmap)
9. [Data, credits & responsible use](#data-credits--responsible-use)

---

## Quick start

You need **Python 3.8 or newer**, and nothing else. CamGrid only uses Python's standard library.

```bash
git clone https://github.com/<your-username>/camgrid.git
cd camgrid
python NYC_CamGrid.py
```

- **Windows:** you can just double-click **`run_camgrid.bat`**. If `python` isn't recognized, use `py NYC_CamGrid.py`.
- Your browser opens **http://127.0.0.1:8777** by itself.
- Press **Ctrl+C** in the terminal to stop.

On startup the terminal prints something like this:

```
CAMGRID // NYC
Fetching the NYC DOT camera list...
  978 cameras found.
Serving at http://127.0.0.1:8777  -  press Ctrl+C to stop.
```

---

## Using CamGrid

### The map

Every dot is a real camera bolted to a pole somewhere in the city. Dots are colored by borough:

| Color | Borough | Approx. cameras |
|---|---|---|
| 🟢 green | Manhattan | ~376 |
| 🔵 blue | Brooklyn | ~207 |
| 🟠 orange | Queens | ~214 |
| 🩷 pink | Bronx | ~82 |
| 🟣 purple | Staten Island | ~99 |

The big number in the top-left panel counts the cameras the city currently reports as **online**. Faded dots are cameras reported offline.

- **Drag** to pan and **scroll** to zoom. Dots grow as you zoom in so they're easier to click.
- **Hover** over a dot to see the camera's name.

### Watching a camera

**Click any dot.** The feed panel opens on the right:

- **Top right:** `CAM-xxxxxxxx`, the first 8 characters of the camera's unique ID.
- **Top left:** the camera's own burned-in timestamp, stamped by the city's system.
- **Bottom:** the red **● LIVE** tag, your computer's clock, and the camera's GPS coordinates.

Compare the camera's timestamp with your clock and you'll see the real delay, usually just a few seconds.

Under the feed you get the **camera name** (e.g. *Central Park West @ 72 St*), its **borough**, and two buttons:

- **PIN TO WALL** adds the feed to the live grid at the bottom of the screen.
- **ZOOM MAP** flies the map down to street level at that camera.

Press **Esc** or the **×** to close the feed.

### Searching for a location

Type in the **LOCATE** box. CamGrid searches the names of all ~980 cameras as you type and shows the first 10 matches. Click one, or press **Enter** to jump to the top result. The map flies there and the feed opens.

The camera names follow the city's naming style, so these kinds of searches work well:

| Try typing | Finds |
|---|---|
| `Broadway` | every camera on Broadway |
| `57 St` | cameras on 57th Street |
| `Central Park` | Central Park West / South / East Drive cams |
| `BQE` | Brooklyn–Queens Expressway cams (highway cams have names like `C2-BQE-06_WB_at_Congress_St-Ex27`) |
| `FDR` | FDR Drive along the East River |
| `Bridge` | bridge approaches (Brooklyn, Manhattan, Williamsburg, Queensboro…) |
| `Flushing` | Flushing Ave / Flushing area in Queens |
| `@ 72` | anything at a 72nd Street cross-street |

The search isn't case-sensitive. It just looks for your text anywhere inside a camera's name.

### Filtering by borough

Click the **borough chips** (Manhattan, Brooklyn, …) to hide or show each borough's cameras. Patrol mode respects these filters, so you can patrol just Brooklyn, for example.

### Patrol mode

**PATROL** turns CamGrid into an automated surveillance sweep: every 8 seconds it picks a random online camera, flies the map there, and opens the feed. It quietly preloads the *next* camera a few seconds early so each jump is instant. Click PATROL again to stop.

### The wall

Pin up to **12 cameras** to build a live control-room grid along the bottom of the screen. Click a wall tile to open it big, or its **×** to remove it.

- **WALL (n)** shows or hides the wall.
- **CLEAR** empties it.
- Your pins are saved in your browser, so they're still there next time you launch CamGrid.

### Keyboard

| Key | Action |
|---|---|
| `Esc` | close the feed / leave the search box |
| `Enter` (in search) | jump to the top result |

---

## How it works

CamGrid looks like one app, but there are really **three separate systems** talking to each other:

```
 ┌────────────────────────┐        ┌──────────────────────────────┐        ┌───────────────────────┐
 │   NYC DOT servers      │        │  NYC_CamGrid.py              │        │  Your web browser     │
 │                        │        │  (local web server on        │        │                       │
 │  /api/cameras  ────────┼──JSON─▶│   127.0.0.1:8777)            │──JSON─▶│  Leaflet map + dots   │
 │  (camera directory)    │        │                              │        │                       │
 │                        │        │  • caches the camera list    │        │  feed viewer polls    │
 │  /api/cameras/<id>/    │        │  • relays camera frames      │◀─/img──│  /img/<id> ~1×/sec    │
 │        image  ─────────┼─JPEG──▶│    (a proxy)                 │──JPEG─▶│  and crossfades       │
 │  (latest snapshot)     │        │                              │        │                       │
 └────────────────────────┘        └──────────────────────────────┘        └───────────┬───────────┘
                                                                                      │ map tiles
                                                                           ┌──────────▼───────────┐
                                                                           │  Esri tile servers   │
                                                                           └──────────────────────┘
```

Let's follow the data from the street to your screen.

### Step 0: the cameras themselves

NYC DOT runs hundreds of traffic cameras on poles at intersections, highways, and bridges. Their footage feeds into the city's traffic management system, where engineers watch traffic and respond to incidents.

The city also makes these cameras **public**. A server takes a still snapshot from each camera every couple of seconds and publishes it on the web. That's the same public feed traffic reporters and navigation apps use.

### Step 1: CamGrid starts a local web server

When you run `python NYC_CamGrid.py`, the script starts a tiny web server **on your own computer** at `127.0.0.1` (which always means "this machine") on port `8777`. Nothing is exposed to the internet: only your own browser can reach it.

The entire front end (HTML, CSS, and JavaScript) is stored inside the Python file as one big string called `PAGE`. When your browser visits `http://127.0.0.1:8777/`, the server sends back that string. That's how a single `.py` file can hold the whole app.

### Step 2: downloading the camera directory (`/api/cameras`)

The city publishes a **directory of every camera** as JSON at:

```
https://webcams.nyctmc.org/api/cameras
```

Think of it as a phone book. It contains **no images**, just facts about each camera. Each entry looks roughly like this:

```json
{
  "id": "984ebbad-…-…",
  "name": "Central Park West @ 72 St",
  "latitude": 40.7762,
  "longitude": -73.9760,
  "area": "Manhattan",
  "isOnline": "true"
}
```

| Field | What it's for in CamGrid |
|---|---|
| `id` | the camera's unique ID, which is the key to its image (see Step 3) |
| `name` | the label you see in the panel and search through |
| `latitude` / `longitude` | where to draw the dot on the map |
| `area` | the borough, which sets the dot color and the filter chips |
| `isOnline` | whether the dot is bright or faded, and the "online" count |

The Python server downloads this list on startup and **caches it for 10 minutes**, so reloading the page doesn't hit the city's server every time. It fetches the list fresh each run because **camera IDs can change**; a hard-coded copy would slowly break.

The parser is deliberately forgiving (`pick()` in the JavaScript): it accepts `lat`/`latitude`, `lng`/`lon`/`longitude`, `area`/`borough`, and so on. If the city renames a field, CamGrid keeps working.

### Step 3: where the live images come from (`/api/cameras/<id>/image`)

This is the key idea. **Each camera has its own image address built from its ID:**

```
https://webcams.nyctmc.org/api/cameras/<id>/image
```

That URL always returns a single JPEG: **the most recent snapshot** from that camera. Every couple of seconds the city's server **overwrites it with a newer frame**. Nothing is kept, so the city's cameras are live-only and nothing is recorded or archived.

So a "live feed" here isn't a video stream at all. **It's one photo that keeps getting replaced, and CamGrid keeps re-downloading it:**

```
time ──▶  0s        1s        2s        3s        4s        5s
city:     [frame A]──────────▶[frame B]──────────▶[frame C]──────▶
CamGrid:  get  ✓A    get  (A)  get  ✓B    get  (B)  get  ✓C    get  (C)
          └ new frame shows up ┘           └ new frame shows up ┘
```

The ID from the directory connects the two endpoints: **directory → ID → image URL → pixels.**

### Step 4: why the frames go through Python (the proxy)

The browser never talks to the city directly. It asks *your* server for `/img/<id>`, and the Python server fetches the real image from NYC DOT and passes it back. That middleman pattern is called a **proxy**, and it helps in three ways:

1. **No cross-origin headaches.** Browsers restrict pages from reading data from other websites (a security rule called **CORS**). Since everything comes from `127.0.0.1:8777`, the browser sees one website and doesn't object.
2. **Speed through kept-alive connections.** Every new HTTPS connection costs a "handshake" (several round trips to set up encryption). A wall of 12 feeds refreshing every second would do that 12 times per second. CamGrid keeps a pool of **6 open connections** (`pooled_image()`) and reuses them, so each new frame is a single quick request.
3. **One place to process frames.** Every frame passes through Python, so that's where future features like object detection plug in (see [Roadmap](#roadmap)).

### Step 5: drawing the map

The map uses **[Leaflet](https://leafletjs.com/)**, a popular open-source JavaScript mapping library.

- **Map tiles.** The dark background isn't one giant picture. It's a grid of 256×256-pixel images called **tiles**, addressed by zoom level and position (`/tile/{z}/{y}/{x}`). As you pan and zoom, Leaflet downloads only the tiles on screen, straight from **Esri's** servers to your browser. CamGrid uses Esri's *Dark Gray Base* tiles, plus a separate *labels* layer on top for street and neighborhood names. If Esri ever fails, it falls back to OpenStreetMap tiles color-inverted with a CSS filter.
- **Camera dots.** Each camera becomes a Leaflet `circleMarker` placed at its latitude/longitude. With ~980 markers, CamGrid tells Leaflet to draw them on a single HTML **canvas** (`preferCanvas: true`), which is much faster than 980 separate page elements.

### Step 6: making slow frames feel smooth

Three small tricks make a 0.5-frames-per-second source feel responsive:

- **Polling at ~1 Hz.** The viewer asks for a new frame about every 0.9 seconds. The city only updates every ~2 s, but polling faster means you catch each new frame within about a second of it appearing.
- **Crossfading (double buffering).** Each feed has **two stacked `<img>` layers**. A new frame loads into the hidden layer, then fades in over the old one in 0.35 s. No flicker, no blank flash, and it looks closer to video.
- **Prefetching.** **Hovering** over a dot quietly downloads that camera's current frame, so by the time you click, the image is already there. Patrol mode does the same for the next camera before it jumps.

### Step 7: remembering your wall

Pinned camera IDs are saved in your browser's **`localStorage`**, a small key-value store each website gets in your browser. On the next launch, CamGrid reads them back and rebuilds your wall.

---

## Why the feeds update every ~2 seconds

The bottleneck is the source, not CamGrid. The city publishes **still snapshots**, not video, at roughly one new frame every two seconds. That's a deliberate design: sending 980 real video streams to the public would take enormous bandwidth, and periodic stills are plenty for seeing traffic conditions.

**What this means in practice:**

- ✅ Great for seeing what's happening *right now* at any intersection.
- ✅ Good enough for computer vision that works on single frames, like counting cars or people in each snapshot.
- ❌ Not suitable for following a specific car across frames, since in 2 seconds a car can travel 20+ meters.

---

## Tour of the code

Everything lives in **`NYC_CamGrid.py`**. Here's the map:

| Section | What it does |
|---|---|
| `LIST_URLS`, `IMG_URLS` | where the camera directory and images come from (with a backup domain) |
| `pooled_image(cid)` | fetches one camera frame over a reused, kept-alive HTTPS connection |
| `camera_list()` | downloads the directory, tolerates format quirks, caches for 10 min |
| `class H` (request handler) | the server's three routes: `/` → the page, `/cams` → the directory JSON, `/img/<id>` → the latest frame |
| `class Server` | a threaded HTTP server, so many feeds load in parallel |
| `PAGE = r"""…"""` | the whole front end: HTML layout, CSS styling, JavaScript logic |
| JS `boot()` | loads `/cams`, normalizes each camera, draws the dots and borough chips |
| JS `open(c)` | opens the feed viewer for a camera and starts its feed loop |
| JS `feedLoop(box, c)` | the polling + crossfade engine used by the viewer and every wall tile |
| JS `prefetch(c)` | grabs a frame early on hover |
| JS `renderWall()` | builds the live grid from pinned cameras |
| JS patrol handler | random camera every 8 s, with next-camera prefetch |
| `main()` | starts the server, opens your browser, handles Ctrl+C |

---

## Try it yourself: poke at the raw data

The best way to understand an API is to look at it directly. While CamGrid is running:

1. **See the camera directory CamGrid uses:** open **http://127.0.0.1:8777/cams**. Your browser shows the raw JSON list, the same "phone book" the map is built from.
2. **See the original source:** open **https://webcams.nyctmc.org/api/cameras** to view the city's API response directly.
3. **Grab a single frame:** copy any camera's `id` from that list and open `http://127.0.0.1:8777/img/<paste-id-here>`. You'll get one JPEG. Refresh a few times and watch the moment it changes.
4. **Experiment with the code:**
   - Change `setInterval(tick, 900)` in `feedLoop` to poll faster or slower.
   - Change `setInterval(go, 8000)` in the patrol handler to patrol faster.
   - Change `PORT = 8777` if that port is taken.
   - Change the colors in the `BORO` object.

---

## Glossary

| Term | Meaning |
|---|---|
| **API** | a URL that returns data meant for programs rather than humans (here, the camera list and images) |
| **Endpoint** | one specific API address, like `/api/cameras` |
| **JSON** | a text format for structured data: `{"name": "…", "latitude": 40.77}` |
| **Local server / `127.0.0.1`** | a web server running on your own machine and reachable only by you |
| **Proxy** | a middleman that fetches something on your behalf and passes it along |
| **Polling** | repeatedly asking "anything new?" on a timer |
| **Keep-alive** | reusing one network connection for many requests instead of opening a new one each time |
| **CORS** | the browser rule that restricts a page from reading data from other websites |
| **Map tiles** | the small square images a web map is stitched together from |
| **Double buffering** | drawing the next frame off-screen, then swapping it in to avoid flicker |
| **localStorage** | small persistent storage your browser keeps for each site |

---

## Roadmap

- [ ] **Computer vision layer.** Run a YOLO object detector on pinned feeds to count vehicles and pedestrians live, and build a citywide "busiest right now" heatmap.
- [ ] **Incident detection.** Flag frozen traffic (the same cars in the same spots across frames) and emergency-light activity.
- [ ] **Timelapse recorder.** Save frames from pinned cameras and stitch them into a video.
- [ ] **Visual modes.** Night-vision, thermal-style false color, and an "enhance" filter for dark feeds.
- [ ] **Desktop app.** A standalone app window and a packaged `.exe`.

---

## Data, credits & responsible use

- **Camera feeds:** [NYC Department of Transportation](https://www.nyc.gov/html/dot/html/motorist/atis.shtml) public traffic cameras via `webcams.nyctmc.org`. These are public, live-only feeds; DOT states it does not record footage. Cameras may be repositioned by DOT staff or go offline for maintenance.
- **Basemap tiles:** © Esri. Fallback: © OpenStreetMap contributors.
- **Map library:** [Leaflet](https://leafletjs.com/) (BSD-2-Clause).

CamGrid is an independent personal and educational project and is **not affiliated with or endorsed by NYC DOT**. Be a good neighbor to the city's servers: the default refresh rate is intentionally modest, and the camera list is cached. Please don't crank polling up across hundreds of feeds at once.

## License

[MIT](LICENSE) © 2026 Alex Popov
