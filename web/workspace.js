'use strict';
const roadLayer=L.layerGroup(), workMarkers=L.layerGroup(), weatherMarkers=L.layerGroup();
const routePageSize=15;
const tripTracker=createTripTracker();
let tour=null;
let trip=null, tripNotes=[], routePage=0, activeStop=-1, routeRequest=0, inventoryRequest=0;
let routeStops=[];
let matched=new Map(), saved=[], savedId=null, conditionsFor={}, pendingConditions=new Set();
let renewing=null;
let directoryVersion='', directoryPolling=false, inventoryDue=0, conditionsDue=0;
try {saved=JSON.parse(localStorage.getItem('camgrid.routes')||'[]');if(!Array.isArray(saved))saved=[];}catch{}
const niceTime=value=>value?new Date(value).toLocaleString():'unknown';
const feature=(geometry,properties)=>({type:'Feature',geometry,properties});

async function api(name,body,signal) {
  const response=await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal});
  if(!response.ok){
    const text=await response.text();
    const error=Error(text.length<180 && !text.includes('<') ? text : 'Request failed (HTTP '+response.status+')');
    error.status=response.status;throw error;
  }
  return response.json();
}
function changeTab(tab) {
  endPicking();if(typeof showLayerPanel==='function')showLayerPanel(false);
  stopTour();stopFinding();if(patrol)el('patrol').click();
  if(workspaceTab==='route' && tab!=='route')tripTracker.stop();
  workspaceTab=tab;syncCameraPath();el('controls').hidden=false;
  el('collapse').textContent='−';el('collapse').setAttribute('aria-expanded','true');
  for(const [key,id] of [['camera','cameraTools'],['route','routeTools'],['sources','sourceTools']])el(id).hidden=tab!==key;
  document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tab===tab)));
  el('panelTitle').textContent={camera:'Camera directory',route:'Route planner',sources:'Data sources'}[tab];
  el('mapStatus').textContent=tab==='route'&&trip?'Driving route · © OpenStreetMap contributors / OSRM':'U.S. public cameras';
  if(tab==='sources'){refreshInventory();refreshDirectory();}
  if(tab==='route' && trip){if(Date.now()>=conditionsDue)refreshConditions();fitRoute();}
  syncLayers();renderMap();markRouteStop(current?.id);
}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>changeTab(b.dataset.tab));
function syncLayers() {
  const show=workspaceTab==='route' && !!trip;
  for(const [layer,enabled] of [[roadLayer,true],[workMarkers,el('workLayer').checked],[weatherMarkers,el('weatherLayer').checked]]){
    if(show&&enabled)layer.addTo(map);else layer.remove();
  }
}
for(const id of ['camLayer','workLayer','weatherLayer'])el(id).onchange=()=>{syncLayers();renderMap();};

