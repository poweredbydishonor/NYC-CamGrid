'use strict';

function showLayerPanel(open) {
  el('mapLayers').hidden = !open;
  el('layersBtn').setAttribute('aria-expanded', String(open));
  if (open) el('closeLayers').focus();
}
el('layersBtn').onclick = () => showLayerPanel(el('mapLayers').hidden);
el('closeLayers').onclick = () => {showLayerPanel(false);el('layersBtn').focus();};
document.addEventListener('keydown', e => {
  if (e.key==='Escape' && !el('mapLayers').hidden) {
    showLayerPanel(false);el('layersBtn').focus();
  }
});
document.querySelectorAll('[data-camera-type]').forEach(input => {
  input.onchange = () => {
    if (input.checked) enabledCameras.add(input.dataset.cameraType);
    else enabledCameras.delete(input.dataset.cameraType);
    syncCameraSwitches();
  };
});

// State polygons and dated aggregate counts are available with the bundled map.
const inventoryPane=map.createPane('readerRegions');
inventoryPane.style.zIndex=345;
map.createPane('readerLabels').style.zIndex=610;
const inventoryLabels=L.layerGroup();
let shapes=null, readerPopup=null, publishedCounts={}, inventoryArea='';
const countChecks=new Map();
const countText=row=>Number.isInteger(row?.count)?count(row.count):'Unpublished';
const datasetDay=stamp=>stamp?stamp.slice(0,10):'date unavailable';
function flockStyle(feature){
  const name=feature.properties.name, known=Number.isInteger(publishedCounts[name]?.count);
  return {color:known?'#c69bfa':'#9781aa',weight:name===inventoryArea?2.6:1.2,
    dashArray:known?null:'3 5',opacity:.72,fillColor:'#ac72e3',fillOpacity:known ? (name===inventoryArea ? .18 : .075) : .02};
}
function countMessage(name) {
  const row=publishedCounts[name];
  return countText(row)+(Number.isInteger(row?.count)?' Flock-tagged devices':' count')+' · '+(name||'United States');
}
function paintInventory(){
  const on=el('flockLayer').checked;
  el('flockControls').hidden=!on;el('inventorySummary').hidden=!on;
  el('flockValue').textContent=countMessage(inventoryArea);
  const row=publishedCounts[inventoryArea];
  const check=countChecks.get(inventoryArea);
  const source=row?.source||'Geofabrik Taginfo';
  el('flockSubset').textContent=Number.isInteger(row?.readers)?count(row.readers)+' also tagged as plate readers.':'Plate-reader subset unpublished.';
  el('flockDate').textContent='OpenStreetMap · '+source+' · dataset '+datasetDay(row?.asOf)+
    (check?.checked?' · checked '+niceTime(check.checked):' · bundled report')+
    (check?.failed?' · refresh unavailable':'');
  el('inventoryText').textContent=countMessage(region);
  if(!shapes)return;
  if(!on){shapes.remove();inventoryLabels.remove();readerPopup?.remove();return;}
  shapes.setStyle(flockStyle).addTo(map);
  inventoryLabels.clearLayers().addTo(map);
  const zoom=map.getZoom(), bounds=map.getBounds().pad(.06);
  if(zoom>9)return;
  const occupied=[];
  // Larger visible regions have space for a legible label at continental zoom.
  const entries=shapes.getLayers().map(l=>({name:l.feature.properties.name,b:l.getBounds()}));
  entries.sort((a,b)=>Number(b.name===inventoryArea)-Number(a.name===inventoryArea)||
    b.b.getNorthEast().lat-b.b.getSouthWest().lat-(a.b.getNorthEast().lat-a.b.getSouthWest().lat));
  for(const {name,b} of entries){
    const overrides={Alaska:[64,-152],Hawaii:[20.9,-156.8],Michigan:[43.8,-84.7],Florida:[28.3,-81.6]};
    const point=overrides[name]||b.getCenter();
    if(!bounds.contains(point) || !regions[name])continue;
    const p=map.latLngToContainerPoint(point);
    if(occupied.some(q=>Math.abs(p.x-q.x)<82 && Math.abs(p.y-q.y)<26))continue;
    occupied.push(p);
    const row=publishedCounts[name];
    const content=textNode('span',regions[name][0]+' · '+(Number.isInteger(row?.count)?count(row.count):'—'));
    const icon=L.divIcon({className:'regionBadge',html:content,iconSize:[78,20]});
    L.marker(point,{icon,pane:'readerLabels',title:countMessage(name),keyboard:true})
      .on('click',()=>inspectRegion(name,point)).addTo(inventoryLabels);
  }
}
async function checkCount(area){
  const previous=countChecks.get(area);
  if(previous && Date.now()<previous.due)return;
  countChecks.set(area,{...previous,due:Date.now()+3600000});
  try{
    const result=await api('flock-region',{state:area});
    if(result.data)publishedCounts[area]=result.data;
    countChecks.set(area,{due:Date.now()+(result.stale?120000:3600000),checked:result.checked,failed:result.stale});
  }catch{
    countChecks.set(area,{due:Date.now()+120000,checked:new Date().toISOString(),failed:true});
  }
  paintInventory();
}
function selectInventory(area){
  inventoryArea=area;el('flockState').value=area;
  paintInventory();
  if(el('flockLayer').checked)checkCount(area);
}
function inspectRegion(area,point){
  selectInventory(area);
  const content=textNode('div','');content.className='servicePopup';
  content.append(textNode('strong',area+' · state inventory'),textNode('p',countMessage(area)),
    textNode('small','OpenStreetMap · '+(publishedCounts[area]?.source||'Geofabrik Taginfo')+' · '+datasetDay(publishedCounts[area]?.asOf)));
  readerPopup=L.popup().setLatLng(point).setContent(content).openOn(map);
}
function initRegions(){
  if(shapes || !stateGeometry)return;
  for(const name of Object.keys(regions).sort())el('flockState').add(new Option(name,name));
  shapes=L.geoJSON(stateGeometry,{pane:'readerRegions',style:flockStyle,
    attribution:'Reader data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> · Geofabrik',
    onEachFeature:(f,layer)=>layer.on('click',e=>inspectRegion(f.properties.name,e.latlng))});
  paintInventory();
}
el('flockState').onchange=e=>{
  const name=e.target.value;
  if(workspaceTab==='camera')chooseRegion(name);else selectInventory(name);
};
el('inventorySummary').onclick=()=>{
  showLayerPanel(true);el('flockControls').open=true;el('flockState').focus();
};
el('flockLayer').onchange=()=>selectInventory(inventoryArea);
document.addEventListener('regionchange',e=>selectInventory(e.detail));
document.addEventListener('directoryready',initRegions);
map.on('moveend',paintInventory);
jsonFile('/flock-regions.json').then(rows=>{
  // Keep live responses if they arrived while the bundled file was loading.
  publishedCounts={...rows,...publishedCounts};initRegions();paintInventory();
}).catch(()=>{initRegions();paintInventory();});
initRegions();

