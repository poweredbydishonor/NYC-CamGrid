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

  const options={maxNativeZoom:16,maxZoom:19};
  const streets=L.tileLayer('/tiles/base/{z}/{x}/{y}',{...options,zIndex:2,attribution:'Tiles © Esri'});
  const names=L.tileLayer('/tiles/labels/{z}/{x}/{y}',{...options,zIndex:3});
  const detail=L.layerGroup([streets,names]);
  const checkbox=document.getElementById('streetDetail');
  const message=document.getElementById('streetDetailStatus');
  function useBundled() {
    map.removeLayer(detail);
    checkbox.checked=false;
    message.textContent='Online detail unavailable. Showing the bundled road map.';
  }
  streets.on('tileerror',()=>{if(map.hasLayer(detail))useBundled();});
  names.on('tileerror',()=>{if(map.hasLayer(detail))useBundled();});
  checkbox.onchange=()=>{
    message.textContent='';
    if(checkbox.checked)detail.addTo(map);
    else map.removeLayer(detail);
  };
}
