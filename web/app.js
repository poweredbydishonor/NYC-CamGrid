'use strict';
const el = id => document.getElementById(id);
const map = L.map('map', {preferCanvas:true, zoomControl:false, minZoom:2, maxZoom:19}).setView([38.5,-96.4],4);
L.control.zoom({position:'bottomright'}).addTo(map);
const tiles = L.tileLayer('/tiles/base/{z}/{x}/{y}',{maxNativeZoom:16,maxZoom:19,attribution:'Tiles © Esri'}).addTo(map);
const labels = L.tileLayer('/tiles/labels/{z}/{x}/{y}',{maxNativeZoom:16,maxZoom:19}).addTo(map);
let tileErrors = 0;
tiles.on('tileerror', () => {
  if (++tileErrors === 6) {
    tiles.remove(); labels.remove();
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap contributors'}).addTo(map);
  }
});
const dots = L.layerGroup().addTo(map);
const boundsByState = new Map();
const byId = new Map();
let cameras = [], regions = {}, filtered = [], page = 0, region = '', group = null;
let workspaceTab='camera', routeCameras=null;
let stillMode = false;
let current = null, ring = null, stopViewer = null, pins = [], wallOpen = true, wallStops = [], patrol = null;
const pageSize = 12;
const count = n => n.toLocaleString('en-US');
const coord = c => c.lat !== null && c.lon !== null;
const textNode = (tag, text) => {const n=document.createElement(tag); n.textContent=text; return n;};
const label = c => c.kind==='hls'?'Video':c.kind==='link'?'Publisher player':'Snapshot';