function drawRoad(){
  roadLayer.clearLayers();
  const path=L.geoJSON(trip.geometry,{style:{color:'#85d9ff',weight:4,opacity:.9},interactive:false}).addTo(roadLayer);
  path.bringToBack();
  for(const [name,p,label] of [['Start',trip.start,'A'],['Destination',trip.end,'B']]){
    const icon=L.divIcon({className:'routeEndpoint',html:label,iconSize:[23,23]});
    L.marker([p.lat,p.lon],{icon,zIndexOffset:650,title:name+' · '+p.label}).bindTooltip(textNode('span',p.label)).addTo(roadLayer);
  }
  syncLayers();
}
function fitRoute(){
  if(!trip)return;
  const wide=window.innerWidth>740;
  map.fitBounds(L.geoJSON(trip.geometry).getBounds(),{paddingTopLeft:wide?[350,30]:[12,45],paddingBottomRight:[24,35],maxZoom:16,animate:false});
}
el('fit').onclick=fitRoute;
function updateRouteSelection(){
  if(!trip)return;
  const previous=routeStops[activeStop]?.id;
  routeStops=trip.stops.filter(stop=>{const c=byId.get(stop.id);return c && cameraEnabled(c);});
  matched=new Map(routeStops.map((stop,index)=>[stop.id,index]));
  routeCameras=routeStops.map(s=>byId.get(s.id));
  activeStop=matched.get(previous)??-1;
  routePage=Math.min(routePage,Math.max(0,Math.ceil(routeStops.length/routePageSize)-1));
  el('stopCount').textContent=routeStops.length===trip.stops.length?count(routeStops.length):count(routeStops.length)+' / '+count(trip.stops.length);
  if(!routeStops.length)stopTour();
  renderStops();markRouteStop(current?.id);
}
function renderStops() {
  if(!trip)return;
  const rows=el('stops');rows.replaceChildren();
  const start=routePage*routePageSize;
  for(let index=start;index<Math.min(routeStops.length,start+routePageSize);index++){
    const stop=routeStops[index],camera=byId.get(stop.id);
    if(!camera)continue;
    const row=textNode('button','');row.className='routeRow';row.classList.toggle('active',activeStop===index);
    const info=textNode('span',camera.name);
    info.append(textNode('small','Mile '+stop.mile.toFixed(1)+' · '+stop.offset.toFixed(2)+' mi from road · '+label(camera)));
    row.append(textNode('b',String(index+1)),info);row.onclick=()=>selectStop(index);rows.append(row);
  }
  if(!routeStops.length)rows.append(textNode('p',trip.stops.length?'Camera layers in this corridor are hidden.':'No mapped cameras in this corridor. Try a wider distance.'));
  el('sequence').disabled=!routeStops.length;
  el('prevStops').disabled=routePage===0;el('nextStops').disabled=start+routePageSize>=routeStops.length;
  el('stopPage').textContent=routeStops.length?count(start+1)+'–'+count(Math.min(routeStops.length,start+routePageSize)):'';
}
function selectStop(index){
  const s=routeStops[index],c=s&&byId.get(s.id);if(c)openCamera(c,true);
}
function markRouteStop(id) {
  const index=matched.get(id);
  el('stopNav').hidden=workspaceTab!=='route'||index===undefined;
  if(el('stopNav').hidden)return;
  activeStop=index;routePage=Math.floor(index/routePageSize);
  el('stopPosition').textContent=(index+1)+' / '+count(routeStops.length)+' · mile '+routeStops[index].mile.toFixed(1);
  el('prevCam').disabled=!index;el('nextCam').disabled=index===routeStops.length-1;
  renderStops();
}
function selectMapGroup(views){
  const first=views.map(c=>matched.get(c.id)).filter(i=>i!==undefined).sort((a,b)=>a-b)[0];
  if(first!==undefined)selectStop(first);
}
function stopTour(){
  clearInterval(tour);tour=null;
  el('sequence').textContent='Play sequence';el('sequence').setAttribute('aria-pressed','false');
}
el('sequence').onclick=()=>{
  if(tour){stopTour();return;}
  if(!routeStops.length)return;
  const first=activeStop<0||activeStop>=routeStops.length-1?0:activeStop;
  selectStop(first);
  el('sequence').textContent='Pause sequence';el('sequence').setAttribute('aria-pressed','true');
  tour=setInterval(()=>{
    if(document.hidden)return;
    if(activeStop>=routeStops.length-1){stopTour();return;}
    selectStop(activeStop+1);
  },15000);
};
el('prevCam').onclick=()=>selectStop(activeStop-1);el('nextCam').onclick=()=>selectStop(activeStop+1);
el('prevStops').onclick=()=>{routePage--;renderStops();};el('nextStops').onclick=()=>{routePage++;renderStops();};

let pickingEndpoint=null;
const mapElement=map.getContainer();
function endPicking(){
  if(!pickingEndpoint)return;
  const button=el(pickingEndpoint==='start'?'pickStart':'pickEnd');
  button.textContent='Pick on map';button.setAttribute('aria-pressed','false');
  mapElement.classList.remove('picking');pickingEndpoint=null;
  el('routeStatus').textContent=trip?trip.start.label+' → '+trip.end.label:'';
}
function setPickedPoint(point){
  const field=el(pickingEndpoint);
  field.value=point.lat.toFixed(6)+', '+point.lng.toFixed(6);
  field.dispatchEvent(new Event('input'));
  endPicking();
  field.focus();
  el('routeStatus').textContent='Map point selected. Choose Plan driving route when both locations are ready.';
}
for(const id of ['start','end']){
  const button=el(id==='start'?'pickStart':'pickEnd');
  button.onclick=()=>{
    const cancel=pickingEndpoint===id;endPicking();if(cancel)return;
    if(typeof showLayerPanel==='function')showLayerPanel(false);
    pickingEndpoint=id;button.textContent='Cancel';button.setAttribute('aria-pressed','true');
    mapElement.classList.add('picking');mapElement.focus();
    el('routeStatus').textContent='Select the '+(id==='start'?'starting point':'destination')+
      ' on the map. Keyboard: pan with arrows and press Enter at the center. Escape cancels.';
  };
}
mapElement.addEventListener('click',event=>{
  if(!pickingEndpoint || event.target.closest('.leaflet-control'))return;
  event.preventDefault();event.stopImmediatePropagation();
  setPickedPoint(map.mouseEventToLatLng(event));
},true);
document.addEventListener('keydown',event=>{
  if(!pickingEndpoint)return;
  if(event.key==='Escape'){event.preventDefault();endPicking();}
  if(event.key==='Enter' && event.target===mapElement){event.preventDefault();setPickedPoint(map.getCenter());}
},true);

