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
  for (const c of filtered) {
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
  const list=el('list'); list.replaceChildren();
  for (const c of rows.slice(start,start+pageSize)) {
    const b=textNode('button',c.name);
    b.appendChild(textNode('small',c.state+' · '+label(c)));
    b.onclick=()=>openCamera(c,true); list.appendChild(b);
  }
  if (!rows.length) list.appendChild(textNode('p','No matching cameras.'));
  el('prev').disabled=page===0; el('next').disabled=start+pageSize>=rows.length;
  el('page').textContent=rows.length?count(start+1)+'–'+count(Math.min(start+pageSize,rows.length)):'';
}
function filter() {
  const term=el('query').value.trim().toLowerCase(), area=el('borough').value;
  filtered=cameras.filter(c=>(!region||c.state===region) && (!area||c.area===area) && (!term||c.search.includes(term)));
  group=null; page=0; listResults(); renderMap();
}
function chooseRegion(value) {
  region=value; el('region').value=value; el('query').value=''; el('borough').value='';
  el('boroughs').hidden=region!=='New York';
  document.querySelectorAll('[data-region]').forEach(b=>b.classList.toggle('active',b.dataset.region===value));
  const a=el('regionLink'); a.hidden=!value;
  if (value) {a.href=regions[value][1]; a.textContent='Open '+value+' agency map ↗';}
  const note=el('coverageNote');
  const notes={Arkansas:'Additional statewide cameras are on IDrive Arkansas, courtesy of the Arkansas Department of Transportation.',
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
el('query').oninput=filter; el('borough').onchange=filter;
el('query').onkeydown=e=>{if(e.key==='Enter') el('list').querySelector('button')?.click();};
el('prev').onclick=()=>{page--;listResults();}; el('next').onclick=()=>{page++;listResults();};
el('collapse').onclick=()=>{const show=el('controls').hidden;el('controls').hidden=!show;el('collapse').textContent=show?'−':'+';el('collapse').setAttribute('aria-expanded',String(show));};

function media(box,c,stillOnly=false) {
  box.replaceChildren(); const status=textNode('span','Connecting…'); status.className='signal';box.appendChild(status);
  let stopped=false, timer=null, hls=null, video=null, controller=null, objectURL=null, image=null;
  function stopVideo(){
    if(hls){hls.destroy();hls=null;}
    if(video){video.onplaying=null;video.onerror=null;video.pause();video.removeAttribute('src');video.load();video.remove();video=null;}
  }
  function snapshots(){
    if(stopped || image) return;
    stopVideo(); image=document.createElement('img');image.alt=c.name;box.prepend(image);
    let last='';
    async function next(){
      controller=new AbortController();
      try {
        const r=await fetch('/img/'+c.id,{signal:controller.signal});
        if (!r.ok) throw Error();
        const blob=await r.blob();
        if(stopped) return;
        const url=URL.createObjectURL(blob);
        const probe=new Image();probe.src=url;
        try{await probe.decode();}catch(e){URL.revokeObjectURL(url);throw e;}
        if(stopped){URL.revokeObjectURL(url);return;}
        if(objectURL)URL.revokeObjectURL(objectURL);objectURL=url;image.src=url;
        last=new Date().toLocaleTimeString();status.textContent='Snapshot received '+last;
      } catch(e){if(!stopped)status.textContent=last?'Update failed · last received '+last:'Snapshot unavailable';}
      finally{if(!stopped)timer=setTimeout(next,c.agency==='New York'&&c.area?5000:15000);}
    }
    next();
  }
  if(c.kind==='image' || stillOnly) snapshots();
  else if(c.kind==='link'){
    const link=textNode('a','Open publisher player ↗');link.href=c.publisher;link.target='_blank';link.rel='noopener noreferrer';box.prepend(link);status.textContent='Publisher player';
  } else {
    video=document.createElement('video');video.muted=true;video.autoplay=true;video.playsInline=true;video.controls=true;box.prepend(video);
    function failed(){
      if(stopped)return;
      stopVideo();
      if(c.hasStill)snapshots();else status.textContent='Video unavailable · see publisher';
    }
    video.onplaying=()=>{status.textContent='Playing';};
    video.onerror=failed;
    const url='/stream/'+c.id;
    if(video.canPlayType('application/vnd.apple.mpegurl')) video.src=url;
    else if(window.Hls && Hls.isSupported()){
      hls=new Hls({enableWorker:false,lowLatencyMode:false,manifestLoadingMaxRetry:1,levelLoadingMaxRetry:1});
      hls.on(Hls.Events.ERROR,(_,e)=>{if(e.fatal)failed();});
      hls.loadSource(url);hls.attachMedia(video);
    } else failed();
  }
  return ()=>{stopped=true;clearTimeout(timer);if(controller)controller.abort();stopVideo();if(objectURL)URL.revokeObjectURL(objectURL);box.replaceChildren();};
}

function openCamera(c,zoom=false){
  if(stopViewer)stopViewer();current=c;stillMode=false;el('viewer').hidden=false;
  el('format').hidden=!c.hasStill;el('format').textContent='Show snapshot';
  el('camName').textContent=c.name;el('mediaLabel').textContent=label(c);
  el('details').textContent=[c.state,c.area,c.agency!==c.state?'Published by '+c.agency:null,coord(c)?c.lat.toFixed(4)+', '+c.lon.toFixed(4):'Coordinates unavailable'].filter(Boolean).join(' · ');
  el('source').href=c.publisher;el('zoom').disabled=!coord(c);
  el('pin').textContent=pins.includes(c.id)?'Pinned ✓':'Pin to wall';
  stopViewer=media(el('viewMedia'),c);
  if(ring)ring.remove();ring=null;
  if(coord(c)){
    ring=L.circleMarker([c.lat,c.lon],{radius:10,color:'white',fill:false,weight:2,interactive:false}).addTo(map);
    if(zoom)map.setView([c.lat,c.lon],Math.max(map.getZoom(),14));
  }
}
function closeCamera(){if(stopViewer)stopViewer();stopViewer=null;current=null;el('viewer').hidden=true;if(ring)ring.remove();ring=null;}
el('close').onclick=closeCamera;
el('format').onclick=()=>{
  if(!current?.hasStill)return;
  stillMode=!stillMode;stopViewer();
  stopViewer=media(el('viewMedia'),current,stillMode);
  el('format').textContent=stillMode?'Show video':'Show snapshot';
  el('mediaLabel').textContent=stillMode?'Snapshot':label(current);
};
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
  const collator=new Intl.Collator('en',{numeric:true});
  cameras.sort((a,b)=>collator.compare(a.name,b.name));
  for(const c of cameras){c.search=[c.name,c.area,c.state,regions[c.state]?.[0]].filter(Boolean).join(' ').toLowerCase();byId.set(c.id,c);}
  try{pins=[...new Set(JSON.parse(localStorage.getItem('camgrid.wall')||'[]'))].filter(id=>byId.has(id)).slice(-12);}catch{}
  chooseRegion('');renderWall();
}
boot().catch(()=>{el('summary').textContent='Could not load the local camera directory. Refresh the page to retry.';});