// Each source has its own polling schedule. Disabled layers do no work.
let serviceAreas={}, market='stl', serviceState='', servicePage=0, selectedService=null;
const services=new Set(), reports=new Map(), serviceSymbols={train:'T',bus:'B',air:'✈'};
const serviceNames={train:'Passenger train',bus:'Public bus',air:'Airline flight'};
const serviceMarkers=L.layerGroup().addTo(map);
let layerPrefs={};
try {layerPrefs=JSON.parse(localStorage.getItem('camgrid.layers')||'{}')||{};}catch{}
function saveLayerPrefs(){
  try{localStorage.setItem('camgrid.layers',JSON.stringify({market, serviceState, readers:el('usNodesLayer').checked, cameras:[...enabledCameras],
    services:[...services], inventory:el('flockLayer').checked, publicCctv:el('publicCctv').checked, trafficFeeds:el('trafficFeeds').checked}));}catch{}
}
for(const input of document.querySelectorAll('[data-camera-type]')){
  if(Array.isArray(layerPrefs.cameras)){
    input.checked=layerPrefs.cameras.includes(input.dataset.cameraType);
    if(!input.checked)enabledCameras.delete(input.dataset.cameraType);
  }
  input.addEventListener('change',saveLayerPrefs);
}
if(typeof layerPrefs.inventory==='boolean')el('flockLayer').checked=layerPrefs.inventory;
el('flockLayer').addEventListener('change',saveLayerPrefs);
if(typeof layerPrefs.readers==='boolean')el('usNodesLayer').checked=layerPrefs.readers;
el('usNodesLayer').addEventListener('change',saveLayerPrefs);
function syncCameraSwitches(){
  if(current && !cameraEnabled(current))closeCamera();
  el('cctvTools').hidden=!el('publicCctv').checked;
  const any=el('publicCctv').checked || el('trafficFeeds').checked;
  for(const input of document.querySelectorAll('[data-camera-type]'))input.disabled=!any;
  updateRouteSelection();filter();renderWall();saveLayerPrefs();
}
for(const id of ['publicCctv','trafficFeeds']){
  const input=el(id);
  if(typeof layerPrefs[id]==='boolean')input.checked=layerPrefs[id];
  input.onchange=syncCameraSwitches;
}
for(const input of document.querySelectorAll('[data-camera-type]'))
  input.disabled=!el('publicCctv').checked && !el('trafficFeeds').checked;