const optionsFor={start:[],end:[]};
const acceptedEndpoint={start:null,end:null};
function clearChoices(id){el(id+'Choice').hidden=true;optionsFor[id]=[];el('plan').textContent='Plan driving route';}
for(const id of ['start','end'])el(id).oninput=()=>{acceptedEndpoint[id]=null;clearChoices(id);routeRequest++;el('plan').disabled=false;};
function inputValue(id){
  const select=el(id+'Choice');
  if(!select.hidden)return optionsFor[id][Number(select.value)];
  const value=el(id).value.trim();
  return acceptedEndpoint[id]?.label===value?acceptedEndpoint[id]:value;
}
function loadChoices(choices){
  for(const id of ['start','end']){
    const select=el(id+'Choice');optionsFor[id]=choices[id];select.replaceChildren();
    for(const [i,p] of choices[id].entries())select.add(new Option(p.label+(p.source?' · '+p.source:''),String(i)));
    select.hidden=false;
  }
  el('routeStatus').textContent='Review the suggested locations, then select Use selected locations.';
  el('plan').textContent='Use selected locations';
}
async function buildRoute(start,end,width,restore=null){
  endPicking();
  const seq=++routeRequest;
  el('plan').disabled=true;el('routeStatus').textContent='Finding the driving route…';
  try {
    const result=await api('route',{start,end,width});
    if(seq!==routeRequest)return;
    if(result.choices){loadChoices(result.choices);return;}
    tripTracker.stop();closeCamera();trip=result;routeStops=[];
    routePage=0;activeStop=-1;conditionsFor={};workMarkers.clearLayers();weatherMarkers.clearLayers();
    tripNotes=restore?.notes?.slice()||[];savedId=restore?.id||null;
    for(const id of ['start','end']){acceptedEndpoint[id]=trip[id];el(id).value=trip[id].label;clearChoices(id);}
    el('width').value=String(width);
    el('routeStatus').textContent=trip.start.label+' → '+trip.end.label;
    el('roadMiles').textContent=(trip.meters/1609.344).toLocaleString('en-US',{maximumFractionDigits:1});
    const mins=Math.round(trip.seconds/60);
    el('travelTime').textContent=mins>=60?Math.floor(mins/60)+'h '+mins%60+'m':mins+'m';
    updateRouteSelection();el('routeResults').hidden=false;
    el('mapStatus').textContent='Driving route · © OpenStreetMap contributors / OSRM';
    drawRoad();renderMap();fitRoute();renderStops();renderNotes();refreshConditions();
  }catch(error){if(seq===routeRequest)el('routeStatus').textContent=(trip?'Showing previous route. ':'')+error.message;}
  finally{if(seq===routeRequest)el('plan').disabled=false;}
}
el('routeForm').onsubmit=e=>{e.preventDefault();buildRoute(inputValue('start'),inputValue('end'),Number(el('width').value));};

