'use strict';

// Distances are measured along the planned LineString. Each short segment uses
// its own local projection so a long trip can span latitudes and the date line.
function measureRoute(coordinates) {
  const metersPerDegree = 6371008.8 * Math.PI / 180;
  const wrap = degrees => ((degrees + 540) % 360) - 180;
  const segments = [];
  let length = 0;
  for (let i = 1; i < coordinates.length; i++) {
    const [lon, lat] = coordinates[i - 1], [endLon, endLat] = coordinates[i];
    const scale = metersPerDegree * Math.cos((lat + endLat) * Math.PI / 360);
    const dx = wrap(endLon - lon) * scale, dy = (endLat - lat) * metersPerDegree;
    const size = Math.hypot(dx, dy);
    if (!size) continue;
    segments.push({lon, lat, dx, dy, size, scale, start: length});
    length += size;
  }
  return function locate(lon, lat, accuracy) {
    if (!length) return {state: 'noGeometry'};
    // GPS cannot distinguish nearby legs of a hairpin or a self-crossing.
    const tolerance = Math.max(45, accuracy * 1.5);
    const nearby = [];
    let best = null;
    for (const s of segments) {
      const y = (lat - s.lat) * metersPerDegree;
      if (y < Math.min(0, s.dy) - tolerance || y > Math.max(0, s.dy) + tolerance) continue;
      const x = wrap(lon - s.lon) * s.scale;
      const t = Math.min(1, Math.max(0, (x * s.dx + y * s.dy) / (s.size * s.size)));
      const distance = Math.hypot(x - t * s.dx, y - t * s.dy);
      if (distance > tolerance) continue;
      const point = {distance, along: s.start + t * s.size};
      nearby.push(point);
      if (!best || distance < best.distance) best = point;
    }
    if (!best) return {state: 'offRoute'};
    const ambiguous = nearby.some(p => p.distance <= best.distance + accuracy &&
      Math.abs(p.along - best.along) > Math.max(120, accuracy * 4));
    return ambiguous ? {state: 'ambiguous'} : {state: 'onRoute', fraction: best.along / length};
  };
}

function createTripTracker() {
  const button = el('trackTrip'), center = el('centerFix'), status = el('trackStatus');
  const progress = el('trackProgress'), distance = el('trackDistance');
  const marker = L.circleMarker([0, 0], {radius: 7, weight: 3, color: '#fff',
    fillColor: '#2487e6', fillOpacity: 1, interactive: false});
  const precision = L.circle([0, 0], {radius: 1, weight: 1, color: '#84c6ff',
    fillColor: '#63adf9', fillOpacity: 0.12, interactive: false});
  let session = null;

  function clearFix() {
    marker.remove();
    precision.remove();
    center.hidden = true;
    progress.hidden = true;
    distance.textContent = '';
  }
  function stop(message = '') {
    if (session) {
      const previous = session;
      session = null;
      if (previous.watch !== null) navigator.geolocation.clearWatch(previous.watch);
      clearTimeout(previous.expiry);
    }
    clearFix();
    // Drop the coordinate even from the detached Leaflet objects.
    marker.setLatLng([0, 0]);
    precision.setLatLng([0, 0]);
    button.textContent = 'Track my trip';
    button.setAttribute('aria-pressed', 'false');
    status.textContent = message;
  }
  function display(position, active) {
    if (session !== active) return;
    const {longitude, latitude, accuracy} = position.coords;
    const stamp = position.timestamp;
    if (!Number.isFinite(stamp) || stamp < active.timestamp) return;
    clearTimeout(active.expiry);
    active.timestamp = stamp;
    clearFix();
    const remaining = stamp + 30000 - Date.now();
    if (remaining <= 0) {
      status.textContent = 'Waiting for a fresh location.';
      return;
    }
    active.expiry = setTimeout(() => {
      if (session !== active) return;
      clearFix();
      status.textContent = 'Location update overdue. Waiting for a fresh fix.';
    }, Math.min(remaining, 30000));
    if (![latitude, longitude, accuracy].every(Number.isFinite) ||
        Math.abs(latitude) > 90 || Math.abs(longitude) > 180 || accuracy < 0 || accuracy > 100) {
      status.textContent = 'Location too imprecise to place you on this route.';
      return;
    }
    const point = [latitude, longitude];
    precision.setLatLng(point).setRadius(accuracy).addTo(map);
    marker.setLatLng(point).addTo(map);
    center.hidden = false;
    const time = new Date(stamp).toLocaleTimeString();
    const fix = ' · ' + time + ' · accuracy ±' + Math.round(accuracy) + ' m';
    const match = active.locate(longitude, latitude, accuracy);
    if (match.state !== 'onRoute') {
      const messages = {offRoute: 'Off the planned route', ambiguous: 'Near overlapping route sections',
        noGeometry: 'Route length unavailable'};
      status.textContent = messages[match.state] + fix;
      return;
    }
    const miles = active.route.meters / 1609.344;
    const left = (1 - match.fraction) * miles;
    progress.value = match.fraction;
    progress.hidden = false;
    distance.textContent = (miles - left).toFixed(1) + ' mi along route · ' + left.toFixed(1) + ' mi remaining';
    status.textContent = 'On route' + fix;
  }

  button.onclick = () => {
    if (session) { stop('Trip tracking stopped.'); return; }
    if (!trip) return;
    if (!window.isSecureContext || !navigator.geolocation) {
      status.textContent = 'Open CamGrid in a browser tab using HTTPS or localhost to use device location.';
      return;
    }
    const active = {route: trip, locate: measureRoute(trip.geometry.coordinates),
      watch: null, expiry: null, timestamp: 0};
    session = active;
    status.textContent = 'Waiting for your browser to share a location…';
    button.textContent = 'Stop tracking';
    button.setAttribute('aria-pressed', 'true');
    try {
      active.watch = navigator.geolocation.watchPosition(position => display(position, active), error => {
        if (session !== active) return;
        if (error.code === 1) {
          stop('Location access denied. Open the forwarded port in its own tab and allow location in your browser settings.');
        } else {
          clearTimeout(active.expiry);
          clearFix();
          status.textContent = 'Device location unavailable. Waiting for another fix.';
        }
      }, {enableHighAccuracy: true, maximumAge: 5000, timeout: 15000});
    } catch {
      stop('Browser location unavailable. Open the forwarded port in its own tab to try again.');
    }
  };
  center.onclick = () => { if (!center.hidden) map.setView(marker.getLatLng(), Math.max(14, map.getZoom())); };
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && session) stop('Tracking stopped when this tab was hidden.');
  });
  window.addEventListener('pagehide', () => stop());
  return {stop, refresh(route) {
    if (!session) return;
    session.route = route;
    session.locate = measureRoute(route.geometry.coordinates);
    clearTimeout(session.expiry);
    clearFix();
    status.textContent = 'Route refreshed. Waiting for a fresh location.';
  }};
}
