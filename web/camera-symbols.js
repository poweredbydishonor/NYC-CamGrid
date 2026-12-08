'use strict';

const CameraSymbols = (() => {
  const short = 'N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW'.split(' ');
  const long = 'north northnortheast northeast eastnortheast east eastsoutheast southeast southsoutheast south southsouthwest southwest westsouthwest west westnorthwest northwest northnorthwest'.split(' ');
  function bearings(properties = {}) {
    const result = new Set();
    for (const field of ['facing','lookDirection','view_direction','camera:azimuth','cameraDirection','camera_direction','camera:direction','surveillance:direction',
      'direction','directions','directionCardinal','bearing','azimuth','heading','orientation']) {
      const source = properties[field];
      for (const item of Array.isArray(source) ? source : [source]) {
        if (typeof item !== 'string' && typeof item !== 'number') continue;
        for (const raw of String(item).split(/[;,/|]/)) {
          const value = raw.trim().replace(/°$/, '').trim();
          const name = value.toLowerCase().replace(/[ -]/g,'');
          let degrees = short.indexOf(name.toUpperCase()) * 22.5;
          if (degrees < 0) degrees = long.indexOf(name) * 22.5;
          if (/^\d+(?:\.\d+)?$/.test(value)) degrees = Number(value);
          if (degrees >= 0 && degrees <= 360) result.add(degrees % 360);
        }
      }
    }
    return [...result];
  }
  function caption(values) {
    return values.map(d => short[Math.round(d/22.5)%16]+' ('+d+'°)').join(', ') || 'Unpublished';
  }
  function icon(kind, values) {
    const glyph = document.createElement('span');
    glyph.className = 'cameraGlyph '+kind;
    for (const angle of values) {
      const arrow = document.createElement('i');
      arrow.className = 'cameraBearing';
      arrow.style.transform = 'rotate('+angle+'deg)';
      glyph.append(arrow);
    }
    return L.divIcon({className:'cameraMarker',html:glyph,iconSize:[22,22],iconAnchor:[11,11]});
  }
  function readerSize(zoom) { return zoom < 9 ? 3.5 : zoom < 14 ? 5 : 7; }
  // The reader overlay has its own Leaflet 1.x canvas. One canvas paints every
  // feature, including closely spaced readers, without allocating DOM markers.
  function paintReader(layer) {
    if (!this._drawing || layer._empty()) return;
    const ctx=this._ctx, p=layer._point, z=this._map.getZoom(), size=readerSize(z);
    const x=p.x, y=p.y, h=size*.65;
    ctx.fillStyle='#8b5cf6';ctx.strokeStyle='#fff';ctx.lineWidth=z<9?.7:1.1;
    ctx.globalAlpha=.85;
    ctx.beginPath();ctx.moveTo(x-size,y-h);ctx.lineTo(x-size*.45,y-h);ctx.lineTo(x-size*.25,y-h-1.7);
    ctx.lineTo(x+size*.3,y-h-1.7);ctx.lineTo(x+size*.5,y-h);ctx.lineTo(x+size,y-h);
    ctx.lineTo(x+size,y+h);ctx.lineTo(x-size,y+h);ctx.closePath();ctx.fill();ctx.stroke();
    ctx.beginPath();ctx.arc(x,y,size*.36,0,Math.PI*2);ctx.stroke();
    if (z>=15) {
      const angles=layer.readerBearings ||= bearings(layer.feature?.properties);
      for (const degrees of angles) {
        const a=degrees*Math.PI/180, dx=Math.sin(a),dy=-Math.cos(a);
        ctx.beginPath();ctx.moveTo(x+dx*13,y+dy*13);
        ctx.lineTo(x+dx*9-dy*2.2,y+dy*9+dx*2.2);
        ctx.lineTo(x+dx*9+dy*2.2,y+dy*9-dx*2.2);ctx.closePath();ctx.fill();ctx.stroke();
      }
    }
    ctx.globalAlpha=1;
  }
  return {bearings,caption,icon,readerSize,paintReader};
})();
if (typeof module !== 'undefined') module.exports=CameraSymbols;
