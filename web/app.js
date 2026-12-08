'use strict';
const el = id => document.getElementById(id);
const map = L.map('map', {preferCanvas:true, zoomControl:false, zoomAnimation:false, minZoom:2, maxZoom:19}).setView([38.5,-96.4],4);
L.control.zoom({position:'bottomright'}).addTo(map);
addBaseMap(map);
const dots = L.layerGroup().addTo(map);
const publicCctvDots = L.layerGroup();
const boundsByState = new Map();
let stateGeometry=null;
const byId = new Map();
let cameras = [], regions = {}, filtered = [], page = 0, region = '', group = null;
let workspaceTab='camera', routeCameras=null;
let stillMode = false;
let current = null, ring = null, stopViewer = null, pins = [], wallOpen = true, wallStops = [], patrol = null;
const pageSize = 12;
const count = n => n.toLocaleString('en-US');
const coord = c => c.lat !== null && c.lon !== null;
const textNode = (tag, text) => {const n=document.createElement(tag); n.textContent=text; return n;};
const label = c => c.fl511Map ? (c.publisherVideo?'Video on FL511':'Camera on FL511') : c.parkName !== undefined ? 'Park webcam' : c.kind==='hls'?'Video':c.kind==='link'?'Publisher player':'Snapshot';

const cameraStyle = {
  hls:{color:'#36d991',name:'Video'}, image:{color:'#ff9d45',name:'Snapshot'},
  failed:{color:'#ff5865',name:'Playback unavailable'}, link:{color:'#aab9c7',name:'Publisher player'}
};
const enabledCameras = new Set(Object.keys(cameraStyle));
function cctvVisible(camera) {return Boolean(camera.publicCctv && el('publicCctv').checked);}
function cameraLayersVisible(camera) {return cctvVisible(camera) || (!camera.cctvOnly && el('trafficFeeds').checked);}
const recent = new Map();
function cameraKind(camera) {
  const result = recent.get(camera.id);
  return result && Date.now()-result.time < 120000 ? result.kind : camera.kind;
}
function cameraEnabled(camera) {
  return cameraLayersVisible(camera) && enabledCameras.has(cameraKind(camera));
}

function cameraCluster(views) {
  const counts = {};
  for (const c of views) {
    const kind = cameraKind(c);
    counts[kind] = (counts[kind] || 0) + 1;
  }
  const badge = textNode('span','');
  badge.className = 'clusterRing';
  let at = 0;
  const bands = [], descriptions = [];
  for (const [kind,total] of Object.entries(counts)) {
    const next = at + 100 * total/views.length;
    bands.push(cameraStyle[kind].color+' '+at+'% '+next+'%');
    descriptions.push(cameraStyle[kind].name+' '+count(total)); at=next;
  }
  badge.style.background = bands.length===1 ? cameraStyle[cameraKind(views[0])].color : 'conic-gradient('+bands.join(',')+')';
  badge.append(textNode('span',count(views.length)));
  return {icon:L.divIcon({className:'cameraCluster',html:badge,iconSize:[33,33]}),
    title:descriptions.join(' · ')};
}

