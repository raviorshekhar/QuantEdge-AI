"""Local-only static assets. Financial values and decision eligibility come from the backend."""

_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>QuantEdge AI · Paper desk</title><link rel="stylesheet" href="/app.css">
<script defer src="/app.js"></script></head><body>
<header><div class="line"><strong><svg width="27" height="24" viewBox="0 0 27 24" aria-hidden="true">
<path d="M2 22L13 3h11L13 22z" stroke="currentColor" fill="none" stroke-width="3"/><path d="M17 17l7 6" stroke="currentColor" stroke-width="3"/></svg>
QuantEdge <b>AI</b></strong><span class="tag" id="badge">Paper only · Live disabled</span></div></header>
<div class="shell">
<nav aria-label="Workspace"><small>Trading desk</small>
<button id="nav-workspace" data-page="workspace">Workspace</button>
<button id="nav-journal" data-page="journal">Journal</button>
<button id="nav-strategy" data-page="strategy">Strategy</button>
<button id="nav-backtesting" data-page="backtesting">Backtesting</button>
<button id="nav-settings" data-page="settings">Settings</button>
<div class="rail"><small>Data mode</small><p id="mode">Offline</p><small>Connection</small><p id="connection">Local only</p></div>
</nav><main>
<div class="line"><div><small id="source">Loading local snapshot</small><h1 id="instrument">NIFTY Futures</h1>
<div id="contract"></div></div><div class="end"><div id="status" role="status">Connecting to journal…</div><div id="clock"></div></div></div>
<div id="warning" class="warn" role="alert" hidden></div>
<div class="line controls" id="demo" hidden><small id="replay"></small><div class="buttons"><div class="buttons" id="actions"></div>
<label>Speed <select id="speed"><option value="1">1×</option><option value="2">2×</option><option value="5">5×</option><option value="10">10×</option></select></label></div>
<progress id="progress" value="0" max="1" aria-label="Session progress"></progress></div>
<div id="notice" role="alert"></div><div id="stats"></div>
<div class="layout" data-panel="workspace">
<section><div class="line"><h2>Price action <small>1m · IST</small></h2>
<div class="buttons"><button id="minus" title="Zoom out" aria-label="Zoom out">−</button>
<button id="plus" title="Zoom in" aria-label="Zoom in">+</button>
<button id="fit">Fit session</button><button id="latest">Latest</button></div></div>
<div id="ohlc"></div>
<div id="chart" tabindex="0" aria-label="Completed candles. Use left and right arrows to inspect, plus and minus to zoom."></div>
<div id="levels"></div><div class="note">Drag to pan · Scroll to zoom · Point or tap to inspect</div></section>
<aside><section><div class="line"><h2>Signal review</h2><strong id="timer"></strong></div>
<div id="setup"></div><div id="decision" class="buttons"></div></section>
<section id="book" hidden><h2>Indicative depth</h2><div id="depth"></div><p class="note">Exchange quote age unknown · No execution</p></section>
<section id="exposure"><h2>Position &amp; risk</h2><div id="position"></div></section></aside>
</div>
<section data-panel="workspace journal"><h2>Signal history <small>Planned levels</small></h2><div id="signals"></div></section>
<section data-panel="journal" hidden><h2>Trade journal <small>Realized · INR</small></h2>
<div class="buttons filters"><label>Side <select id="journal-side"><option value="">All</option><option>LONG</option><option>SHORT</option></select></label>
<label>Exit <select id="journal-exit"><option value="">All</option></select></label>
<input type="search" id="journal-search" placeholder="Search ID or reason" aria-label="Search trades" maxlength="140">
<button id="clear-filters">Clear</button></div>
<div id="trades"></div><div id="trade-detail" hidden></div></section>
<section data-panel="journal" hidden><h2>Lifecycle events</h2><div id="events"></div></section>
<section data-panel="strategy" hidden>
<small>ORB v1 · Research only</small><h2>Opening range breakout</h2>
<p>Freeze the first 15 completed one-minute candles. Only the first close strictly beyond the range qualifies. Boundary touches and wicks do not confirm a breakout.</p>
<div id="rules"></div><p class="note">Historical pricing assumes zero delay at the next open. Manual simulation requires fresh executable depth after acceptance. A last trade cannot fill an order. No retry, one fill per session.</p>
<button id="review-signal">Review on chart →</button></section>
<section data-panel="backtesting" hidden>
<small>Replay diagnostics</small><h2>Session review</h2><div id="summary"></div>
<p class="note" id="scope"></p><button id="run-end">Run replay to session close</button>
<button id="review-journal">Inspect journal →</button></section>
<section data-panel="settings" hidden>
<small>Browser preferences</small><h2>Workspace settings</h2>
<label class="choice"><input id="show-levels" type="checkbox" checked> Show range and trade levels</label>
<label class="choice"><input id="compact" type="checkbox"> Compact chart height</label>
<label class="choice">Replay speed <select id="default-speed"><option value="1">1×</option><option value="2">2×</option><option value="5">5×</option><option value="10">10×</option></select></label>
<p class="note">Chart preferences and speed are stored in this browser. Switching modes requires launching the desired local session. Live connectivity and financial parameters cannot be changed here.</p>
<button id="restore">Restore display defaults</button></section>
<footer>Private workspace · All times IST · No broker orders</footer>
</main></div></body></html>"""

_CSS = """
:root{color-scheme:dark;--ink:#eff4fa;--mute:#99abc2;--up:#59ddbc;--down:#ff8695;--gold:#ffc776;--line:#26364a;--blue:#88baff}
*{box-sizing:border-box}
body{margin:0;background:#0a101b;color:var(--ink);font:14px/1.43 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main,header>div{max-width:1500px;margin:auto;padding:0 4%}main{padding-block:25px}
header{border-bottom:1px solid var(--line);background:#0e1725}header>div{min-height:65px}
header strong{display:flex;align-items:center;font-size:20px;letter-spacing:-.7px}header svg,header b{color:var(--up);margin-right:10px}header b{margin-left:5px}
.line,.buttons,#levels,.row{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
.line,.row{justify-content:space-between}.end{text-align:right}#status,#timer,.warn,#notice{color:var(--gold);font-weight:600}
h1,h2{font-size:32px;line-height:1.2;margin:5px 0;letter-spacing:-.7px}h2{font-size:17px;letter-spacing:-.3px}
h2 small{margin-left:7px}small,th,.tag{color:var(--mute);font-size:11px;text-transform:uppercase;letter-spacing:1px;font-weight:650}
.tag,.warn{color:var(--gold);background:#2c231a;border:1px solid #65482c;border-radius:6px;padding:6px 12px}
.warn,.controls,#notice:not(:empty){margin-top:15px;padding:11px 15px}
[hidden]{display:none!important}button{font:inherit;font-size:13px;color:var(--ink);background:#1b2a3f;border:1px solid #32455f;border-radius:6px;padding:7px 11px;min-width:35px;cursor:pointer;font-weight:600}
button:hover{background:#2b425e}button:disabled{opacity:.5;cursor:default}button:focus-visible,#chart:focus-visible{outline:2px solid var(--blue)}
#decision button{flex:1;margin-top:10px}#accept{background:var(--up);color:#102c26}#reject{color:var(--down)}
#stats,.layout,aside{display:grid;gap:14px}#stats{grid-template-columns:repeat(4,minmax(0,1fr));margin-block:18px}
.layout{grid-template-columns:minmax(0,1fr) minmax(320px,29%)}aside{align-content:start}
section,article,.controls{background:#111c2c;border:1px solid var(--line);border-radius:13px;min-width:0}
section,article{padding:17px 20px}main>section{margin-top:15px;overflow:auto}
article strong{display:block;font-size:24px;margin-top:6px;letter-spacing:-.4px}
#contract,#clock,#ohlc,.note,footer,.empty,article div,.row span:first-child{font-size:12px;color:var(--mute)}
.row{padding:4px 0;font-size:13px}#setup,#position,.note{margin-top:10px}.empty{padding-block:17px}
#ohlc{min-height:32px;margin-top:10px}#chart{width:100%;cursor:crosshair;touch-action:pan-y}#chart svg{display:block}
#levels{margin-top:6px;font-size:12px;gap:8px 15px}
.up,.target{color:var(--up)}.down,.stop{color:var(--down)}.entry{color:var(--gold)}.orb{color:var(--blue)}
table{margin-top:14px;width:100%;border-collapse:collapse;font-size:13px;text-align:left}td,th{border-top:1px solid var(--line);padding:9px 6px}td{white-space:nowrap}td:last-child{white-space:normal;word-break:break-all;max-width:150px;color:var(--mute);font:11px monospace}
footer{padding-top:18px}#notice:not(:empty){background:#281e24}
@media(max-width:1100px){.layout{display:block}aside{margin-top:14px;grid-template-columns:1fr 1fr}table,tbody,tr{display:block}thead{display:none}tr{display:grid;grid-template-columns:repeat(4,1fr)}td{display:grid;font-size:13px}td::before{content:attr(data-title);color:var(--mute);font:11px system-ui}td:last-child{max-width:none;grid-column:1/-1}}
@media(max-width:720px){.end{text-align:left}#stats, tr{grid-template-columns:repeat(2,minmax(0,1fr))}aside{grid-template-columns:1fr}header strong{font-size:16px}header svg{width:19px;margin-right:6px}header b{margin-right:0}.tag{padding:5px;font-size:9px;letter-spacing:.3px}article strong{font-size:18px}section,article{padding:12px}#stats,aside{gap:8px}.buttons{gap:6px}button{min-height:40px}h1{font-size:27px}small{font-size:10px}#clock{font-size:11px}}
.shell{display:grid;grid-template-columns:186px minmax(0,1fr);max-width:1740px;margin:auto}
main{margin:0;padding:24px;min-width:0;max-width:none}
header>div{max-width:1740px;padding:0 24px}
nav{padding:25px 14px;background:#0e1725;border-right:1px solid var(--line);min-height:calc(100vh - 66px)}
nav small{display:block;margin:0 10px 16px}
nav button{display:flex;align-items:center;gap:10px;border-color:transparent;background:transparent;color:var(--mute);text-align:left;width:100%;padding:12px 10px;margin-bottom:4px}
nav button[aria-current]{color:var(--up);background:#123336;border-color:#255153}
.rail{margin-top:34px;border-top:1px solid var(--line);padding-top:26px}.rail p{margin:-9px 10px 20px;color:#cfdeee;font-size:13px}
h1{font-size:27px}article strong{font-size:21px}
input,select{color:var(--ink);background:#101a29;padding:8px;border:1px solid #384b63;border-radius:6px;font:inherit;accent-color:var(--up);min-width:0}
label{font-size:12px;color:var(--mute)}
.choice{display:flex;gap:10px;align-items:center;padding:14px 0;border-top:1px solid var(--line);font-size:14px;color:var(--ink)}
#play{background:var(--up);color:#08241c;border-color:transparent}
#play[aria-pressed=true]{background:var(--gold)}
progress{width:100%;height:5px;accent-color:var(--up)}
.filters{margin-top:16px}#trade-detail{margin-top:14px;border:1px solid #30526d;background:#0b1727;border-radius:8px;padding:16px}
#rules,#summary{max-width:700px;margin:20px 0}#rules .row,#summary .row{border-bottom:1px solid var(--line);padding:11px 0}
section p{max-width:80ch;line-height:1.7;color:#c3d3e5}
section p+button{margin-top:10px}
@media(max-width:1450px){#signals table,#trades table,#signals tbody,#trades tbody{display:block}#signals thead,#trades thead{display:none}#signals tr,#trades tr{display:grid;grid-template-columns:repeat(5,minmax(0,1fr))}#signals td,#trades td{display:grid}#signals td:before,#trades td:before{content:attr(data-title);font-size:11px;color:var(--mute)}td:last-child{max-width:none;grid-column:1/-1}}
@media(max-width:1080px){.shell{display:block}nav{min-height:0;padding:6px 12px;display:flex;overflow:auto;gap:3px}nav small,.rail{display:none}nav button{width:auto;min-width:max-content;margin:0}main{padding:14px}}
@media(max-width:720px){header>div{padding-inline:12px}#signals tr,#trades tr{grid-template-columns:repeat(2,minmax(0,1fr))}.controls{padding:10px}article strong{font-size:16px}nav{padding:6px}nav button{font-size:12px;padding:8px}nav svg{display:none}input,select{max-width:100%}}
"""

_JS = """
'use strict';
const el=id=>document.getElementById(id);
const node=(tag,text='',cls='')=>{
  const n=document.createElement(tag);n.textContent=text??'—';n.className=cls;return n;
};
const numeric=x=>x!=null && x!=='' && Number.isFinite(Number(x));
const amount=x=>numeric(x)?Number(x).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:8}):'—';
const sign=x=>Number(x)>0?'up':Number(x)<0?'down':'';
const time=(x,axis=false)=>!x||isNaN(Date.parse(x))?'—':new Date(x).toLocaleString('en-GB',{
  timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',...(axis?{}:{second:'2-digit'})});
function row(id,label,value,cls=''){
  const line=node('div','','row');
  line.append(node('span',label),node('span',value,cls));el(id).append(line);
}
function table(id,rows,fields){
  const box=el(id);box.replaceChildren();
  if(!rows.length){box.append(node('div','No '+id+' recorded.','empty'));return;}
  const grid=node('table'), head=node('thead'), line=node('tr'),body=node('tbody');
  for(const title of Object.values(fields))line.append(node('th',title));
  head.append(line);grid.append(head,body);
  for(const item of [...rows].reverse()){
    const tr=node('tr');
    for(const [k,label] of Object.entries(fields)){
      const v=item[k], money=['entry','stop','target','exit','charges','gross','net','opening_fee','closing_fee'].includes(k);
      const cell=node('td',money?amount(v):['generated','expires','opened','closed','at'].includes(k)?time(v):v||'—',
        ['gross','net'].includes(k)?sign(v):'');
      cell.dataset.title=label;tr.append(cell);
    }
    body.append(tr);
  }
  box.append(grid);
}
let data=null,limit=null,offset=0,inspect=null,drag=null,geom=null;
const box=el('chart'),clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
function chart(){
  const bars=data?.candles||[],p=data?.position,s=data?.signals?.at(-1),r=data?.opening_range;
  const levels=[['OR high',r?.high,'orb','#88baff','3 4'],['OR low',r?.low,'orb','#88baff','3 4']];
  const active=p||(s?.status==='PENDING'?s:null);
  if(active)levels.push([p?'Fill':'Plan',active.entry,'entry','#ffc776',''],
                        ['Stop',active.stop,'stop','#ff8695','7 4'],['Target',active.target,'target','#59ddbc','10 4 2 4']);
  box.replaceChildren();el('ohlc').textContent='';el('levels').replaceChildren();geom=null;
  if(!bars.length){box.append(node('div','Waiting for completed candles.','empty'));return;}
  const n=Math.min(limit??bars.length,bars.length);
  offset=clamp(offset,0,bars.length-n);
  const start=bars.length-n-offset,shown=bars.slice(start,start+n);
  if(!el("show-levels").checked)levels.length=0;
  const W=box.clientWidth,H=el("compact").checked?224:W>600?342:267,plot=W-73,pad=10,base=H-25;
  if(plot<1)return;
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
  svg.setAttribute('width',W);svg.setAttribute('height',H);
  svg.setAttribute('role','img');svg.setAttribute('aria-label','Completed one-minute candles');
  function draw(tag,attrs,text=''){
    const elem=document.createElementNS(ns,tag);
    for(const [k,v] of Object.entries(attrs))elem.setAttribute(k,v);
    elem.textContent=text;svg.append(elem);return elem;
  }
  const values=shown.flatMap(b=>[Number(b.high),Number(b.low)]).concat(levels.map(a=>a[1]).filter(numeric).map(Number));
  const hi=Math.max(...values),lo=Math.min(...values),dy=base-pad*2;
  const y=v=>hi===lo?base/2:pad+dy*(hi-Number(v))/(hi-lo);
  const step=plot/n,x=i=>(i+.5)*step;
  geom={step,start,n,H,plot};
  for(let i=0;i<=5;i++){
    const v=lo+(hi-lo)*i/5;
    draw('line',{x1:0,x2:plot,y1:y(v),y2:y(v),stroke:'#28374d'});
    draw('text',{x:plot+5,y:y(v)+4,fill:'#99abc2','font-size':11},amount(v));
    if(hi===lo)break;
  }
  shown.forEach((b,i)=>{
    const color=Number(b.close)>=Number(b.open)?'#59ddbc':'#ff8695';
    draw('line',{x1:x(i),x2:x(i),y1:y(b.high),y2:y(b.low),stroke:color,'stroke-width':Math.min(1,step)});
    const w=Math.min(step*.7,18);
    draw('rect',{x:x(i)-w/2,y:Math.min(y(b.open),y(b.close)),width:w,height:Math.max(1.3,Math.abs(y(b.open)-y(b.close))),fill:color});
    if(i%Math.ceil(n/Math.max(1,Math.floor(plot/68)))===0)
      draw('text',{x:clamp(x(i)-13,0,plot-30),y:H-5,fill:'#99abc2','font-size':11},time(b.timestamp,true));
  });
  for(const [label,v,cls,color,dash] of levels){
    if(!numeric(v))continue;
    draw('line',{x1:0,x2:plot,y1:y(v),y2:y(v),stroke:color,'stroke-dasharray':dash,'stroke-width':1.5});
    el('levels').append(node('span',label+' '+amount(v),cls));
  }
  if(inspect!=null){
    inspect=clamp(inspect,0,n-1);
    const at=x(inspect),cy=y(shown[inspect].close);
    draw('path',{d:'M'+at+' 0V'+base+' M0 '+cy+'H'+plot,stroke:'#dae6f6','stroke-dasharray':'4 3'});
    draw('circle',{cx:at,cy,r:4,fill:'#fff',stroke:'#09101d'});
  }
  const b=shown[inspect??n-1];
  el('ohlc').textContent=[time(b.timestamp,true),...['open','high','low','close'].map(k=>k[0].toUpperCase()+' '+amount(b[k]))].join('   ·   ');
  box.append(svg);
}
function zoom(f,anchor=1){
  if(!geom)return;
  const total=data.candles.length;
  limit=clamp(Math.round(geom.n*f),Math.min(total,6),total);
  offset+=Math.round((geom.n-limit)*(1-anchor));inspect=null;chart();
}
function pan(delta){offset+=delta;inspect=null;chart()}
el('plus').onclick=()=>zoom(.7);el('minus').onclick=()=>zoom(1.5);
el('fit').onclick=()=>{offset=0;inspect=null;limit=null;chart()};
el('latest').onclick=()=>{offset=0;inspect=null;limit=box.clientWidth>600?60:30;chart()};
box.addEventListener('wheel',e=>{
  if(!geom||e.ctrlKey)return;
  e.preventDefault();zoom(e.deltaY>0?1.3:.75,clamp((e.clientX-box.getBoundingClientRect().left)/geom.plot,0,1));
},{passive:false});
function pointer(e){
  if(!geom)return;
  if(drag){offset=drag.start+Math.round((e.clientX-drag.x)/geom.step)}
  inspect=Math.floor((e.clientX-box.getBoundingClientRect().left)/geom.step);
  chart();
}
box.onpointerdown=e=>{if(geom){box.setPointerCapture(e.pointerId);drag={x:e.clientX,start:offset};pointer(e)}};
box.onpointermove=pointer;
box.onlostpointercapture=()=>{drag=null};
box.onpointerleave=e=>{if(!drag&&e.pointerType==='mouse'){inspect=null;chart()}};
box.onkeydown=e=>{
  if(!geom)return;
  if(['ArrowLeft','ArrowRight'].includes(e.key)){
    e.preventDefault();inspect=(inspect??geom.n-1)+(e.key==='ArrowLeft'?-1:1);
    if(inspect<0)offset++;if(inspect>=geom.n)offset--;chart();
  }else if(e.key==='+')zoom(.7);else if(e.key==='-')zoom(1.5);
};
new ResizeObserver(chart).observe(box);
let capability=location.hash.slice(1);
try{
  const key='qe.auth.'+location.host;
  if(capability)sessionStorage.setItem(key,capability);
  else capability=sessionStorage.getItem(key)||'';
}catch{}

if(location.hash)history.replaceState(null,'',location.pathname);
let busy=false,playing=false;
const button=(text,id,onclick)=>{
  const b=node('button',text);b.id=id;b.onclick=onclick;return b;
};
let resetArmed=false,detailID=null,current='workspace';
const icons=['M2 15h3l3-9 4 13 3-9 3 5h4','M5 3h15v18H5z M9 3v18 M12 9h5 M12 13h5','M4 19L18 5 M11 5h7v7 M4 6h3 M16 18h4','M4 20V9 M10 20V4 M16 20v-7 M22 20V6','M3 6h6m4 0h8 M3 12h12m4 0h2 M3 18h3m4 0h11 M9 4h4v4H9z M15 10h4v4h-4z M6 16h4v4H6z'];
function pref(key,fallback){
  try{return localStorage.getItem('qe.'+key)??fallback}catch{return fallback}
}
function save(key,v){try{localStorage.setItem('qe.'+key,v)}catch{}}
function navigate(page){
  if(!el('nav-'+page))page='workspace';
  current=page;save('page',page);
  document.querySelectorAll('[data-panel]').forEach(panel=>panel.hidden=!panel.dataset.panel.split(' ').includes(page));
  document.querySelectorAll('[data-page]').forEach(btn=>{
    if(btn.dataset.page===page)btn.setAttribute('aria-current','page');else btn.removeAttribute('aria-current')
  });
  if(page==='workspace')chart();
  window.scrollTo(0,0);
}
document.querySelectorAll('[data-page]').forEach((btn,i)=>{
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
  for(const [k,v] of Object.entries({width:18,height:18,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':1.8,'aria-hidden':true}))svg.setAttribute(k,v);
  path.setAttribute('d',icons[i]);svg.append(path);btn.prepend(svg);
  btn.onclick=()=>navigate(btn.dataset.page);
});
el('review-signal').onclick=()=>navigate('workspace');
el('review-journal').onclick=()=>navigate('journal');
function speed(v){
  if(!['1','2','5','10'].includes(v))v='1';
  el('default-speed').value=el('speed').value=v;save('speed',v);
}
for(const id of ['speed','default-speed'])el(id).onchange=e=>speed(e.target.value);
speed(pref('speed','1'));
for(const id of ['show-levels','compact']){
  el(id).checked=pref(id,id==='compact'?'0':'1')==='1';
  el(id).onchange=()=>{save(id,el(id).checked?'1':'0');chart()};
}
el('restore').onclick=()=>{
  for(const id of ['show-levels','compact']){el(id).checked=id==='show-levels';el(id).onchange()}
  speed('1');
};
navigate(pref('page','workspace'));
function journal(){
  const trades=data?.trades||[],choice=el('journal-exit'),saved=choice.value;
  const reasons=[...new Set(trades.map(t=>t.reason).filter(Boolean))];
  if(choice.length!==reasons.length+1||reasons.some((r,i)=>choice.options[i+1].value!==r)){
    choice.replaceChildren(new Option('All',''),...reasons.map(r=>new Option(r,r)));
    if(reasons.includes(saved))choice.value=saved;
  }
  const side=el('journal-side').value,query=el('journal-search').value.toLowerCase().trim();
  const matches=trades.filter(t=>(!side||side===t.direction)&&(!choice.value||choice.value===t.reason)&&
    (t.trade_id+' '+t.reason).toLowerCase().includes(query));
  table('trades',matches,{direction:'Side',quantity:'Units',opened:'Opened',closed:'Closed',entry:'Entry',exit:'Exit',charges:'Charges',net:'Net',reason:'Reason'});
  if(!matches.length&&trades.length)el('trades').textContent='No matching trades. Clear filters to see all trades.';
  const info=el('trade-detail');info.hidden=true;info.replaceChildren();
  [...matches].reverse().forEach((t,i)=>{
    const active=t.trade_id===detailID;
    const btn=button(active?'Close details':'Trade details','trade-'+i,()=>{
      detailID=active?null:t.trade_id;journal();
    });
    btn.setAttribute('aria-expanded',active);el('trades').append(btn);
    if(!active)return;
    info.hidden=false;
    info.append(node('h2',t.direction+' · '+t.reason),node('small',t.trade_id));
    for(const [k,label] of Object.entries({entry:'Entry',exit:'Exit',gross:'Gross P&L',opening_fee:'Opening fees',closing_fee:'Closing fees',charges:'Total charges',net:'Realized net P&L'}))
      row('trade-detail',label,amount(t[k]));
  });
}
for(const key of ['journal-side','journal-exit','journal-search'])el(key).oninput=journal;
el('clear-filters').onclick=()=>{for(const key of ['journal-side','journal-exit','journal-search'])el(key).value='';journal()};
function pages(d,done,interactive){
  const signal=d.signals?.at(-1),bt=d.backtest;
  el('mode').textContent=d.observation?'Observation':d.demo?'Synthetic':d.historical?'Historical':'Read only';
  el('rules').replaceChildren();el('summary').replaceChildren();
  row('rules','Range high / low',amount(d.opening_range?.high)+' / '+amount(d.opening_range?.low));
  row('rules','Stop','Opposite boundary');row('rules','Target','2R from fill');
  row('rules','Signal expiry','1 minute · exclusive');
  row('rules','Current setup',signal?.status||'No active proposal');
  row('summary','Completed candles',String(d.candles?.length||0));
  if(!d.historical&&!d.observation)row('summary','Manual simulation · closed trades',String(d.trades?.length??'—'));
  if(!d.historical&&!d.observation)row('summary','Manual simulation · net INR',amount(d.net));
  if(bt){
    row('summary','Research replay · exits',bt.reason);
    row('summary','Research trades',bt.trades);
    for(const [k,label] of Object.entries({gross:'Gross INR',net:'Net INR',charges:'Charges INR',drawdown:'Max drawdown (%)'}))row('summary','Research · '+label,amount(bt[k]));
  }
  el('scope').textContent=d.demo?'Synthetic exercise only. At session close the backend compares the research strategy’s optimistic next-open fills with your manual simulation. Finishing expires pending decisions.':'Historical prices alone cannot establish executable fills. No automatic strategy comparison in this view.';
  el('run-end').hidden=!d.demo||!interactive||done;
  el('run-end').onclick=()=>act('FINISH');
}
function render(d){
  data=d;
  const h=d.health||{},v=d.valuation||{},p=d.position,s=d.signals?.at(-1);
  const demo=(d.demo===true||d.historical===true) && !!capability;
  const bad=d.observation?h.status!=='OBSERVING':d.recovery==="Recovery required"||['STALE','DISCONNECTED','HALTED','HISTORY_CONFLICT','UNRESOLVED','AUTH_REQUIRED','SYNCING'].includes(h.status);
  el('instrument').textContent=d.historical?'Historical replay':'NIFTY Futures';
  el('source').textContent=d.source||'Unavailable';
  el('contract').textContent=d.contract||d.candles?.at(-1)?.instrument_id||'No contract loaded';
  el('badge').textContent=d.observation?'Observation only · Execution disabled':'Paper only · Live disabled';
  el('connection').textContent=d.observation?h.status:'Local only';
  el('status').textContent=d.observation?[h.status,h.market,d.recovery].join(' · '):[h.status||'Unknown',d.recovery||'Offline',h.fresh?'Fresh in replay':'No live feed'].join('  ·  ');
  el('clock').textContent='Received '+time(h.last_received)+' IST    ·    Last trade '+time(h.last_trade)+' IST';
  if(d.observation&&numeric(h.update_age_ms))el('clock').textContent+=' · Ages (ms) update '+h.update_age_ms+' / envelope '+h.envelope_age_ms+' / trade '+(h.trade_age_ms??'—');
  el('warning').hidden=!bad;
  el('book').hidden=!d.observation;
  el('exposure').hidden=!!d.observation;
  table('depth',[...(d.depth||[])].reverse(),{bid_qty:'Size',bid:'Bid',ask:'Ask',ask_qty:'Size'});
  el('warning').textContent=bad&&d.observation?'No current observation · Indicative prices withheld':bad?(p?'Open exposure · ':'')+'Feed unavailable. Check journal before continuing.':'';
  el('demo').hidden=!demo;
  el('replay').textContent=(d.historical?'Historical ':'Simulated ')+time(d.now)+' IST   ·   '+(d.candles?.length||0)+' / '+d.total+' bars';
  const done=d.candles?.length>=d.total;
  if(done||!demo||bad)playing=false;
  el('tick').textContent=d.historical?'+1 min':'+1 sec';
  el('step').hidden=!!d.historical;
  el('play').setAttribute('aria-pressed',playing);
  el('progress').max=d.total||1;el('progress').value=d.candles?.length||0;
  el('reset').textContent=resetArmed?'Confirm reset':'Reset';
  el('play').textContent=playing?'Pause':'Play';
  for(const b of el('actions').children)b.disabled=busy||(b.id==='reset'&&!!p)||((bad||done)&&!['reload','reset'].includes(b.id));
  el('stats').replaceChildren();
  for(const [k,value,hint] of d.observation?[
    ['Last trade',bad?null:h.price,h.trade_stale?'Stale or unavailable':'Trade time '+time(h.last_trade)+' IST'],
    ['Best bid',d.bid,'Indicative · INR'],['Best ask',d.ask,'Indicative · INR'],
    ['Depth levels',d.depth?.length,'Envelope '+time(h.envelope)+' IST']]:[
    ['Recorded price',bad?null:h.price,d.bid&&d.ask?'Bid '+amount(d.bid)+' · Ask '+amount(d.ask):'Last reported · INR'],
    ['Est. unrealized',v.fresh&&!bad?v.unrealized:null,v.source?v.source+' · '+time(v.as_of)+' · '+(v.fresh&&!bad?'Fresh':'Stale'):'No executable mark'],
    ['Realized gross',d.gross,'Closed trades · INR'],['Realized net',d.net,'After charges · INR']]){
    const a=node('article');a.append(node('small',k),node('strong',k==='Depth levels'?String(value):amount(value),d.observation||k==='Recorded price'?'':sign(value)),node('div',hint));el('stats').append(a);
  }
  chart();
  el('position').replaceChildren();
  if(!p)el('position').append(node('div','No open paper position.','empty'));
  else{
    row('position','Exposure',p.direction+' · '+p.quantity+' units');
    row('position','Opened',time(p.opened)+' IST');
    for(const [key,label,cls] of [['entry','Fill','entry'],['stop','Effective stop','down'],['target','Effective target','up'],
      ['planned','Planned price risk'],['risk','Filled price risk'],['margin','Margin'],['costs','Estimated stop costs'],['estimate','Estimated loss at stop']])
      row('position',label,amount(p[key]),cls);
    el('position').append(node('div','Gaps may increase losses beyond the estimate.','note'));
  }
  el('setup').replaceChildren();
  const pending=s?.status==='PENDING';
  el('timer').textContent=pending&&numeric(d.remaining)?d.remaining+'s left':'';
  if(!s)el('setup').append(node('div',d.observation?'No observed breakout · Requires complete opening history and configured cutoff.':d.historical?'Historical price replay · decisions disabled.':'Waiting for an eligible breakout.','empty'));
  else{
    row('setup',s.direction,s.status);
    if(pending){
      row('setup','Proposed entry',amount(s.entry),'entry');
      row('setup','Stop / target',amount(s.stop)+' / '+amount(s.target));
      row('setup','Expires',time(s.expires)+' IST');
    }
    if(s.reason)row('setup','Reason',s.reason);
  }
  el('decision').hidden=!(demo&&d.demo&&pending);
  for(const b of el('decision').children)b.disabled=busy||bad||!numeric(d.remaining)||Number(d.remaining)<=0;
  table('signals',d.signals||[],{direction:'Side',status:'Decision',reason:'Reason',generated:d.observation?'Confirming close':'Available',expires:'Expires',entry:'Entry',stop:'Stop',target:'Target',signal_id:'Signal ID'});
  journal();pages(d,done,demo);
  table('events',d.events||[],{at:'Time',type:'Event',reason:'Reason'});
}
async function request(action){
  if(busy||action&&(!(data?.demo||data?.historical)||!capability))return;
  busy=true;
  for(const b of document.querySelectorAll('#actions button,#decision button'))b.disabled=true;
  try{
    const headers=capability?{Authorization:'Bearer '+capability}:{};
    const opts={headers,cache:'no-store',redirect:'error',signal:AbortSignal.timeout(10000)};
    if(action){
      headers['Content-Type']='application/json';
      opts.method='POST';
      opts.body=JSON.stringify({action,revision:data.revision,signal_id:data.signals?.at(-1)?.signal_id??null});
    }
    const resp=await fetch(action?'/action':'/snapshot',opts);
    if(!resp.ok)throw Error(String(resp.status));
    const d=await resp.json();
    busy=false;
    if(action==='RESET'){limit=inspect=detailID=null;offset=0;el('clear-filters').click()}
    if((action&&action!=='TICK')||el('notice').textContent.startsWith('Snapshot unavailable'))el('notice').textContent='';
    render(d);
  }catch(error){
    playing=false;busy=false;
    el('notice').textContent=error.message==='403'?'Access denied. Reopen the private launcher for this session.':
      error.message==='409'?'Action declined. Review the latest session state before continuing.':
      action?'Action unconfirmed. Check refreshed journal before retrying.':'Snapshot unavailable. Check the local session.';
    render({source:'Snapshot unavailable',health:{status:'DISCONNECTED'}});
    for(const key of ['setup','position','signals','trades','events'])el(key).replaceChildren(node('div','Unavailable','empty'));
    if(action)await request();
  }
}
function act(action){
  playing=false;
  if(action==='RESET'&&!resetArmed){
    resetArmed=true;render(data);
    setTimeout(()=>{resetArmed=false;el('reset').textContent='Reset'},4000);return;
  }
  resetArmed=false;
  request(action);
}
el('actions').append(button('Play','play',()=>{playing=!playing;render(data)}));
for(const [key,label] of [['TICK','+1 sec'],['STEP','+1 min'],['FAST','+30 min'],['FINISH','Finish'],['RELOAD','Recover'],['RESET','Reset']])
  el('actions').append(button(label,key.toLowerCase(),()=>act(key)));
for(const k of ['Accept','Reject'])el('decision').append(button(k,k.toLowerCase(),()=>act(k.toUpperCase())));
document.addEventListener('visibilitychange',()=>{if(document.hidden){playing=false;if(data)render(data)}});
async function refresh(){
  await request(playing?'TICK':null);
  setTimeout(refresh,playing?1000/Number(el('speed').value):1000);
}
refresh();
"""
_ASSETS = {
    "/": ("text/html", _PAGE),
    "/app.css": ("text/css", _CSS),
    "/app.js": ("text/javascript", _JS),
}