function renderMap() {
  dots.clearLayers();
  const bounds = map.getBounds().pad(.08), zoom = map.getZoom(), cells = new Map();
  const cellSize = zoom >= 15 ? 10 : zoom >= 11 ? 30 : 54;
  const plotted=workspaceTab==='route' && routeCameras ? (el('camLayer').checked?routeCameras:[]) : filtered;
  for (const c of plotted) {
    if (!coord(c) || !bounds.contains([c.lat,c.lon])) continue;
    const p = map.project([c.lat,c.lon],zoom);
    const key = Math.floor(p.x/cellSize)+','+Math.floor(p.y/cellSize);
    if (!cells.has(key)) cells.set(key,[]);
    cells.get(key).push(c);
  }
  for (const views of cells.values()) {
    const c = views[0];
    if (views.length===1) {
      const marker = L.circleMarker([c.lat,c.lon],{radius:5,weight:1,color:'#c4ffe3',fillColor:'#35c98a',fillOpacity:.95}).addTo(dots);
      marker.bindTooltip(textNode('span',c.name));
      marker.on('click',()=>openCamera(c));
    } else {
      const center = L.latLngBounds(views.map(c=>[c.lat,c.lon]));
      const icon = L.divIcon({className:'cluster',html:count(views.length),iconSize:[34,32]});
      L.marker(center.getCenter(),{icon,title:count(views.length)+' camera views'}).addTo(dots).on('click',()=>{
        if (zoom<17 && !center.getNorthEast().equals(center.getSouthWest())) {
          map.fitBounds(center,{maxZoom:zoom+3,padding:[35,35]});
        } else {
          if(workspaceTab==='route' && routeCameras){selectMapGroup(views);return;}
          group=views; page=0; listResults();
          el('controls').hidden=false; el('collapse').setAttribute('aria-expanded','true');
          el('collapse').textContent='−';
        }
      });
    }
  }
}
map.on('moveend',renderMap);
function listResults() {
  const rows=group || filtered;
  const start=page*pageSize;
  el('summary').textContent=count(rows.length)+' listed '+(rows.length===1?'view':'views')+(group?' at this location':region?' in '+region:' nationwide');
  el('find').disabled=!rows.some(c=>c.kind!=='link');
  const list=el('list'); list.replaceChildren();
  for (const c of rows.slice(start,start+pageSize)) {
    const b=textNode('button',c.name);
    const checked=recent.get(c.id);
    const last=checked && Date.now()-checked.time<120000 ? ({failed:' · unavailable on last try',image:' · snapshot received',hls:' · played here'})[checked.kind] : '';
    b.appendChild(textNode('small',c.state+' · '+label(c)+(last||'')));
    b.onclick=()=>openCamera(c,true); list.appendChild(b);
  }
  if (!rows.length) list.appendChild(textNode('p','No matching cameras.'));
  el('prev').disabled=page===0; el('next').disabled=start+pageSize>=rows.length;
  el('page').textContent=rows.length?count(start+1)+'–'+count(Math.min(start+pageSize,rows.length)):'';
}
function filter() {
  stopFinding();
  const kind=el('kind').value;
  const term=el('query').value.trim().toLowerCase(), area=el('borough').value;
  filtered=cameras.filter(c=>(!kind||c.kind===kind) && (!region||c.state===region) && (!area||c.area===area) && (!term||c.search.includes(term)));
  group=null; page=0; listResults(); renderMap();
}
function chooseRegion(value) {
  region=value; el('region').value=value; el('query').value=''; el('borough').value='';
  el('boroughs').hidden=region!=='New York';
  document.querySelectorAll('[data-region]').forEach(b=>b.classList.toggle('active',b.dataset.region===value));
  const a=el('regionLink'); a.hidden=!value;
  if (value) {a.href=regions[value][1]; a.textContent='Open '+value+' agency map ↗';}
  const note=el('coverageNote');
  const notes={Alaska:'Alaska 511 publishes individual road snapshots. Choose a view or find a working feed.',Ohio:'OHGO publishes road snapshots and updates them about every five seconds.',Arkansas:'Additional statewide cameras are on IDrive Arkansas, courtesy of the Arkansas Department of Transportation.',
    Wyoming:'WYDOT views without published coordinates appear in the camera list.',
    'District of Columbia':'TrafficView snapshots timed out during testing.'};
  note.textContent=notes[value]||''; note.hidden=!note.textContent;
  filter();
  if (!value) map.setView([38.5,-96.4],4);
  else if (value==='Alaska') map.setView([63,-151],4);
  else if (boundsByState.has(value)) map.fitBounds(boundsByState.get(value),{padding:[34,34],maxZoom:11});
}
el('region').onchange=e=>chooseRegion(e.target.value);
document.querySelectorAll('[data-region]').forEach(b=>b.onclick=()=>chooseRegion(b.dataset.region));
el('kind').onchange=filter;el('query').oninput=filter; el('borough').onchange=filter;
el('query').onkeydown=e=>{if(e.key==='Enter') el('list').querySelector('button')?.click();};
el('prev').onclick=()=>{page--;listResults();}; el('next').onclick=()=>{page++;listResults();};
el('collapse').onclick=()=>{const show=el('controls').hidden;el('controls').hidden=!show;el('collapse').textContent=show?'−':'+';el('collapse').setAttribute('aria-expanded',String(show));};

const recent = new Map();
let cancelFind = null;