function showConditions(kind,data){
  const box=el(kind+'Rows');box.replaceChildren();
  const layer=kind==='work'?workMarkers:weatherMarkers;layer.clearLayers();
  const title=kind==='work'?'Roadwork':'Weather alerts';
  box.append(textNode('h2',title+' · '+count(data.items.length)));
  const available=data.sources.filter(s=>s.received),failed=data.sources.filter(s=>s.stale);
  const stamp=available.map(s=>s.received).sort()[0];
  const coverage=kind==='weather'?data.points+' sampled route points':data.sources.map(s=>s.source).join(', ')||'No supported roadwork source along this route';
  box.append(textNode('p',coverage+(stamp?' · data received '+niceTime(stamp):'')+(failed.length?' · '+failed.length+' source checks unavailable':'')));
  if(!available.length && data.sources.length)box.append(textNode('p','Coverage unavailable for this check.'));
  for(const v of data.items){
    const row=textNode('details','');row.className='conditionRow';
    const heading=(kind==='work'?'Mile '+v.mile.toFixed(1):v.severity||'Alert')+' · '+v.name;
    row.append(textNode('summary',heading),textNode('p',v.detail||v.impact||v.name));
    if(v.expires)row.append(textNode('small','Published end · '+v.expires));
    box.append(row);
    L.circleMarker([v.lat,v.lon],{color:kind==='work'?'#ffbf70':'#e8a4ff',radius:6,fillOpacity:.8,weight:2})
      .bindPopup(textNode('div',heading+' · '+(v.detail||''))).addTo(layer);
  }
  syncLayers();
}
async function renewTrip(selected){
  if(renewing?.selected===selected)return renewing.promise;
  const promise=(async()=>{
    const result=await api('route',{start:selected.start,end:selected.end,width:selected.width});
    if(trip!==selected)return;
    tripTracker.refresh(result);trip=result;updateRouteSelection();renderMap();
    drawRoad();refreshConditions();
  })();
  renewing={selected,promise};
  try{await promise;}finally{if(renewing?.selected===selected)renewing=null;}
}
async function refreshOne(kind,selected){
  const key=selected.id+kind;if(pendingConditions.has(key))return;
  pendingConditions.add(key);
  if(!conditionsFor[kind])el(kind+'Rows').textContent=kind==='work'?'Checking agency roadwork…':'Checking NWS alerts…';
  try{
    const data=await api(kind,{route:selected.id});
    if(trip!==selected)return;
    conditionsFor[kind]=data;showConditions(kind,data);
  }catch(error){
    if(trip!==selected)return;
    if(error.status===400){
      try{await renewTrip(selected);return;}catch(retryError){error=retryError;}
    }
    const status=el(kind+'Rows');
    if(conditionsFor[kind])showConditions(kind,conditionsFor[kind]);
    else status.replaceChildren();
    status.prepend(textNode('p','Latest update failed · '+error.message));
  }
  finally{pendingConditions.delete(key);}
}
function refreshConditions(){
  if(!trip)return;conditionsDue=Date.now()+300000;
  refreshOne('weather',trip);refreshOne('work',trip);
}
function persistSaved(){
  try{localStorage.setItem('camgrid.routes',JSON.stringify(saved));return true;}
  catch{el('routeStatus').textContent='Browser storage unavailable. Use Export GeoJSON to keep a copy.';return false;}
}
function renderSaved(){
  const container=el('savedRoutes');container.replaceChildren();
  if(!saved.length)container.append(textNode('p','No routes saved in this browser.'));
  for(const entry of saved){
    const row=textNode('div','');row.className='savedRow';
    const button=textNode('button',entry.start.label+' → '+entry.end.label);
    button.onclick=()=>buildRoute(entry.start,entry.end,entry.width,entry);
    const del=textNode('button','Remove');del.onclick=()=>{
      saved=saved.filter(s=>s.id!==entry.id);if(savedId===entry.id)savedId=null;persistSaved();renderSaved();
    };
    row.append(button,del);container.append(row);
  }
}
function saveTrip(){
  if(!trip)return;
  savedId=savedId||String(Date.now());
  const item={id:savedId,start:trip.start,end:trip.end,width:trip.width,notes:tripNotes.slice()};
  saved=[item,...saved.filter(v=>v.id!==savedId)];
  if(persistSaved())el('routeStatus').textContent='Saved in this browser · '+trip.start.label+' → '+trip.end.label;
  renderSaved();
}
el('saveRoute').onclick=saveTrip;
function renderNotes(){
  const rows=el('notes');rows.replaceChildren();
  for(const n of tripNotes){
    const row=textNode('div',n.text);row.className='noteRow';
    row.append(textNode('small',niceTime(n.time)+(n.name?' · '+n.name:'')));rows.append(row);
  }
}
el('addNote').onclick=()=>{
  const text=el('note').value.trim();if(!text||!trip)return;
  const stop=el('viewer').hidden?null:routeStops[matched.get(current?.id)];
  tripNotes.push({text,time:new Date().toISOString(),camera:stop?.id||null,name:stop?byId.get(stop.id)?.name:null});
  el('note').value='';renderNotes();if(savedId)saveTrip();
};
el('exportRoute').onclick=()=>{
  if(!trip)return;
  const features=[feature(trip.geometry,{kind:'driving_route',start:trip.start.label,end:trip.end.label,
    distance_m:trip.meters,estimated_seconds:trip.seconds,corridor_miles:trip.width,notes:tripNotes})];
  for(const [i,s] of trip.stops.entries()){
    const c=byId.get(s.id);if(c)features.push(feature({type:'Point',coordinates:[c.lon,c.lat]},
      {kind:'traffic_camera',sequence:i+1,name:c.name,format:c.kind,agency:c.agency,facing:c.facing||null,id:c.id,mile:s.mile,offset_miles:s.offset}));
  }
  for(const [kind,group] of Object.entries(conditionsFor)){
    for(const v of group.items)features.push(feature({type:'Point',coordinates:[v.lon,v.lat]},{kind,...v}));
  }
  const collection={type:'FeatureCollection',exported_at:new Date().toISOString(),
    sources:Object.fromEntries(Object.entries(conditionsFor).map(([k,v])=>[k,v.sources])),features};
  const url=URL.createObjectURL(new Blob([JSON.stringify(collection,null,2)],{type:'application/geo+json'}));
  const a=document.createElement('a');a.href=url;a.download='camgrid-route.geojson';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
};
async function refreshInventory(){
  const seq=++inventoryRequest;inventoryDue=Date.now()+3600000;
  el('invStatus').textContent='Checking the public inventory…';el('invCount').textContent='—';
  try{
    const response=await api('inventory',{state:el('invRegion').value});
    if(seq!==inventoryRequest)return;
    if(!response.data){el('invStatus').textContent='Source unavailable · checked '+niceTime(response.checked);return;}
    el('invCount').textContent=count(response.data.count);
    el('invStatus').textContent=response.data.source+(response.data.asOf?' · dataset '+niceTime(response.data.asOf):'')+
      ' · received '+niceTime(response.received)+(response.stale?' · latest check failed':'');
  }catch(error){if(seq===inventoryRequest)el('invStatus').textContent=error.message;}
}
el('invRegion').onchange=refreshInventory;
async function refreshDirectory(){
  if(directoryPolling||!cameras.length)return;
  directoryPolling=true;
  try{
    const state=await jsonFile('/status');
    if(directoryVersion&&directoryVersion!==state.version){
      const prev=current;
      cameras=await jsonFile('/cams');indexDirectory();filter();
      if(prev&&byId.has(prev.id)&&cameraLayersVisible(byId.get(prev.id)))openCamera(byId.get(prev.id));
      else if(prev)closeCamera();
      renderWall();
      if(trip)await renewTrip(trip);
      renderMap();
    }
    directoryVersion=state.version;
    el('directoryState').textContent=count(cameras.length)+' public camera views · '+state.state+
      (state.checked?' · checked '+niceTime(state.checked):'');
  }catch{el('directoryState').textContent='Camera directory update unavailable. Displaying the loaded catalog.';}
  finally{directoryPolling=false;}
}
function tick(){el('clock').textContent=new Date().toLocaleString('en-US',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'});}
function resumeUpdates(){
  if(document.hidden)return;
  if(workspaceTab==='sources'&&Date.now()>=inventoryDue)refreshInventory();
  if(workspaceTab==='route'&&trip&&Date.now()>=conditionsDue)refreshConditions();
  refreshDirectory();
}
document.addEventListener('visibilitychange',resumeUpdates);
setInterval(tick,1000);setInterval(resumeUpdates,60000);tick();
function ready(){
  if(el('invRegion').options.length===1)for(const s of Object.keys(regions).sort())el('invRegion').add(new Option(s,s));
  renderSaved();refreshDirectory();
}
document.addEventListener('directoryready',ready);if(cameras.length)ready();
