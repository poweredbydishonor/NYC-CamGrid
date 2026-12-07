'use strict';

const cameraPathStops = [];
const cameraPathLayer = L.featureGroup();
map.createPane('camera-path');
const pathRenderer = L.svg({pane:'camera-path'});

function selectingCameraStops() {
  return workspaceTab === 'camera' && el('pathPick').getAttribute('aria-pressed') === 'true';
}

function selectCamera(camera, zoom=false) {
  if (selectingCameraStops()) addCameraStop(camera);
  else openCamera(camera, zoom);
}

function pathMeasure(meters, seconds) {
  const wholeSeconds = Math.round(seconds);
  const minutes = Math.round(seconds / 60);
  let time;
  if (wholeSeconds < 60) time = wholeSeconds+' sec';
  else if (wholeSeconds < 600) time = Math.floor(wholeSeconds / 60)+' min '+wholeSeconds%60+' sec';
  else if (minutes < 60) time = minutes+' min';
  else time = Math.floor(minutes / 60)+' h '+minutes%60+' min';
  return (meters / 1609.344).toLocaleString('en-US',{maximumFractionDigits:2})+' mi · '+time+' est.';
}

function setPathPicking(on) {
  el('pathPick').setAttribute('aria-pressed', String(on));
  el('pathPick').textContent = on ? 'Done selecting' : 'Select stops';
  el('pathHint').hidden = !on;
  el('pathHint').textContent = on ? 'Click camera dots or directory entries in driving order.' : '';
  if (on) {
    closeCamera();
    if (patrol) el('patrol').click();
  }
}

function syncCameraPath() {
  if (workspaceTab === 'camera') cameraPathLayer.addTo(map);
  else {setPathPicking(false); cameraPathLayer.remove();}
  el('addCameraStop').hidden = workspaceTab !== 'camera';
}

function drawCameraPath() {
  cameraPathLayer.clearLayers();
  const list = el('pathStops');
  list.replaceChildren();
  list.hidden = el('pathActions').hidden = !cameraPathStops.length;
  let meters=0, seconds=0, completed=0;
  cameraPathStops.forEach((stop,index) => {
    const row = textNode('li',stop.name);
    const leg = stop.leg;
    if (leg) {
      const line = L.geoJSON(leg.geometry,{renderer:pathRenderer,pane:'camera-path',interactive:false,
        style:{color:'#0078a5',weight:5,opacity:.95}}).addTo(cameraPathLayer);
      line.bringToBack();
      meters += leg.meters; seconds += leg.seconds; completed++;
      row.append(textNode('small','From stop '+index+' · '+pathMeasure(leg.meters,leg.seconds)));
    } else if (index) {
      row.append(textNode('small',stop.error || 'Finding a road route…'));
      if (stop.error) {
        const retry = textNode('button','Retry leg');
        retry.onclick = () => requestCameraLeg(cameraPathStops[index-1],stop);
        row.append(retry);
      }
    }
    list.append(row);
    const icon = L.divIcon({className:'pathNumber',html:String(index+1),iconSize:[21,21]});
    L.marker([stop.lat,stop.lon],{icon,interactive:false,keyboard:false,zIndexOffset:350}).addTo(cameraPathLayer);
  });
  const legs = cameraPathStops.length-1;
  el('pathTotal').textContent = legs < 1 ? '' : completed === legs ? 'Total · '+pathMeasure(meters,seconds)
    : completed+' of '+legs+' road legs available';
}

async function requestCameraLeg(start, stop) {
  const request = new AbortController();
  stop.request = request; stop.error = '';
  drawCameraPath();
  try {
    const point = s => ({lat:s.lat,lon:s.lon});
    const result = await api('road-leg',{start:point(start),end:point(stop)},request.signal);
    if (!request.signal.aborted) stop.leg = result;
  } catch (error) {
    if (!request.signal.aborted) stop.error = error.message;
  } finally {
    if (!request.signal.aborted) {stop.request=null; drawCameraPath();}
  }
}

function addCameraStop(camera) {
  let feedback = '';
  const previous = cameraPathStops.at(-1);
  if (!Number.isFinite(camera.lat) || !Number.isFinite(camera.lon)) feedback = 'This camera has no mapped location.';
  else if (previous && camera.lat===previous.lat && camera.lon===previous.lon) feedback = 'This location is already the last stop.';
  if (feedback) {el('pathHint').hidden=false; el('pathHint').textContent=feedback; return;}
  const stop = {name:camera.name,lat:camera.lat,lon:camera.lon};
  cameraPathStops.push(stop);
  el('pathHint').hidden=false; el('pathHint').textContent='Select the next camera, or choose Done selecting.';
  if (previous) requestCameraLeg(previous,stop);
  else drawCameraPath();
}

el('pathPick').onclick = () => setPathPicking(!selectingCameraStops());
el('addCameraStop').onclick = () => {
  const camera = current;
  if (camera) {setPathPicking(true); addCameraStop(camera);}
};
el('pathUndo').onclick = () => {cameraPathStops.pop()?.request?.abort(); drawCameraPath();};
el('pathClear').onclick = () => {
  for (const stop of cameraPathStops) stop.request?.abort();
  cameraPathStops.length=0; setPathPicking(false); drawCameraPath();
};
el('pathFit').onclick = () => {
  const bounds = cameraPathLayer.getBounds();
  if (bounds.isValid()) map.fitBounds(bounds,{paddingTopLeft:window.innerWidth>740?[350,30]:[12,45],
    paddingBottomRight:[24,35],maxZoom:17});
};
syncCameraPath();