function media(box,c,stillOnly=false,onResult=()=>{}) {
  box.replaceChildren();
  const status=textNode('span','Connecting…');
  status.className='signal';
  box.append(status);
  let stopped=false, poll, watchdog, hls, video, request, objectURL, image;
  function report(kind) {
    if(stopped) return;
    recent.set(c.id,{kind,time:Date.now()});
    onResult(kind);
  }
  function stopVideo() {
    clearInterval(watchdog);
    if(!video) return;
    const old=video;
    video=null;
    old.onerror=old.ontimeupdate=old.onpause=old.onplay=null;
    if(hls){hls.destroy();hls=null;}
    old.pause();old.removeAttribute('src');old.load();old.remove();
  }
  function snapshots(reason='') {
    stopVideo();
    if(stopped || image) return;
    image=new Image();image.alt=c.name;
    const prefix=reason?'Video unavailable · ':'';
    status.textContent=prefix+'Fetching snapshot…';
    let digest='',changedAt='';
    async function next() {
      request=new AbortController();
      try {
        const response=await fetch('/img/'+c.id,{signal:request.signal,cache:'no-store'});
        if(!response.ok) {
          const message=await response.text();
          throw Error(message.length<90 && !message.includes('<') ? message : 'Snapshot request failed');
        }
        const nextDigest=response.headers.get('X-Frame-Digest');
        if(!nextDigest || nextDigest!==digest) {
          const url=URL.createObjectURL(await response.blob());
          const probe=new Image();probe.alt=c.name;probe.src=url;
          try {await probe.decode();} catch(error){URL.revokeObjectURL(url);throw Error('Browser could not decode snapshot');}
          if(stopped){URL.revokeObjectURL(url);return;}
          image.remove();image=probe;box.prepend(image);
          if(objectURL) URL.revokeObjectURL(objectURL);
          objectURL=url;digest=nextDigest;changedAt=new Date().toLocaleString();
          status.textContent=prefix+'Snapshot received '+changedAt;
        } else {
          status.textContent=prefix+'Checked '+new Date().toLocaleTimeString()+' · unchanged since '+changedAt;
        }
        report('image');
      } catch(error) {
        if(stopped) return;
        status.textContent=error.message+(changedAt?' · showing snapshot from '+changedAt:'');
        report('failed');
      } finally {
        if(!stopped) poll=setTimeout(next,c.agency==='Ohio'||(c.area&&c.agency==='New York')?5000:c.agency==='Alaska'?30000:15000);
      }
    }
    next();
  }
  function playVideo(native) {
    stopVideo();
    if(stopped) return;
    const v=document.createElement('video');
    video=v;v.muted=true;v.autoplay=true;v.playsInline=true;v.controls=true;box.prepend(v);
    let lastTime=null,lastMove=performance.now(),started=false,pausedByUser=false;
    function failed(message,tryNative=false) {
      if(stopped || video!==v) return;
      if(tryNative && !native && v.canPlayType('application/vnd.apple.mpegurl')){
        status.textContent='Trying browser player…';playVideo(true);return;
      }
      stopVideo();
      if(c.hasStill) snapshots(message);
      else {status.textContent=message;report('failed');}
    }
    v.ontimeupdate=()=>{
      if(stopped||video!==v||!v.videoWidth||v.paused||v.seeking) return;
      if(lastTime!==null && v.currentTime>lastTime){
        lastMove=performance.now();status.textContent='Playing video';
        if(!started){started=true;report('hls');}
      }
      lastTime=v.currentTime;
    };
    v.onpause=()=>{if(started){pausedByUser=true;status.textContent='Paused';}};
    v.onplay=()=>{pausedByUser=false;lastMove=performance.now();};
    v.onerror=()=>failed('Browser could not play video',true);
    function start(){
      if(stopped || video!==v)return;
      v.play().catch(error=>{
        if(video===v && error.name==='NotAllowedError'){
          pausedByUser=true;status.textContent='Press play to start';
        }
      });
    }
    watchdog=setInterval(()=>{
      if(pausedByUser || document.hidden)return;
      if(performance.now()-lastMove>22000)failed('Video stopped receiving frames');
      else if(started && performance.now()-lastMove>5000) status.textContent='Waiting for video frames…';
    },1000);
    const url='/stream/'+c.id;
    if(native){v.src=url;start();return;}
    if(!window.Hls || !Hls.isSupported()){
      if(v.canPlayType('application/vnd.apple.mpegurl')) playVideo(true);
      else failed('Browser does not support this video format');
      return;
    }
    hls=new Hls({enableWorker:false,lowLatencyMode:false});
    hls.on(Hls.Events.ERROR,(_,event)=>{
      if(!event.fatal || video!==v) return;
      const code=event.response?.code;
      const message=code===403?'Publisher restricted playback':code===404?'Publisher removed this feed':
        code===504?'Publisher timed out':code?'Video request failed (HTTP '+code+')':'Browser could not play video';
      failed(message,!code);
    });
    hls.on(Hls.Events.MANIFEST_PARSED,start);
    hls.loadSource(url);hls.attachMedia(v);
  }
  if(c.kind==='image'||stillOnly) snapshots();
  else if(c.kind==='link'){
    const link=textNode('a','Open publisher player ↗');
    link.href=c.publisher;link.target='_blank';link.rel='noopener noreferrer';box.prepend(link);status.textContent='Publisher player';
  } else playVideo(false);
  return ()=>{
    stopped=true;clearTimeout(poll);request?.abort();stopVideo();
    if(objectURL)URL.revokeObjectURL(objectURL);box.replaceChildren();
  };
}

