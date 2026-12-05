#!/usr/bin/env python3
"""
NYC CamGrid  --  live map of NYC DOT's public traffic cameras.

Run:   python NYC_CamGrid.py        (Windows: py NYC_CamGrid.py)
Then your browser opens http://127.0.0.1:8777 automatically.
No installs needed - standard-library Python 3 only. Ctrl+C to stop.

Data: NYC Department of Transportation public traffic cameras (webcams.nyctmc.org).
These are public, live-only feeds (still images refreshed every ~2 s); DOT does not record them.
"""
import http.server, http.client, json, queue, socketserver, threading, time, urllib.request, webbrowser, sys

PORT = 8777
LIST_URLS = ["https://webcams.nyctmc.org/api/cameras", "https://nyctmc.org/api/cameras"]
IMG_URLS  = ["https://webcams.nyctmc.org/api/cameras/{id}/image", "https://nyctmc.org/api/cameras/{id}/image"]
UA = {"User-Agent": "Mozilla/5.0 (CamGrid personal viewer)"}
IMG_HOST, IMG_HTTPS = "webcams.nyctmc.org", True
_pool = queue.Queue()
for _ in range(6): _pool.put(None)   # up to 6 kept-alive connections, reused across frames

def pooled_image(cid):
    conn = _pool.get()
    try:
        if conn is None:
            cls = http.client.HTTPSConnection if IMG_HTTPS else http.client.HTTPConnection
            conn = cls(IMG_HOST, timeout=8)
        conn.request("GET", f"/api/cameras/{cid}/image", headers=dict(UA, Connection="keep-alive"))
        r = conn.getresponse(); body = r.read()
        if r.status != 200: raise RuntimeError(f"status {r.status}")
        return body, r.getheader("Content-Type", "image/jpeg")
    except Exception:
        try: conn and conn.close()
        except Exception: pass
        conn = None
        raise
    finally:
        _pool.put(conn)
_cache = {"t": 0, "data": None}
_lock = threading.Lock()

def fetch(url, timeout=12):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get("Content-Type", "")

def camera_list():
    with _lock:
        if _cache["data"] and time.time() - _cache["t"] < 600:
            return _cache["data"]
        last = None
        for u in LIST_URLS:
            try:
                body, _ = fetch(u)
                data = json.loads(body)
                if isinstance(data, dict):  # tolerate {"cameras":[...]} style
                    data = next((v for v in data.values() if isinstance(v, list)), [])
                _cache.update(t=time.time(), data=data)
                return data
            except Exception as e:
                last = e
        raise RuntimeError(f"could not reach NYC DOT camera list: {last}")

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):  # keep the terminal quiet
        pass
    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        p = self.path.split("?")[0]
        try:
            if p in ("/", "/index.html"):
                return self.send(200, PAGE.encode(), "text/html; charset=utf-8")
            if p == "/cams":
                return self.send(200, json.dumps(camera_list()).encode(), "application/json")
            if p.startswith("/img/"):
                cid = p[5:].strip("/")
                if not cid.replace("-", "").isalnum():
                    return self.send(400, b"bad id", "text/plain")
                try:
                    body, ct = pooled_image(cid)
                    return self.send(200, body, ct or "image/jpeg")
                except Exception:
                    pass
                for u in IMG_URLS:
                    try:
                        body, ct = fetch(u.format(id=cid), timeout=8)
                        return self.send(200, body, ct or "image/jpeg")
                    except Exception:
                        continue
                return self.send(502, b"feed unavailable", "text/plain")
            self.send(404, b"not found", "text/plain")
        except Exception as e:
            self.send(500, str(e).encode(), "text/plain")