el('cctvTools').hidden=!el('publicCctv').checked;
el('browseCctv').onclick=()=>{
  changeTab('camera');
  if(region)chooseRegion('');
  el('kind').value='';el('query').value=el('cctvPublisher').value || 'Public CCTV';
  filter();
  const points=filtered.filter(c=>c.publicCctv).map(c=>[c.lat,c.lon]);
  if(points.length)map.fitBounds(L.latLngBounds(points),{paddingTopLeft:window.innerWidth>740?[350,35]:[16,40],
    paddingBottomRight:[30,35],maxZoom:15,animate:false});
};
const information=new Map();
let airFootprint=null;
const perPage=7;
const localTime=seconds=>new Date(seconds*1000).toLocaleString(undefined,
  {month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'});
function desiredFeeds(){
  const result=new Map(), area=serviceAreas[market];
  if(!area)return result;
  if(services.has('train'))result.set('rail',{source:'rail',area:''});
  if(area.transit && !(area.requiresKey && !area.keyReady) &&
      ((services.has('bus') && (!area.modes || area.modes.includes('bus'))) || (services.has('train') && area.rail)))
    result.set('transit-'+market,{source:'transit',area:market});
  if(services.has('air'))result.set('air-'+market,{source:'air',area:market});
  return result;
}
function annotateArea(){
  const area=serviceAreas[market];if(!area)return;
  el('areaCoverage').textContent=area.requiresKey && !area.keyReady
    ? area.transit+' requires '+area.requiresKey+' in the server environment. Amtrak is available separately.'
    : (area.transit ? area.transit+' · '+(area.modes || (area.rail?['bus','train']:['bus'])).join(' and ')+' reports.'
                    : 'Flight area. Choose a transit agency for local vehicle reports.');
  if(area.riderUrl){
    const link=textNode('a','Open agency tracker ↗');link.href=area.riderUrl;link.target='_blank';link.rel='noopener noreferrer';
    el('areaCoverage').append(' ',link);
  }
}
function centerArea(){
  const area=serviceAreas[market];if(area)map.setView(area.statePoints?.[serviceState] || area.point,area.transit?11:8,{animate:false});
}
function toggleService(input){
  const mode=input.dataset.service;
  if(input.checked)services.add(mode);else services.delete(mode);
  if(input.checked && mode!=='train' && workspaceTab==='camera' && serviceAreas[market] &&
      (map.getZoom()<8 || !map.getBounds().contains(serviceAreas[market].point)))centerArea();
  servicePage=0;pollServices();drawServices();saveLayerPrefs();
}
document.querySelectorAll('[data-service]').forEach(input=>{
  if(Array.isArray(layerPrefs.services) && layerPrefs.services.includes(input.dataset.service)){
    input.checked=true;services.add(input.dataset.service);
  }
  input.onchange=()=>toggleService(input);
});
el('serviceArea').onchange=e=>{
  market=e.target.value;servicePage=0;annotateArea();
  if(workspaceTab==='camera')centerArea();
  pollServices();drawServices();saveLayerPrefs();
};
el('goArea').onclick=centerArea;
function inServiceState(area){
  return !serviceState || area.state===serviceState || Boolean(area.statePoints?.[serviceState]);
}
function populateAreas(){
  const select=el('serviceArea');select.replaceChildren();
  const groups=new Map();
  const entries=Object.entries(serviceAreas).filter(([,area])=>inServiceState(area))
    .sort(([,a],[,b])=>a.name.localeCompare(b.name));
  for(const [id,area] of entries){
    const groupName=area.transit?'Transit agencies':'Flight areas';
    if(!groups.has(groupName)){
      const group=document.createElement('optgroup');group.label=groupName;groups.set(groupName,group);
    }
    groups.get(groupName).append(new Option(area.name+(area.requiresKey&&!area.keyReady?' · key required':''),id));
  }
  for(const key of ['Transit agencies','Flight areas'])if(groups.has(key))select.append(groups.get(key));
  if(!entries.some(([id])=>id===market))
    market=(entries.find(([,a])=>a.transit&&(!a.requiresKey||a.keyReady)) || entries.find(([,a])=>a.transit) || entries[0])?.[0] || '';
  select.value=market;
}
el('serviceState').onchange=e=>{
  serviceState=e.target.value;populateAreas();
  el('serviceArea').dispatchEvent(new Event('change'));
};
el('nearArea').onclick=()=>{
  const center=map.getCenter();
  const local=services.has('bus')||services.has('train');
  let chosen,nearestState,nearest=Infinity;
  for(const [id,area] of Object.entries(serviceAreas)){
    if(local && (!area.transit || (area.requiresKey&&!area.keyReady)))continue;
    for(const [state,point] of Object.entries({[area.state || '']:area.point,...area.statePoints})){
      const distance=center.distanceTo(point);
      if(distance<nearest){nearest=distance;chosen=id;nearestState=state;}
    }
  }
  if(!chosen)return;
  market=chosen;serviceState=nearestState || '';el('serviceState').value=serviceState;
  populateAreas();el('serviceArea').dispatchEvent(new Event('change'));
};
jsonFile('/service-areas.json').then(areas=>{
  serviceAreas=areas;
  const names=new Map(Object.values(areas).filter(a=>a.state).map(a=>[a.state,a.stateName || a.state]));
  for(const [code,name] of [...names].sort((a,b)=>a[1].localeCompare(b[1])))el('serviceState').add(new Option(name,code));
  if(names.has(layerPrefs.serviceState))serviceState=layerPrefs.serviceState;
  if(Object.hasOwn(areas,layerPrefs.market))market=layerPrefs.market;
  el('serviceState').value=serviceState;populateAreas();annotateArea();pollServices();drawServices();paintInventory();
  if(cameras.length)updateCameraRows(true);
}).catch(()=>{el('areaCoverage').textContent='Service-area directory unavailable. Reload to retry.';});

// Only retain recent fixes for trips still present in this feed.
function updatedTrails(previous, report) {
  const next = new Map();
  for (const row of report.items) {
    if (row.mode === 'air') continue;
    const fixes = (previous?.get(row.id) || []).filter(f => f.reported >= row.reported-report.maxAge);
    const last = fixes.at(-1);
    if (!last || row.reported > last.reported) {
      fixes.push({lat:row.lat,lon:row.lon,reported:row.reported});
    } else if (row.reported < last.reported) {
      next.set(row.id,[{lat:row.lat,lon:row.lon,reported:row.reported}]);
      continue;
    } else {
      fixes[fixes.length-1]={lat:row.lat,lon:row.lon,reported:row.reported};
    }
    next.set(row.id,fixes.slice(-6));
  }
  return next;
}
async function getFeed(key,body,slot){
  const request=new AbortController();slot.request=request;
  try{
    const response=await api('mobility',body,request.signal);
    if(reports.get(key)!==slot || request.signal.aborted)return;
    slot.trails=updatedTrails(slot.trails,response);
    slot.data=response;slot.due=response.nextCheck*1000;slot.failed=false;
  }catch{
    if(request.signal.aborted || reports.get(key)!==slot)return;
    slot.failed=true;slot.due=Date.now()+30000;
  }finally{
    if(slot.request===request){slot.request=null;if(reports.get(key)===slot)drawServices();}
  }
}
function pollServices(){
  const desired=desiredFeeds();
  for(const [key,entry] of reports)if(!desired.has(key)){
    entry.request?.abort();reports.delete(key);
  }
  if(airFootprint && (!services.has('air') || airFootprint.area!==market)){
    airFootprint.circle.remove();airFootprint=null;
  }
  if(services.has('air') && serviceAreas[market] && !airFootprint){
    const circle=L.circle(serviceAreas[market].point,{radius:185200,color:'#e3edf7',weight:1,
      opacity:.58,dashArray:'5 6',fill:false,interactive:false,
      attribution:'Airline positions © <a href="https://www.adsb.lol/docs/open-data/api">adsb.lol contributors</a> · ODbL'}).addTo(map);
    airFootprint={area:market,circle};
  }
  if(document.hidden)return;
  for(const [key,body] of desired){
    if(!reports.has(key))reports.set(key,{source:body.source,due:0});
    const slot=reports.get(key);
    if(!slot.request && Date.now()>=slot.due)getFeed(key,body,slot);
  }
}
function freshRows(report){
  if(!report)return [];
  const now=Date.now()/1000;
  return report.items.filter(row=>services.has(row.mode) && now-row.reported<=report.maxAge);
}
function describeFeed(slot,rows){
  const data=slot.data, source=data?.source ||
    ({rail:'Amtraker',transit:serviceAreas[market]?.transit,air:'adsb.lol'})[slot.source];
  if(!data)return source+(slot.failed?' · request unavailable':' · checking positions…');
  const failed=slot.failed||data.stale;
  return source+' · '+count(rows.length)+' recent'+(failed?' · latest update unavailable':'')+
    ' · checked '+new Date(data.checked*1000).toLocaleTimeString()+
    (data.omitted?' · '+count(data.omitted)+' old or incomplete':'')+
    (data.stale && slot.source==='air' && data.nextCheck-data.checked>180?' · next check '+localTime(data.nextCheck):'');
}
function bubble(mode,total){
  const body=textNode('span',serviceSymbols[mode]);
  if(total>1)body.append(textNode('b',count(total)));
  return L.divIcon({className:'serviceMarker '+mode,html:body,iconSize:[total>1?43:24,24]});
}
function arrivalLine(box,name,stamp){
  if(stamp)box.append(textNode('p',name+' · '+localTime(stamp)));
}
map.createPane('service-trail');
const serviceTrail = L.layerGroup().addTo(map);
const trailRenderer = L.svg({pane:'service-trail'});

function serviceMotion(row) {
  const fixes = row.fixes || [];
  const last = fixes.at(-1), previous = fixes.at(-2);
  if (previous && last) {
    const a = L.latLng(previous.lat,previous.lon), b = L.latLng(last.lat,last.lon);
    if (a.distanceTo(b)<8) return {caption:'Recent reports show no measurable movement.',points:[]};
    const dx = ((b.lng-a.lng+540)%360-180) * Math.cos((a.lat+b.lat)*Math.PI/360);
    const degrees = (Math.atan2(dx,b.lat-a.lat)*180/Math.PI+360)%360;
    return {caption:'Recent movement · '+compassHeading(degrees),
      points:fixes.map(f=>[f.lat,f.lon])};
  }
  const compassIndex = typeof row.bearing==='string' ? compassPoints.indexOf(row.bearing.trim().toUpperCase()) : -1;
  const degrees = compassIndex>=0 ? compassIndex*22.5 : row.bearing;
  if (!Number.isFinite(degrees) || degrees<0 || degrees>360) {
    return {caption:'Waiting for a second position to show travel direction.',points:[]};
  }
  // With one fix, draw a short heading indicator in screen pixels.
  const head=map.latLngToLayerPoint([row.lat,row.lon]), rad=degrees*Math.PI/180;
  const tail=L.point(head.x-52*Math.sin(rad),head.y+52*Math.cos(rad));
  return {caption:'Reported heading · '+compassHeading(degrees),points:[map.layerPointToLatLng(tail),[row.lat,row.lon]]};
}
function drawServiceTrail(row, motion) {
  serviceTrail.clearLayers();
  const points=motion?.points;
  if (!points?.length) return;
  const style={renderer:trailRenderer,pane:'service-trail',interactive:false};
  L.polyline(points,{...style,color:'#13242f',weight:6,opacity:.9}).addTo(serviceTrail);
  const color=row.mode==='bus'?'#ffd275':'#69d6ff';
  L.polyline(points,{...style,color,weight:3,dashArray:'8 6',className:'tripStreak'}).addTo(serviceTrail);
  const tip=map.latLngToLayerPoint(points.at(-1)), start=map.latLngToLayerPoint(points.at(-2));
  const delta=tip.subtract(start), length=tip.distanceTo(start);
  if (length<22) return;
  const u=delta.divideBy(length), nose=tip.subtract(u.multiplyBy(14)), back=nose.subtract(u.multiplyBy(7));
  const side=L.point(-u.y*4,u.x*4);
  const arrow=[back.add(side),nose,back.subtract(side)].map(p=>map.layerPointToLatLng(p));
  L.polyline(arrow,{...style,color,weight:3}).addTo(serviceTrail);
}
function serviceContent(row, motion){
  const box=textNode('div','');box.className='servicePopup';
  box.append(textNode('small',serviceNames[row.mode]+' · '+row.publisher),textNode('strong',row.name));
  const detail=information.get(market+'|'+row.id);
  if(row.mode!=='air'){
    box.append(textNode('p','Trip origin · '+(row.origin || detail?.origin || 'Unpublished')),
      textNode('p','Destination · '+(detail?.destination || row.destination || 'Unpublished')),
      textNode('p',motion.caption));
  }
  if(detail?.stop && !row.stop)row={...row,stop:detail.stop};
  if(detail?.eta && Date.now() < detail.eta*1000)row={...row,eta:detail.eta,stop:detail.stop};
  if(row.stop)box.append(textNode('p','Stop · '+row.stop));
  arrivalLine(box,'Estimated at stop',row.eta);
  arrivalLine(box,'Scheduled at stop',row.scheduled);
  if(row.mode==='air'){
    const data=information.get(market+'|'+row.id);
    if(data?.destination){
      box.append(textNode('p',(data.reference?'Listed route · ':'Flight status · ')+data.origin+' → '+data.destination));
      arrivalLine(box,'Arrival estimate',data.eta);arrivalLine(box,'Scheduled arrival',data.scheduled);
      box.append(textNode('small',data.source+(data.reference?' · arrival time unavailable':'')));
    }else box.append(textNode('p',data?'Destination and arrival time unavailable.':'Checking the published route…'));
  }else if(!row.eta && !row.scheduled)box.append(textNode('p',row.publisher==='MBTA' && !detail?'Checking stop prediction…':'Arrival time unavailable.'));
  box.append(textNode('small',(row.feedTime?'Feed reported ':'Position reported ')+localTime(row.reported)+(row.stale?' · latest refresh unavailable':'')));
  return box;
}
function focusService(row,center){
  if(window.innerWidth<740)showLayerPanel(false);
  if(center)map.setView([row.lat,row.lon],Math.max(11,map.getZoom()),{animate:false});
  const motion=row.mode==='air'?null:serviceMotion(row);
  const popup=L.popup({maxWidth:285,autoPan:false}).setLatLng([row.lat,row.lon]).setContent(serviceContent(row,motion)).openOn(map);
  drawServiceTrail(row,motion);
  selectedService={id:row.id,popup};
  popup.once('remove',()=>{if(selectedService?.popup===popup){selectedService=null;serviceTrail.clearLayers();}});
  requestServiceDetail(row);
}
const detailRequests=new Set();
function requestServiceDetail(row){
  if(row.mode!=='air' && row.publisher!=='MBTA' && !row.tripId)return;
  const key=market+'|'+row.id;
  const previous=information.get(key);
  if(detailRequests.has(key) || (previous && Date.now()<previous.expires))return;
  detailRequests.add(key);
  const ttl=row.mode==='air'?180000:45000;
  api('service-detail',{area:market,mode:row.mode,id:row.id}).then(data=>{
    information.set(key,{...data,expires:Date.now()+(data.reference && !data.destination?60000:data.reference?3600000:ttl)});
    if(information.size>100)information.delete(information.keys().next().value);
  }).catch(()=>{
    information.set(key,{expires:Date.now()+30000});
  }).finally(()=>{
    detailRequests.delete(key);
    if(selectedService?.id===row.id && key===market+'|'+row.id)drawServices();
  });
}
let serviceExpiry=Infinity;
function drawServices(){
  const visible=[],cells=new Map(),bounds=map.getBounds(),zoom=map.getZoom();
  const reportsBox=el('serviceReports');reportsBox.replaceChildren();
  let selected=null;serviceExpiry=Infinity;
  serviceMarkers.clearLayers();
  for(const slot of reports.values()){
    const rows=freshRows(slot.data);
    reportsBox.append(textNode('p',describeFeed(slot,rows)));
    for(const sourceRow of rows){
      serviceExpiry=Math.min(serviceExpiry,(sourceRow.reported+slot.data.maxAge)*1000);
      const row={...sourceRow,fixes:slot.trails?.get(sourceRow.id),publisher:slot.data.source,stale:slot.failed||slot.data.stale};
      if(selectedService?.id===row.id)selected=row;
      if(!bounds.contains([row.lat,row.lon]))continue;
      visible.push(row);
      const p=map.project([row.lat,row.lon],zoom), size=zoom<11?54:25;
      const key=row.mode+'|'+Math.floor(p.x/size)+'|'+Math.floor(p.y/size);
      if(!cells.has(key))cells.set(key,[]);
      cells.get(key).push(row);
    }
  }
  if(selectedService){
    if(selected){
      const motion=selected.mode==='air'?null:serviceMotion(selected);
      selectedService.popup.setLatLng([selected.lat,selected.lon]).setContent(serviceContent(selected,motion));
      drawServiceTrail(selected,motion);requestServiceDetail(selected);
    }
    else selectedService.popup.remove();
  }
  for(const rows of cells.values()){
    const row=rows[0],multiple=rows.length>1;
    const extent=L.latLngBounds(rows.map(r=>[r.lat,r.lon]));
    const title=multiple?count(rows.length)+' '+serviceNames[row.mode].toLowerCase()+' reports':row.name;
    const marker=L.marker(extent.getCenter(),{icon:bubble(row.mode,rows.length),title,zIndexOffset:750});
    marker.bindTooltip(textNode('span',title)).on('click',()=>{
      if(multiple && zoom<16)map.fitBounds(extent,{maxZoom:Math.min(16,zoom+3),padding:[40,40]});
      else focusService(row,false);
    }).addTo(serviceMarkers);
  }
  const list=el('serviceList');list.replaceChildren();
  el('serviceBoard').hidden=!services.size;
  visible.sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}) || a.id.localeCompare(b.id));
  servicePage=Math.max(0,Math.min(servicePage,Math.ceil(visible.length/perPage)-1));
  const start=servicePage*perPage;
  for(const row of visible.slice(start,start+perPage)){
    const button=textNode('button',row.name);button.className='serviceRow';
    button.append(textNode('small',(row.destination?'To '+row.destination:serviceNames[row.mode])+
      ' · '+new Date(row.reported*1000).toLocaleTimeString()));
    button.onclick=()=>focusService(row,true);list.append(button);
  }
  if(!visible.length && services.size)list.append(textNode('p','No recent positions in this map view.'));
  el('prevServices').disabled=servicePage===0;el('nextServices').disabled=start+perPage>=visible.length;
  el('servicePage').textContent=visible.length?(start+1)+'–'+Math.min(start+perPage,visible.length)+' of '+count(visible.length):'';
}
el('prevServices').onclick=()=>{servicePage--;drawServices();};
el('nextServices').onclick=()=>{servicePage++;drawServices();};
map.on('moveend',()=>{servicePage=0;if(services.size)drawServices();});
function refreshLayers(){
  if(document.hidden)return;
  pollServices();
  if(services.size && (Date.now()>=serviceExpiry || selectedService))drawServices();
  if(shapes && el('flockLayer').checked)checkCount(inventoryArea);
}
setInterval(refreshLayers,10000);
document.addEventListener('visibilitychange',()=>{
  if(document.hidden){
    for(const slot of reports.values()){slot.request?.abort();slot.request=null;}
  }else refreshLayers();
});