function stopFinding() {
  if(cancelFind) cancelFind();
}

async function findFeed() {
  if(cancelFind){closeCamera();return;}
  const videosOnly=el('kind').value==='hls',scope=group||filtered;
  const pool=scope.filter(c=>c.kind!=='link');
  if(!pool.length)return;
  if(patrol)el('patrol').click();
  const now=Date.now();
  function rank(c) {
    const hit=recent.get(c.id);
    if(!hit || now-hit.time>120000)return 1;
    if(hit.kind==='failed' || (videosOnly&&hit.kind!=='hls'))return 2;
    return 0;
  }
  const choices=pool.map(c=>({c,rank:rank(c),random:Math.random()}))
    .sort((a,b)=>a.rank-b.rank||a.random-b.random);
  const sites=new Set(),sample=[];
  for(const {c} of choices){
    const site=coord(c)?[c.lat,c.lon].join(','):c.id;
    if(sites.has(site))continue;
    sites.add(site);sample.push(c);
    if(sample.length===8)break;
  }
  const msg=el('findStatus');
  let cancelled=false,finish;
  cancelFind=()=>{cancelled=true;finish?.(false);cancelFind=null;el('find').textContent='Find a working feed';msg.textContent='';};
  el('find').textContent='Stop search';
  for(const [i,c] of sample.entries()){
    msg.textContent='Trying '+(i+1)+' of '+sample.length+' · '+c.name;
    const ok=await new Promise(resolve=>{
      const timeout=setTimeout(()=>resolve(false),25000);
      finish=result=>{clearTimeout(timeout);resolve(result);};
      const complete=finish;
      openCamera(c,false,kind=>complete(kind==='hls'||(!videosOnly&&kind==='image')));
    });
    if(cancelled)return;
    if(ok){stopFinding();msg.textContent='Opened '+c.name;return;}
  }
  stopFinding();
  msg.textContent='No playable feed found in '+sample.length+' sampled sites. Try again or change your filters.';
}
el('find').onclick=findFeed;
function openCamera(c,zoom=false,onResult){
  if(!onResult)stopFinding();
  if(typeof markRouteStop==='function')markRouteStop(c.id);
  if(stopViewer)stopViewer();current=c;stillMode=false;el('viewer').hidden=false;
  el('format').hidden=!c.hasStill;el('format').textContent='Show snapshot';
  el('camName').textContent=c.name;el('mediaLabel').textContent=label(c);
  el('details').textContent=[c.state,c.area,c.agency!==c.state?'Published by '+c.agency:null,coord(c)?c.lat.toFixed(4)+', '+c.lon.toFixed(4):'Coordinates unavailable'].filter(Boolean).join(' · ');
  el('source').href=c.publisher;el('zoom').disabled=!coord(c);
  el('pin').textContent=pins.includes(c.id)?'Pinned ✓':'Pin to wall';
  stopViewer=media(el('viewMedia'),c,false,onResult);
  if(ring)ring.remove();ring=null;
  if(coord(c)){
    ring=L.circleMarker([c.lat,c.lon],{radius:10,color:'white',fill:false,weight:2,interactive:false}).addTo(map);
    if(zoom)map.setView([c.lat,c.lon],Math.max(map.getZoom(),14));
  }
}
function closeCamera(){if(typeof stopTour==='function')stopTour();stopFinding();if(stopViewer)stopViewer();stopViewer=null;current=null;el('viewer').hidden=true;if(ring)ring.remove();ring=null;}
el('close').onclick=closeCamera;
el('format').onclick=()=>{
  if(!current?.hasStill)return;
  stopFinding();
  stillMode=!stillMode;stopViewer();
  stopViewer=media(el('viewMedia'),current,stillMode);
  el('format').textContent=stillMode?'Show video':'Show snapshot';
  el('mediaLabel').textContent=stillMode?'Snapshot':label(current);
};
el('retry').onclick=()=>{if(current)openCamera(current);};
el('zoom').onclick=()=>{if(current&&coord(current))map.setView([current.lat,current.lon],17);};
function savePins(){try{localStorage.setItem('camgrid.wall',JSON.stringify(pins));}catch{}}
function renderWall(){
  wallStops.forEach(stop=>stop());wallStops=[];const grid=el('wallGrid');grid.replaceChildren();
  el('wallBtn').textContent='Wall ('+pins.length+')';el('wall').hidden=!wallOpen||pins.length===0;
  el('wallBtn').setAttribute('aria-expanded',String(!el('wall').hidden));
  if(el('wall').hidden)return;
  for(const id of pins){
    const c=byId.get(id);if(!c)continue;
    const tile=textNode('div','');tile.className='tile';
    const box=textNode('div','');box.className='media';
    const header=textNode('header',''),b=textNode('button',c.name),x=textNode('button','×');
    b.onclick=()=>openCamera(c,true);x.setAttribute('aria-label','Unpin '+c.name);
    x.onclick=()=>{pins=pins.filter(i=>i!==id);savePins();renderWall();if(current?.id===id)el('pin').textContent='Pin to wall';};
    header.append(b,x);tile.append(box,header);grid.append(tile);wallStops.push(media(box,c));
  }
}
el('pin').onclick=()=>{if(!current||pins.includes(current.id))return;pins.push(current.id);pins=pins.slice(-12);wallOpen=true;savePins();renderWall();el('pin').textContent='Pinned ✓';};
el('wallBtn').onclick=()=>{wallOpen=!wallOpen;renderWall();};
el('clear').onclick=()=>{pins=[];savePins();renderWall();el('pin').textContent='Pin to wall';};
el('patrol').onclick=()=>{
  if(patrol){clearInterval(patrol);patrol=null;}
  else{const go=()=>{const pool=group||filtered;if(pool.length)openCamera(pool[Math.floor(Math.random()*pool.length)],true);};go();patrol=setInterval(go,8000);}
  el('patrol').setAttribute('aria-pressed',String(!!patrol));
};
document.onkeydown=e=>{if(e.key==='Escape'){if(patrol)el('patrol').click();closeCamera();if(group)filter();}};