function renderMap() {
  dots.clearLayers();publicCctvDots.clearLayers();
  if(el('publicCctv').checked) publicCctvDots.addTo(map); else publicCctvDots.remove();
  const bounds = map.getBounds().pad(.08), zoom = map.getZoom(), cells = new Map();
  const cellSize = zoom >= 15 ? 10 : zoom >= 11 ? 30 : 54;
  const plotted=workspaceTab==='route' && routeCameras ? (el('camLayer').checked?routeCameras:[]) : filtered;
  for (const c of plotted) {
    if (!cameraEnabled(c) || !coord(c) || !bounds.contains([c.lat,c.lon])) continue;
    const p = map.project([c.lat,c.lon],zoom);
    const key = (cctvVisible(c)?'cctv:':'traffic:')+Math.floor(p.x/cellSize)+','+Math.floor(p.y/cellSize);
    if (!cells.has(key)) cells.set(key,[]);
    cells.get(key).push(c);
  }
  for (const views of cells.values()) {
    const c = views[0], publicFeed=cctvVisible(c);
    const layer=publicFeed?publicCctvDots:dots;
    if (views.length===1) {
      const style=cameraStyle[cameraKind(c)];
      const angles=CameraSymbols.bearings({facing:c.facing});
      const tip=c.name+' · '+style.name+(angles.length?' · '+CameraSymbols.caption(angles):'');
      const marker=L.marker([c.lat,c.lon],{icon:CameraSymbols.icon(cameraKind(c),angles),
        title:c.name,alt:tip,zIndexOffset:publicFeed?200:0});
      marker.addTo(layer).bindTooltip(textNode('span',tip));
      marker.on('click',()=>selectCamera(c));
    } else {
      const center = L.latLngBounds(views.map(c=>[c.lat,c.lon]));
      const options = cameraCluster(views);
      L.marker(center.getCenter(),{...options,zIndexOffset:publicFeed?200:0}).addTo(layer).on('click',()=>{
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
  const floridaOnly=rows.length>0 && rows.every(c=>c.fl511Map);
  el('find').disabled=!floridaOnly && (!rows.some(c=>c.kind!=='link') || el('kind').value==='publisherVideo');
  if(!cancelFind)el('find').textContent=floridaOnly?'Open an FL511 camera':'Find a working feed';
  const list=el('list'); list.replaceChildren();
  for (const c of rows.slice(start,start+pageSize)) {
    const b=textNode('button',c.name);
    const swatch=document.createElement('i');swatch.className='key '+cameraKind(c);
    b.prepend(swatch);
    const checked=recent.get(c.id);
    const last=checked && Date.now()-checked.time<120000 ? ({failed:' · unavailable on last try',image:' · snapshot received',hls:' · played here'})[checked.kind] : '';
    b.appendChild(textNode('small',c.state+' · '+(cctvVisible(c)?c.publicCctv+' · ':'')+label(c)+(last||'')));
    b.onclick=()=>selectCamera(c,true); list.appendChild(b);
  }
  if (!rows.length) list.appendChild(textNode('p','No matching cameras.'));
  el('prev').disabled=page===0; el('next').disabled=start+pageSize>=rows.length;
  el('page').textContent=rows.length?count(start+1)+'–'+count(Math.min(start+pageSize,rows.length)):'';
}
function updateCameraRows(reset) {
  const kind=el('kind').value;
  const term=el('query').value.trim().toLowerCase(), area=el('borough').value;
  filtered=cameras.filter(c=>cameraEnabled(c) && (!kind||cameraKind(c)===kind||(kind==='publisherVideo'&&c.publisherVideo)) && (!region||c.state===region) && (!area||c.area===area) && (!term||c.search.includes(term)));
  if(reset){group=null;page=0;}
  else {if(group)group=group.filter(cameraEnabled);page=Math.min(page,Math.max(0,Math.ceil((group||filtered).length/pageSize)-1));}
  listResults();renderMap();
}
function filter(){stopFinding();updateCameraRows(true);}
let paintPending=false;
function repaintCameraStatus(){
  if(paintPending)return;
  paintPending=true;
  requestAnimationFrame(()=>{paintPending=false;updateRouteSelection();updateCameraRows(false);});
}
function expireCameraStatus(){
  let changed=false;
  for(const [id,hit] of recent)if(Date.now()-hit.time>=120000){recent.delete(id);changed=true;}
  if(changed)repaintCameraStatus();
}
setInterval(expireCameraStatus,15000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)expireCameraStatus();});
function chooseRegion(value) {
  region=value; el('region').value=value; el('query').value=''; el('borough').value='';
  el('boroughs').hidden=region!=='New York';
  document.querySelectorAll('[data-region]').forEach(b=>b.classList.toggle('active',b.dataset.region===value));
  const a=el('regionLink'); a.hidden=!value;
  if (value) {a.href=regions[value][1]; a.textContent='Open '+value+' agency map ↗';}
  const note=el('coverageNote');
  const notes={Florida:'Choose a camera to open the official FL511 map. Use Video on publisher site to filter for cameras that offer video.',Alaska:'Alaska 511 publishes individual road snapshots. Choose a view or find a working feed.',Ohio:'OHGO publishes road snapshots and updates them about every five seconds.',Arkansas:'Additional statewide cameras are on IDrive Arkansas, courtesy of the Arkansas Department of Transportation.',
    Wyoming:'WYDOT views without published coordinates appear in the camera list.',
    'District of Columbia':'TrafficView snapshots timed out during testing.'};
  note.textContent=notes[value]||''; note.hidden=!note.textContent;
  filter();
  document.dispatchEvent(new CustomEvent('regionchange',{detail:value}));
  if (!value) map.setView([38.5,-96.4],4,{animate:false});
  else if (value==='Alaska') map.setView([63,-151],4,{animate:false});
  else if (boundsByState.has(value)) map.fitBounds(boundsByState.get(value),{padding:[34,34],maxZoom:11,animate:false});
}
el('region').onchange=e=>chooseRegion(e.target.value);
document.querySelectorAll('[data-region]').forEach(b=>b.onclick=()=>chooseRegion(b.dataset.region));
el('kind').onchange=filter;el('query').oninput=filter; el('borough').onchange=filter;
el('query').onkeydown=e=>{if(e.key==='Enter') el('list').querySelector('button')?.click();};
el('prev').onclick=()=>{page--;listResults();}; el('next').onclick=()=>{page++;listResults();};
el('collapse').onclick=()=>{const show=el('controls').hidden;el('controls').hidden=!show;el('collapse').textContent=show?'−':'+';el('collapse').setAttribute('aria-expanded',String(show));};

let cancelFind = null;

function media(box,c,stillOnly=false,onResult=()=>{}) {
  box.replaceChildren();
  const status=textNode('span','Connecting…');
  status.className='signal';
  box.append(status);
  let stopped=false, poll, watchdog, hls, video, request, objectURL, image;
  function report(kind) {
    if(stopped) return;
    const last=recent.get(c.id);
    recent.set(c.id,{kind,time:Date.now()});
    if(!last || last.kind!==kind || Date.now()-last.time>=120000)repaintCameraStatus();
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
        if(!stopped) poll=setTimeout(next,(c.publicCctv || c.agency==='Florida')?60000:c.agency==='Ohio'||(c.area&&c.agency==='New York')?5000:c.agency==='Alaska'?30000:15000);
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
  function publisherLink(message='Publisher player', title='Open publisher player ↗') {
    const link=textNode('a',title);
    link.href=c.publisher;link.target='_blank';link.rel='noopener noreferrer';box.prepend(link);
    status.textContent=message;
  }
  async function startParkView() {
    request = new AbortController();
    try {
      const response = await fetch('/park-player/'+encodeURIComponent(c.id),{signal:request.signal});
      if (!response.ok) throw Error('Player unavailable');
      const player = await response.json();
      if (stopped) return;
      if (player.kind==='offline') {
        publisherLink('Publisher reports this webcam is offline');report('failed');return;
      }
      if (player.kind==='image') {snapshots();return;}
      if (player.kind==='embed' && /^[a-zA-Z0-9_-]{11}$/.test(player.videoId)) {
        const frame=document.createElement('iframe');
        frame.src='https://www.youtube-nocookie.com/embed/'+player.videoId;
        frame.title=c.name;frame.allowFullscreen=true;frame.allow='encrypted-media; picture-in-picture';
        frame.referrerPolicy='strict-origin-when-cross-origin';
        box.prepend(frame);status.textContent='Publisher player';return;
      }
    } catch {if(stopped)return;}
    publisherLink();
  }
  if(c.fl511Map){
    if(box.id==='viewMedia' && Number.isFinite(c.lat) && Number.isFinite(c.lon)){
      const frame=document.createElement('iframe');
      const query=new URLSearchParams({lat:c.lat,lng:c.lon,zoom:16,layers:'Cameras',size:2});
      frame.src='https://fl511.com/Map/EmbeddedMap?'+query;
      frame.title='FL511 traffic cameras near '+c.name;
      frame.allowFullscreen=true;
      frame.referrerPolicy='strict-origin-when-cross-origin';
      box.classList.add('fl511Map');
      box.prepend(frame);
      status.textContent=c.publisherVideo?'Select the camera in the FL511 map, then choose Show Video if offered.':'Select the camera in the FL511 map to view its latest image.';
    }else{
      publisherLink('Official Florida 511 viewer','Open this camera on FL511 ↗');
    }
  }
  else if(c.parkName !== undefined) startParkView();
  else if(c.kind==='image'||stillOnly) snapshots();
  else if(c.kind==='link') publisherLink();
  else playVideo(false);
  return ()=>{
    stopped=true;clearTimeout(poll);request?.abort();stopVideo();
    if(objectURL)URL.revokeObjectURL(objectURL);box.replaceChildren();box.classList.remove('fl511Map');
  };
}

function stopFinding() {
  if(cancelFind) cancelFind();
}

async function findFeed() {
  if(cancelFind){closeCamera();return;}
  const videosOnly=el('kind').value==='hls',scope=group||filtered;
  if(scope.length && scope.every(c=>c.fl511Map)){openCamera(scope[0],true);return;}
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
  if(typeof showLayerPanel==='function')showLayerPanel(false);
  if(!onResult)stopFinding();
  if(typeof markRouteStop==='function')markRouteStop(c.id);
  if(stopViewer)stopViewer();current=c;stillMode=false;el('viewer').hidden=false;
  el('format').hidden=!c.hasStill;el('format').textContent='Show snapshot';
  el('camName').textContent=c.name;el('mediaLabel').textContent=label(c);
  const position=coord(c) ? (c.publicCctv?'Published location '+c.lat+', '+c.lon:c.lat.toFixed(4)+', '+c.lon.toFixed(4)) : 'Coordinates unavailable';
  el('details').textContent=[c.state,c.area,c.parkName,c.publicCctv?'Published by '+c.publicCctv:c.agency!==c.state?'Published by '+c.agency:null,position].filter(Boolean).join(' · ');
  el('cameraFacing').textContent='Reported facing · '+CameraSymbols.caption(CameraSymbols.bearings({facing:c.facing}))+(c.roadDirection?' · Roadway '+c.roadDirection:'');
  el('addCameraStop').disabled=!coord(c);
  el('addCameraStop').hidden=workspaceTab!=='camera';
  el('source').textContent=c.fl511Map?'Open this camera on FL511 ↗':'Open publisher ↗';
  el('source').classList.toggle('publisherVideo',Boolean(c.fl511Map));
  el('source').href=c.publisher;el('zoom').disabled=!coord(c);
  el('pin').textContent=pins.includes(c.id)?'Pinned ✓':'Pin to wall';
  stopViewer=media(el('viewMedia'),c,false,onResult);
  if(ring)ring.remove();ring=null;
  if(coord(c)){
    ring=L.circleMarker([c.lat,c.lon],{radius:10,color:'white',fill:false,weight:2,interactive:false}).addTo(map);
    if(zoom)map.setView([c.lat,c.lon],Math.max(map.getZoom(),14),{animate:false});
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
  const visiblePins=pins.filter(id=>byId.has(id) && cameraEnabled(byId.get(id)));
  el('wallBtn').textContent='Wall ('+pins.length+')';el('wall').hidden=!wallOpen||!visiblePins.length;
  el('wallBtn').setAttribute('aria-expanded',String(!el('wall').hidden));
  if(el('wall').hidden)return;
  for(const id of visiblePins){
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
document.onkeydown=e=>{if(e.key==='Escape' && el('mapLayers').hidden){if(patrol)el('patrol').click();closeCamera();if(group)filter();}};

async function jsonFile(url){const r=await fetch(url);if(!r.ok)throw Error();return r.json();}

const compassPoints = ['N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW'];
function compassHeading(degrees) {
  return compassPoints[Math.round(degrees / 22.5) % 16]+' ('+Number(degrees.toFixed(1))+'°)';
}
function readerFacing(properties) {
  return CameraSymbols.caption(CameraSymbols.bearings(properties || {}));
}

function nodePopup(properties) {
  const fields = document.createElement('dl');
  fields.className = 'nodePopup';
  for (const [key, label] of [['brand','Brand'], ['operator','Operator'],
    ['surveillanceZone','Surveillance zone'], ['direction','Direction']]) {
    const value = key==='direction' ? readerFacing(properties) : properties?.[key];
    fields.append(textNode('dt', label), textNode('dd', value == null || value === '' ? '—' : value));
  }
  return fields;
}

async function loadUsNodes() {
  const toggle = el('usNodesLayer'), status = el('usNodesStatus');
  const data = await jsonFile('./us-nodes.geojson');
  const pane = map.createPane('us-nodes');
  const renderer = L.canvas({pane:'us-nodes'});
  renderer._updateCircle = CameraSymbols.paintReader;
  const style = {renderer, pane:'us-nodes', interactive:false, radius:14,
    fillColor:'#8b5cf6', color:'#ffffff', weight:1, fillOpacity:0.85};
  const nodes = L.geoJSON(data, {
    attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
    pointToLayer: (feature, latlng) => L.circleMarker(latlng, style)
  });
  const markers = nodes.getLayers();
  nodes.bindPopup(marker => nodePopup(marker.feature.properties));

  function setVisible() {
    pane.hidden = !toggle.checked;
    if (toggle.checked) nodes.addTo(map);
    else {nodes.closePopup();nodes.remove();}
  }
  toggle.addEventListener('change', setVisible);
  setVisible();
  status.textContent = '';

  // The transparent canvas must pass clicks between dots through to the other layers.
  const container = map.getContainer();
  container.addEventListener('click', event => {
    if (!toggle.checked || container.classList.contains('picking') || map.dragging.moved() || map.boxZoom.moved()) return;
    if (event.target !== container && event.target.tagName !== 'CANVAS') return;
    const point = map.mouseEventToContainerPoint(event);
    const radius = CameraSymbols.readerSize(map.getZoom()) + 2;
    const pad = L.point(radius + 1, radius + 1);
    const bounds = L.latLngBounds(map.containerPointToLatLng(point.subtract(pad)),
      map.containerPointToLatLng(point.add(pad)));
    // Last drawn wins when multiple dots overlap.
    for (let i = markers.length - 1; i >= 0; i--) {
      const marker = markers[i], latlng = marker.getLatLng();
      if (bounds.contains(latlng) && map.latLngToContainerPoint(latlng).distanceTo(point) <= radius) {
        if (selectingCameraStops()) {
          const props=marker.feature.properties || {};
          addCameraStop({name:[props.brand,props.operator].filter(Boolean).join(' · ') || 'Reader location',
            lat:latlng.lat,lon:latlng.lng});
        } else marker.fire('click', {latlng, originalEvent:event}, true);
        event.stopPropagation();
        return;
      }
    }
  }, true);
}

loadUsNodes().catch(() => {
  el('usNodesLayer').checked = false;
  el('usNodesLayer').disabled = true;
  el('usNodesStatus').textContent = 'Could not load reader locations. Refresh to retry.';
});
async function boot(){
  [cameras,regions]=await Promise.all([jsonFile('/cams'),jsonFile('/regions')]);
  const states=await jsonFile('/states.json');stateGeometry=states;
  L.geoJSON(states,{interactive:false,style:{color:'#748a7c',fill:false,weight:1,opacity:.5},
    onEachFeature:(f,l)=>boundsByState.set(f.properties.name,l.getBounds())}).addTo(map);
  for(const name of Object.keys(regions).sort())el('region').add(new Option(name,name));
  for(const b of ['Bronx','Brooklyn','Manhattan','Queens','Staten Island'])el('borough').add(new Option(b,b));
  indexDirectory();
  try{const aliases=new Map(cameras.flatMap(c=>(c.aliases||[]).map(id=>[id,c.id])));pins=[...new Set(JSON.parse(localStorage.getItem('camgrid.wall')||'[]').map(id=>aliases.get(id)||id))].filter(id=>byId.has(id)).slice(-12);}catch{}
  chooseRegion('');renderWall();
  document.dispatchEvent(new Event('directoryready'));
}
function updateCctvDirectory() {
  const sources = new Map();
  let total=0;
  for(const c of cameras) if(c.publicCctv) {
    total++;sources.set(c.publicCctv,(sources.get(c.publicCctv)||0)+1);
  }
  const select=el('cctvPublisher'),previous=select.value;
  select.replaceChildren(new Option('All public CCTV',''));
  for(const [name,n] of [...sources].sort(([a],[b])=>a.localeCompare(b))){
    select.add(new Option(name+' ('+count(n)+')',name));
  }
  if(sources.has(previous))select.value=previous;
  el('cctvCount').textContent=count(total)+' publisher-mapped views. Select a camera to open its feed.';
  el('browseCctv').disabled=!total;
}
function indexDirectory(){
  byId.clear();const collator=new Intl.Collator('en',{numeric:true});
  cameras.sort((a,b)=>collator.compare(a.name,b.name));
  for(const c of cameras){c.search=[c.name,c.previousName,c.area,c.state,regions[c.state]?.[0],c.parkName,c.publicCctv,c.publicCctv?'Public CCTV':''].filter(Boolean).join(' ').toLowerCase();byId.set(c.id,c);}
  updateCctvDirectory();
}
boot().catch(()=>{el('summary').textContent='Could not load the local camera directory. Refresh the page to retry.';});