class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NYC CamGrid</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600;800&display=swap" rel="stylesheet">
<style>
:root{--bg:#04070b;--panel:rgba(7,12,18,.86);--line:rgba(61,255,168,.2);--line2:rgba(61,255,168,.45);--g:#3dffa8;--r:#ff3b54;--t:#cfe3d8;--m:#62806f;--mono:"JetBrains Mono",ui-monospace,Consolas,monospace}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--t);font-family:var(--mono);font-size:12px;overflow:hidden}
#map{position:fixed;inset:0;background:#05080c}
.leaflet-container{background:#05080c;font-family:var(--mono)}
.leaflet-control-attribution{background:rgba(0,0,0,.6)!important;color:#567!important;font-size:9px}
.leaflet-control-attribution a{color:#789!important}
.panel{position:fixed;background:var(--panel);border:1px solid var(--line);backdrop-filter:blur(6px);z-index:500}
.panel::before{content:"";position:absolute;top:-1px;left:-1px;width:12px;height:12px;border-top:2px solid var(--g);border-left:2px solid var(--g)}
.panel::after{content:"";position:absolute;bottom:-1px;right:-1px;width:12px;height:12px;border-bottom:2px solid var(--g);border-right:2px solid var(--g)}
#hud{top:12px;left:12px;width:290px;padding:14px}
h1{margin:0;font-size:16px;letter-spacing:4px;color:var(--g);font-weight:800}
.sub{color:var(--m);font-size:10.5px;margin-top:4px;letter-spacing:.5px}
.big{font-size:26px;font-weight:800;color:#fff;margin-top:10px}
.big small{font-size:11px;color:var(--m);font-weight:400;letter-spacing:1px}
.sec{font-size:10px;letter-spacing:2px;color:var(--m);margin:12px 0 6px}
#boros{display:flex;flex-wrap:wrap;gap:5px}
.chip{border:1px solid var(--line2);padding:3px 7px;cursor:pointer;user-select:none;font-size:10.5px}
.chip i{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:5px;vertical-align:0}
.chip.off{opacity:.3}
input{width:100%;background:rgba(0,0,0,.4);border:1px solid var(--line2);color:#fff;font-family:var(--mono);font-size:12px;padding:7px 9px;outline:none}
input:focus{border-color:var(--g)}
#res div{padding:4px 6px;cursor:pointer}#res div:hover{background:rgba(61,255,168,.1)}
button{background:rgba(61,255,168,.06);border:1px solid var(--line2);color:var(--t);font-family:var(--mono);font-size:11px;padding:6px 9px;cursor:pointer}
button:hover{border-color:var(--g);color:#fff}button.on{background:var(--g);color:#001a0d;font-weight:800}
.row{display:flex;gap:6px;flex-wrap:wrap}
.hint{color:#3e5a4a;font-size:10px;margin-top:10px;line-height:1.6}
#err{color:var(--r);margin-top:8px;display:none;line-height:1.5}
/* main feed viewer */
#viewer{top:12px;right:12px;width:min(560px,calc(100vw - 330px));padding:10px;display:none}
.feed{position:relative;background:#000;aspect-ratio:4/3;overflow:hidden;border:1px solid var(--line)}
.feed img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block;filter:contrast(1.08) saturate(.9);opacity:0}
.feed::after{content:"";position:absolute;inset:0;pointer-events:none;background:repeating-linear-gradient(0deg,rgba(0,0,0,.18) 0 1px,transparent 1px 3px);mix-blend-mode:multiply}
.feed .ov{position:absolute;left:8px;right:8px;top:6px;display:flex;justify-content:space-between;font-size:11px;font-weight:600;color:#fff;text-shadow:0 0 4px #000,0 0 2px #000;pointer-events:none;z-index:2}
.feed .bot{top:auto;bottom:6px}
.rec{color:var(--r)}.rec b{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--r);margin-right:5px;animation:bl 1s infinite}
@keyframes bl{50%{opacity:.2}}
.feed .lost{position:absolute;inset:0;display:none;align-items:center;justify-content:center;color:var(--m);letter-spacing:3px;background:repeating-linear-gradient(45deg,#06090c 0 10px,#080c10 10px 20px);z-index:1}
#vname{font-size:14px;font-weight:800;color:#fff;margin:8px 0 2px}
#vmeta{color:var(--m);font-size:10.5px}
#vx{position:absolute;top:4px;right:9px;cursor:pointer;color:var(--m);font-size:18px;z-index:3}#vx:hover{color:#fff}
/* wall */
#wall{left:12px;right:12px;bottom:12px;padding:8px;display:none}
#wallgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:6px;max-height:34vh;overflow:auto}
#wallgrid .feed{cursor:pointer}
#wallgrid .x{position:absolute;right:5px;bottom:4px;z-index:3;color:#fff;cursor:pointer;font-size:14px;text-shadow:0 0 3px #000}
.camdot{filter:drop-shadow(0 0 4px rgba(61,255,168,.9))}
#loading{position:fixed;inset:0;z-index:999;background:var(--bg);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;color:var(--g);letter-spacing:4px}
#loading small{color:var(--m);letter-spacing:1px}
</style></head><body>
<div id="map"></div>
<div id="loading"><div>CAMGRID</div><small id="lmsg">connecting to NYC DOT camera network…</small></div>

<div id="hud" class="panel">
  <h1>CAMGRID // NYC</h1>
  <div class="sub">NYC DOT public traffic camera network</div>
  <div class="big"><span id="nOn">0</span> <small>CAMERAS ONLINE</small></div>
  <div class="sub" id="nAll"></div>
  <div class="sec">BOROUGHS</div><div id="boros"></div>
  <div class="sec">LOCATE</div>
  <input id="q" placeholder="street, bridge, intersection…" autocomplete="off" spellcheck="false">
  <div id="res"></div>
  <div class="sec">MODES</div>
  <div class="row"><button id="patrol">PATROL</button><button id="wallbtn">WALL (0)</button><button id="clearwall">CLEAR</button></div>
  <div id="err"></div>
  <div class="hint">click a dot → live feed · PIN adds it to the wall<br>PATROL auto-cycles random cameras · esc closes</div>
</div>

<div id="viewer" class="panel">
  <div id="vx">×</div>
  <div class="feed" id="vfeed"><img alt=""><img alt=""><div class="lost">ACQUIRING SIGNAL…</div>
    <div class="ov"><span></span><span id="vid"></span></div>
    <div class="ov bot"><span><span class="rec"><b></b>LIVE</span> &nbsp;<span id="vtime"></span></span><span id="vcoord"></span></div></div>
  <div id="vname"></div><div id="vmeta"></div>
  <div class="row" style="margin-top:8px"><button id="pin">PIN TO WALL</button><button id="zoomto">ZOOM MAP</button></div>
</div>

<div id="wall" class="panel"><div id="wallgrid"></div></div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<script>
const BORO={'Manhattan':'#3dffa8','Brooklyn':'#46c8ff','Queens':'#ffb547','Bronx':'#ff5ca8','Staten Island':'#b388ff','Other':'#8fa39a'};
const pick=(o,ks)=>{for(const k of ks)if(o[k]!==undefined&&o[k]!==null&&o[k]!=='')return o[k];};
const map=L.map('map',{zoomControl:false,preferCanvas:true,attributionControl:true}).setView([40.735,-73.94],11);
// Basemap: Esri dark gray (no API key). If it fails to load, fall back to OpenStreetMap darkened with a CSS filter.
const ESRI='https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/';
let base=L.tileLayer(ESRI+'World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',{maxZoom:16,maxNativeZoom:16,attribution:'Tiles © Esri · cams: NYC DOT'}).addTo(map);
map.createPane('labels');map.getPane('labels').style.zIndex=350;map.getPane('labels').style.pointerEvents='none';
let labels=L.tileLayer(ESRI+'World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}',{maxZoom:19,maxNativeZoom:16,pane:'labels',opacity:.9}).addTo(map);
let tileErrs=0,switched=false;
base.on('tileerror',()=>{if(switched||++tileErrs<4)return;switched=true;map.removeLayer(base);map.removeLayer(labels);
  const osm=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap contributors · cams: NYC DOT'}).addTo(map);
  osm.getContainer().style.filter='invert(1) hue-rotate(180deg) brightness(.85) contrast(.9) saturate(.6)';});
map.setMaxZoom(19);
L.control.zoom({position:'bottomright'}).addTo(map);
let CAMS=[],markers=[],cur=null,wall=[],patrolT=null,feedT=null;
const $=id=>document.getElementById(id);
function ts(){return new Date().toLocaleTimeString('en-US',{hour12:false})+'  '+new Date().toISOString().slice(0,10);}
function src(c){return '/img/'+encodeURIComponent(c.id)+'?t='+Date.now();}
const PRE=new Map();   // camera id -> {u: objectURL, t: ms}  (frames prefetched on hover)
function prefetch(c){const p=PRE.get(c.id);if(p&&Date.now()-p.t<3000)return;
  fetch(src(c)).then(r=>r.ok?r.blob():Promise.reject()).then(b=>{const o=PRE.get(c.id);if(o)URL.revokeObjectURL(o.u);PRE.set(c.id,{u:URL.createObjectURL(b),t:Date.now()});}).catch(()=>{});}
function feedLoop(box,c){const L=box.querySelectorAll('img'),lost=box.querySelector('.lost');let front=0,busy=false,shown=false,last=null,stop=false;
  L.forEach(i=>{i.style.transition='none';i.style.opacity=0;i.removeAttribute('src');});lost.textContent='ACQUIRING SIGNAL…';lost.style.display='flex';
  const show=url=>{const nx=L[1-front],cur=L[front];nx.style.transition='none';nx.style.opacity=0;nx.style.zIndex=1;cur.style.zIndex=0;
    nx.onload=()=>{requestAnimationFrame(()=>{nx.style.transition='opacity .35s ease';nx.style.opacity=1;});
      setTimeout(()=>{cur.style.opacity=0;if(last&&last!==url)URL.revokeObjectURL(last);last=url;},400);};
    nx.src=url;front=1-front;shown=true;lost.style.display='none';};
  const p=PRE.get(c.id);if(p&&Date.now()-p.t<5000){show(p.u);PRE.delete(c.id);}   // instant first frame
  const tick=()=>{if(busy||stop)return;busy=true;
    fetch(src(c)).then(r=>r.ok?r.blob():Promise.reject()).then(b=>{if(!stop)show(URL.createObjectURL(b));})
      .catch(()=>{if(!shown){lost.textContent='SIGNAL LOST';lost.style.display='flex';}}).finally(()=>busy=false);};
  tick();const id=setInterval(tick,900);return {stop(){stop=true;clearInterval(id);}};}
async function boot(){
  let data;try{const r=await fetch('/cams');if(!r.ok)throw new Error(await r.text());data=await r.json();}
  catch(e){$('loading').style.display='none';$('err').style.display='block';$('err').textContent='Could not load the camera list: '+e.message+' — check your internet connection and rerun the script.';return;}
  CAMS=data.map((o,i)=>{const lat=+pick(o,['latitude','lat','Latitude']),lng=+pick(o,['longitude','lng','lon','Longitude']);
    let area=pick(o,['area','borough','Area','Borough'])||'Other';area=Object.keys(BORO).find(b=>String(area).toLowerCase().includes(b.toLowerCase().split(' ')[0]))||'Other';
    const online=pick(o,['isOnline','online','IsOnline']);
    return {id:String(pick(o,['id','Id','ID','cameraId'])),name:String(pick(o,['name','Name','title','location'])||'Camera '+i),lat,lng,area,online:online===undefined?true:(online===true||online==='true'||online===1)};})
    .filter(c=>isFinite(c.lat)&&isFinite(c.lng)&&c.lat>40&&c.lat<41.2&&c.id&&c.id!=='undefined');
  const counts={};CAMS.forEach(c=>counts[c.area]=(counts[c.area]||0)+1);
  $('nOn').textContent=CAMS.filter(c=>c.online).length;$('nAll').textContent=CAMS.length+' cameras mapped across the five boroughs';
  Object.keys(BORO).filter(b=>counts[b]).forEach(b=>{const d=document.createElement('span');d.className='chip';d.innerHTML=`<i style="background:${BORO[b]}"></i>${b} ${counts[b]}`;d.onclick=()=>{d.classList.toggle('off');applyFilter();};d.dataset.b=b;$('boros').appendChild(d);});
  CAMS.forEach(c=>{const m=L.circleMarker([c.lat,c.lng],{radius:4.5,color:BORO[c.area],weight:1.5,fillColor:BORO[c.area],fillOpacity:c.online?.85:.15,opacity:c.online?1:.35,className:'camdot'});
    m.bindTooltip(c.name,{direction:'top',offset:[0,-4],className:''});m.on('click',()=>open(c));m.on('mouseover',()=>prefetch(c));m.addTo(map);c.m=m;markers.push(m);});
  try{wall=JSON.parse(localStorage.getItem('camgrid.wall')||'[]').map(id=>CAMS.find(c=>c.id===id)).filter(Boolean);}catch(e){wall=[];}
  renderWall();$('loading').style.display='none';
  const rz=()=>{const z=map.getZoom();const r=z<=11?2.6:z<=13?3.6:z<=15?5:6.5;CAMS.forEach(c=>c.m.setRadius(r));};map.on('zoomend',rz);rz();
}
function applyFilter(){const off=new Set([...document.querySelectorAll('.chip.off')].map(d=>d.dataset.b));CAMS.forEach(c=>{if(off.has(c.area))map.removeLayer(c.m);else c.m.addTo(map);});}
let ring=null;
function open(c,fly){cur=c;$('viewer').style.display='block';$('vname').textContent=c.name;$('vid').textContent='CAM-'+c.id.slice(0,8).toUpperCase();
  $('vmeta').textContent=`${c.area} · ${c.online?'online':'reported offline'}`;$('vcoord').textContent=`${c.lat.toFixed(4)}, ${c.lng.toFixed(4)}`;
  if(feedT)feedT.stop();feedT=feedLoop($('vfeed'),c);
  if(ring)map.removeLayer(ring);ring=L.circleMarker([c.lat,c.lng],{radius:13,color:'#fff',weight:2,fill:false}).addTo(map);
  if(fly)map.flyTo([c.lat,c.lng],Math.max(map.getZoom(),15),{duration:1.2});$('pin').textContent=wall.includes(c)?'PINNED ✓':'PIN TO WALL';}
function closeV(){$('viewer').style.display='none';if(feedT){feedT.stop();feedT=null;}if(ring)map.removeLayer(ring);cur=null;}
$('vx').onclick=closeV;$('zoomto').onclick=()=>cur&&map.flyTo([cur.lat,cur.lng],17,{duration:1});
$('pin').onclick=()=>{if(!cur||wall.includes(cur))return;wall.push(cur);if(wall.length>12)wall.shift();saveWall();renderWall();$('pin').textContent='PINNED ✓';};
function saveWall(){try{localStorage.setItem('camgrid.wall',JSON.stringify(wall.map(c=>c.id)));}catch(e){}}
let wallTimers=[];
function renderWall(){wallTimers.forEach(t=>t.stop());wallTimers=[];const g=$('wallgrid');g.innerHTML='';$('wallbtn').textContent=`WALL (${wall.length})`;
  $('wall').style.display=wall.length&&!$('wallbtn').classList.contains('hide')?'block':'none';
  wall.forEach(c=>{const f=document.createElement('div');f.className='feed';f.innerHTML=`<img alt=""><img alt=""><div class="lost">SIGNAL LOST</div><div class="ov"><span class="rec"><b></b>${c.name.slice(0,28)}</span></div><span class="x">×</span>`;
    f.onclick=e=>{if(e.target.classList.contains('x')){wall=wall.filter(w=>w!==c);saveWall();renderWall();return;}open(c,true);};
    g.appendChild(f);wallTimers.push(feedLoop(f,c));});}
$('wallbtn').onclick=()=>{$('wallbtn').classList.toggle('hide');renderWall();};
$('clearwall').onclick=()=>{wall=[];saveWall();renderWall();};
$('patrol').onclick=()=>{if(patrolT){clearInterval(patrolT);patrolT=null;$('patrol').classList.remove('on');return;}$('patrol').classList.add('on');
  let nextCam=null;const pickCam=()=>{const off=new Set([...document.querySelectorAll('.chip.off')].map(d=>d.dataset.b));const pool=CAMS.filter(c=>c.online&&!off.has(c.area));return pool.length?pool[Math.random()*pool.length|0]:null;};
  const go=()=>{const c=nextCam||pickCam();if(c)open(c,true);nextCam=pickCam();setTimeout(()=>{if(patrolT&&nextCam)prefetch(nextCam);},5500);};go();patrolT=setInterval(go,8000);};
$('q').addEventListener('input',()=>{const q=$('q').value.trim().toLowerCase();const r=$('res');r.innerHTML='';if(q.length<2)return;
  CAMS.filter(c=>c.name.toLowerCase().includes(q)).slice(0,10).forEach(c=>{const d=document.createElement('div');d.textContent=c.name;d.onclick=()=>{open(c,true);r.innerHTML='';$('q').value='';};r.appendChild(d);});});
$('q').addEventListener('keydown',e=>{if(e.key==='Enter'){const f=$('res').firstChild;if(f)f.click();}});
addEventListener('keydown',e=>{if(e.key==='Escape'){if(document.activeElement===$('q'))$('q').blur();else closeV();}});
setInterval(()=>{$('vtime').textContent=ts();},500);
boot();
</script></body></html>"""

def main():
    try:
        srv = Server(("127.0.0.1", PORT), H)
    except OSError:
        print(f"Port {PORT} is busy - is CamGrid already running? Open http://127.0.0.1:{PORT}")
        sys.exit(1)
    url = f"http://127.0.0.1:{PORT}"
    print("CAMGRID // NYC")
    print("Fetching the NYC DOT camera list...")
    try:
        print(f"  {len(camera_list())} cameras found.")
    except Exception as e:
        print(f"  Warning: {e}\n  (the map will retry when it loads)")
    print(f"Serving at {url}  -  press Ctrl+C to stop.")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")

if __name__ == "__main__":
    main()