async function jsonFile(url){const r=await fetch(url);if(!r.ok)throw Error();return r.json();}
async function boot(){
  [cameras,regions]=await Promise.all([jsonFile('/cams'),jsonFile('/regions')]);
  const states=await jsonFile('/states.json');
  L.geoJSON(states,{interactive:false,style:{color:'#748a7c',fill:false,weight:1,opacity:.5},
    onEachFeature:(f,l)=>boundsByState.set(f.properties.name,l.getBounds())}).addTo(map);
  for(const name of Object.keys(regions).sort())el('region').add(new Option(name,name));
  for(const b of ['Bronx','Brooklyn','Manhattan','Queens','Staten Island'])el('borough').add(new Option(b,b));
  indexDirectory();
  try{pins=[...new Set(JSON.parse(localStorage.getItem('camgrid.wall')||'[]'))].filter(id=>byId.has(id)).slice(-12);}catch{}
  chooseRegion('');renderWall();
  document.dispatchEvent(new Event('directoryready'));
}
function indexDirectory(){
  byId.clear();const collator=new Intl.Collator('en',{numeric:true});
  cameras.sort((a,b)=>collator.compare(a.name,b.name));
  for(const c of cameras){c.search=[c.name,c.previousName,c.area,c.state,regions[c.state]?.[0]].filter(Boolean).join(' ').toLowerCase();byId.set(c.id,c);}

}
boot().catch(()=>{el('summary').textContent='Could not load the local camera directory. Refresh the page to retry.';});
