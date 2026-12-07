'use strict';

function addBaseMap(map) {
  const {PolygonSymbolizer, LineSymbolizer, CenteredTextSymbolizer, LineLabelSymbolizer} = protomapsL;
  const secondary = (_, feature) => feature.props.MTFCC !== 'S1100';
  const primary = (_, feature) => feature.props.MTFCC === 'S1100';
  const roadWidth = zoom => zoom < 6 ? 0.7 : zoom < 9 ? 1.2 : zoom < 13 ? 2.3 : 3.6;
  const paintRules = [
    {dataLayer:'land', symbolizer:new PolygonSymbolizer({fill:'#28343c'})},
    {dataLayer:'lakes', symbolizer:new PolygonSymbolizer({fill:'#152630'})},
    {dataLayer:'arteries', symbolizer:new LineSymbolizer({color:'#81949d',width:roadWidth})},
    {dataLayer:'roads', filter:secondary, symbolizer:new LineSymbolizer({
      color:'#596d79',width:z=>z<8?0.55:z<12?1.15:2.1
    })},
    {dataLayer:'roads', filter:primary, symbolizer:new LineSymbolizer({color:'#9aabad',width:roadWidth})},
  ];
  const labelRules = [
    {dataLayer:'cities',filter:(z,f)=>z>=Math.max(2,Number(f.props.min_zoom)||0),
     sort:(a,b)=>b.pop_max-a.pop_max,
     symbolizer:new CenteredTextSymbolizer({labelProps:['name'],font:'600 12px system-ui',
       fill:'#e1e9ec',stroke:'#202e38',width:2})},
    {dataLayer:'roads',minzoom:9,filter:primary,
     symbolizer:new LineLabelSymbolizer({labelProps:['FULLNAME'],font:'11px system-ui',
       fill:'#d9e6ec',stroke:'#28343c',width:2,repeatDistance:280})},
    {dataLayer:'towns',minzoom:9,
     symbolizer:new CenteredTextSymbolizer({labelProps:['name'],font:'11px system-ui',
       fill:'#c8d5da',stroke:'#24313b',width:2})},
    {dataLayer:'roads',minzoom:12,filter:secondary,
     symbolizer:new LineLabelSymbolizer({labelProps:['FULLNAME'],font:'11px system-ui',
       fill:'#bfced7',stroke:'#25343e',width:2,repeatDistance:300})},
  ];
  protomapsL.leafletLayer({
    url:'/basemap/us-2026-1/{z}/{x}/{y}.pbf',maxDataZoom:6,maxZoom:19,
    backgroundColor:'#152630',paintRules,labelRules,tileDelay:0,zIndex:0,
    attribution:'Bundled map · <a href="https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html">U.S. Census Bureau</a> · <a href="https://www.naturalearthdata.com/">Natural Earth</a>'
  }).addTo(map);

  const streets = L.tileLayer('/tiles/streets/{z}/{x}/{y}', {
    maxZoom:20, detectRetina:true, zIndex:2,
    attribution:'Streets © Esri, HERE, Garmin, USGS, OpenStreetMap contributors and the GIS User Community'
  });
  const checkbox = document.getElementById('streetDetail');
  const message = document.getElementById('streetDetailStatus');
  // Leave the bundled vectors visible under any street tiles the publisher cannot supply.
  const failed = new Set();
  const tileKey = e => [e.coords.z,e.coords.x,e.coords.y].join('/');
  function status() {
    message.textContent = checkbox.checked && failed.size ? 'Some street tiles are unavailable. The bundled map is visible in those areas.' : '';
  }
  streets.on('tileerror', e => {failed.add(tileKey(e)); status();});
  streets.on('tileload tileunload', e => {failed.delete(tileKey(e)); status();});
  try { checkbox.checked = localStorage.getItem('camgrid.streets') !== 'off'; } catch {}
  function showStreets() {
    if (checkbox.checked) streets.addTo(map);
    else {streets.remove(); failed.clear();}
    status();
  }
  checkbox.onchange = () => {
    try { localStorage.setItem('camgrid.streets', checkbox.checked ? 'on' : 'off'); } catch {}
    showStreets();
  };
  showStreets();
}
