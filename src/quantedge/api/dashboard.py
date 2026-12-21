"""A private, read-only paper monitor. No imports from provider or order clients."""

import json
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_FIELDS = {
    "health": "status last_received last_trade price fresh",
    "opening_range": "high low",
    "position": "direction quantity entry stop target risk opened margin planned costs estimate",
    "candles": "instrument_id timestamp open high low close",
    "signals": "signal_id direction status reason entry stop target generated expires",
    "trades": "trade_id direction quantity entry exit gross charges net reason opened closed opening_fee closing_fee",
}


def _pick(row: dict, fields: str) -> dict:
    result = {}
    for field in fields.split():
        value = row.get(field)
        if isinstance(value, Decimal):
            value = str(value)
        if isinstance(value, datetime):
            value = value.isoformat()
        if value is not None and type(value) not in (str, bool, int, float):
            raise ValueError("Expected scalar display data")
        result[field] = value
    return result


def _serialize(data: dict) -> bytes:
    result = _pick(data, "source gross net")
    for key, fields in _FIELDS.items():
        if key in ("candles", "signals", "trades"):
            result[key] = [_pick(row, fields) for row in data.get(key, [])]
        elif data.get(key) is not None:
            result[key] = _pick(data[key], fields)
        else:
            result[key] = None
    return json.dumps(result, allow_nan=False).encode()


def make_server(snapshot: Callable[[], dict], port: int) -> ThreadingHTTPServer:
    """Bind only IPv4 loopback. Caller owns lifecycle and supplies thread-safe data."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("Invalid dashboard port")

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            # Do not log arbitrary request paths or query strings.
            pass

        def _send(self, code, mime, body):
            self.send_response(code)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; connect-src 'self'; script-src 'self'; "
                "style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            host = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get_all("Host") != [host] or self.headers.get("Origin", f"http://{host}") != f"http://{host}":
                return self._send(403, "text/plain", b"Forbidden")
            if self.path == "/snapshot":
                try:
                    body = _serialize(snapshot())
                except Exception:
                    return self._send(503, "text/plain", b"Snapshot unavailable")
                return self._send(200, "application/json", body)
            if self.path not in _ASSETS:
                return self._send(404, "text/plain", b"Not found")
            mime, text = _ASSETS[self.path]
            self._send(200, mime, text.encode())

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>QuantEdge AI · Paper monitor</title><link rel="stylesheet" href="/app.css">
<script defer src="/app.js"></script></head><body>
<header><strong>QuantEdge <b>AI</b></strong><span>Paper only · Live disabled</span></header>
<main><div class="line"><div><small id="source">Waiting for source</small><h1>NIFTY Futures</h1>
<div id="contract"></div></div><div role="status" id="status">Connecting to local journal…</div></div>
<div id="clock"></div><div role="alert" id="warning" hidden></div>
<div class="stats" id="stats"></div>
<div class="layout">
<section><div class="line"><h2>Completed candles</h2><small>1 minute · IST</small></div>
<div id="chart"></div><div id="range"></div></section>
<section><h2>Paper position</h2><div id="position"></div><div id="risk-note" hidden>Risk at stop is an estimate. Gaps may increase losses.</div></section>
</div><section><h2>Signals &amp; decisions</h2><div id="signals"></div></section>
<section><h2>Trade journal</h2><div id="trades"></div></section>
<footer>Simulated only · INR · Times shown in Asia/Kolkata · No order placement</footer>
</main></body></html>"""

_CSS = """
*{box-sizing:border-box}body{margin:0;background:#0b111b;color:#e6edf7;font:15px system-ui,sans-serif}
header,main{max-width:1240px;margin:auto;padding:22px 4%}header,.line,.row{display:flex;
justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
header{border-bottom:1px solid #253042}strong{font-size:21px;letter-spacing:-.6px}
b,.up{color:#54dfbb}header span,#status{color:#ffca80;font-weight:600}
small,header span{font-size:12px;text-transform:uppercase;letter-spacing:1.2px}
h1{margin:4px 0;font-size:30px}h2{font-size:17px;margin:0}small,#clock,#contract,footer,.empty{color:#a2b2c9}
#clock,footer{font-size:13px;margin:15px 0}.stats,.layout{display:grid;gap:14px}
.stats{grid-template-columns:repeat(3,1fr)}.layout{grid-template-columns:2fr 1fr}
section,article{background:#121d2c;border:1px solid #24334a;border-radius:14px;padding:20px;min-width:0}
section{margin-top:14px}article div{font-size:clamp(16px,2.3vw,27px);margin-top:7px;font-weight:600}
article,.row,td{font-variant-numeric:tabular-nums}.row{padding:7px 0;border-bottom:1px solid #25334a}
#range{color:#84beff;font-size:13px}#status.up{color:#54dfbb}.down{color:#ff8a90}
svg{width:100%;display:block}#chart,#signals,#trades{overflow:auto}#chart{margin:15px 0}
#warning{background:#322718;color:#ffca80;padding:12px;border-radius:10px;margin-bottom:14px}
#risk-note{color:#ffca80;margin-top:12px;font-size:13px}
#source,#contract{overflow-wrap:anywhere;max-width:100%}.line>*{min-width:0}
.record{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;
margin-top:14px;font-variant-numeric:tabular-nums}
.record div{overflow-wrap:anywhere}.record small{display:block;margin-bottom:5px}
.record .id{grid-column:1/-1;color:#a2b2c9;font-size:13px}
.empty{padding:25px 0}@media(max-width:800px){.layout{display:block}.record{grid-template-columns:repeat(2,minmax(0,1fr))}section,article{padding:13px}.stats{gap:6px}small{font-size:10px}}
@media(max-width:560px){.stats{grid-template-columns:1fr 1fr}.stats article:first-child{grid-column:span 2}}
"""

_JS = """
'use strict';
const el=id=>document.getElementById(id);
const node=(tag,value='',cls='')=>{
  const n=document.createElement(tag); n.textContent=value??'—'; n.className=cls; return n;
};
const numeric=x=>x!==null && x!==undefined && x!=='' && Number.isFinite(Number(x));
const amount=x=>numeric(x)?Number(x).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:8}):'—';
const sign=x=>Number(x)>0?'up':Number(x)<0?'down':'';
const time=(x,axis=false)=>{
  if(!x || isNaN(Date.parse(x))) return '—';
  return new Date(x).toLocaleString('en-GB',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',
    ...(axis?{}:{day:'2-digit',month:'short',second:'2-digit'})});
};
function table(id,rows,fields){
  const box=el(id); box.replaceChildren();
  if(!rows.length){box.append(node('div','No '+id+' recorded.','empty'));return;}
  for(const row of [...rows].reverse()){
    const grid=node('div','','record');
    for(const [key,title] of Object.entries(fields)){
      const v=row[key], cell=node('div','',key.endsWith('_id')?'id':'');
      const text=['opened','closed','generated','expires'].includes(key)?time(v):
        ['entry','stop','target','exit','charges','gross','net','opening_fee','closing_fee'].includes(key)?amount(v):v;
      cell.append(node('small',title),node('span',text||'—',['gross','net'].includes(key)?sign(v):''));
      grid.append(cell);
    }
    box.append(grid);
  }
}
function chart(candles,range){
  const box=el('chart'), compact=box.clientWidth<500, bars=candles.slice(compact?-30:-60);
  box.replaceChildren();
  if(!bars.length){box.append(node('div','Waiting for completed candles.','empty'));return;}
  const ns='http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg');
  const width=compact?360:720;svg.setAttribute('viewBox','0 0 '+width+' 268');svg.setAttribute('role','img');
  svg.setAttribute('aria-label','Most recent completed one-minute candles');
  function add(tag,attrs,text=''){
    const n=document.createElementNS(ns,tag);
    for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);
    n.textContent=text;svg.append(n);return n;
  }
  const levels=[range?.high,range?.low].filter(numeric).map(Number);
  const values=bars.flatMap(b=>[Number(b.high),Number(b.low)]).concat(levels);
  const low=Math.min(...values),high=Math.max(...values);
  const y=v=>high===low?120:225-205*(Number(v)-low)/(high-low);
  const step=(width-110)/bars.length,x=i=>10+(i+.5)*step;
  for(let i=0;i<=4;i++){
    const price=low+i*(high-low)/4;
    add('line',{x1:0,x2:width-95,y1:y(price),y2:y(price),stroke:'#2a3950'});
    add('text',{x:width-90,y:y(price)+4,fill:'#aabbd4','font-size':12},amount(price));
    if(high===low)break;
  }
  bars.forEach((b,i)=>{
    const color=Number(b.close)>=Number(b.open)?'#54dfbb':'#ff8a90';
    add('line',{x1:x(i),x2:x(i),y1:y(b.high),y2:y(b.low),stroke:color});
    const w=Math.min(16,step*.67);
    const rect=add('rect',{x:x(i)-w/2,y:Math.min(y(b.open),y(b.close)),width:w,
      height:Math.max(1.5,Math.abs(y(b.open)-y(b.close))),fill:color});
    const title=document.createElementNS(ns,'title');
    title.textContent=time(b.timestamp)+' · O '+b.open+' H '+b.high+' L '+b.low+' C '+b.close;rect.append(title);
    if(i%Math.ceil(bars.length/(compact?4:6))===0)add('text',{x:x(i)-8,y:254,fill:'#aabbd4','font-size':12},time(b.timestamp,true));
  });
  for(const p of levels)add('line',{x1:0,x2:width-95,y1:y(p),y2:y(p),stroke:'#84beff','stroke-dasharray':'6 4'});
  box.append(svg);
}
function render(data){
  const h=data.health||{}, p=data.position, range=data.opening_range;
  el('source').textContent=data.source||'Source unknown';
  el('contract').textContent=data.candles.at(-1)?.instrument_id||'No contract loaded';
  el('status').className=h.fresh===true?'up':'';
  el('status').textContent=(h.status||'Unknown')+' · '+(h.fresh===true?'Fresh':'Stale or unknown');
  el('clock').textContent='Received '+time(h.last_received)+' IST   ·   Last trade '+time(h.last_trade)+' IST';
  const warning=el('warning');
  warning.hidden=!p;
  warning.textContent=p?(numeric(h.price)?'Open simulated position · Recorded prices only':
    'Open simulated position · Price unavailable. Reconcile missing data before relying on exits.'):'';
  el('risk-note').hidden=!p;
  el('stats').replaceChildren();
  for(const [key,v] of [['Recorded price',h.price],['Realized gross P&L',data.gross],['Realized net P&L',data.net]]){
    const card=node('article');card.append(node('small',key),node('div',amount(v),key==='Recorded price'?'':sign(v)));
    el('stats').append(card);
  }
  chart(data.candles,range);
  el('range').textContent=range?'Opening high '+amount(range.high)+'   ·   Opening low '+amount(range.low):'Opening range unavailable';
  el('position').replaceChildren();
  if(!p)el('position').append(node('div','No open paper position.','empty'));
  else for(const [k,title] of Object.entries({direction:'Side',quantity:'Units',opened:'Opened IST',entry:'Fill price',
      stop:'Effective stop',target:'Effective target',planned:'Planned price risk',risk:'Filled price risk',
      costs:'Est. stop costs',estimate:'Est. loss at stop',margin:'Margin'})){
    const value=k==='opened'?time(p[k]):k==='direction'||k==='quantity'?p[k]:amount(p[k]);
    const r=node('div','','row');r.append(node('small',title),node('span',value));
    el('position').append(r);
  }
  table('signals',data.signals,{direction:'Side',status:'Decision',reason:'Reason',generated:'Available IST',expires:'Expires IST',
    entry:'Planned entry',stop:'Planned stop',target:'Planned target',signal_id:'Signal ID'});
  table('trades',data.trades,{direction:'Side',quantity:'Units',reason:'Exit reason',opened:'Opened IST',closed:'Closed IST',
    entry:'Fill price',exit:'Exit price',gross:'Gross',opening_fee:'Entry charges',closing_fee:'Exit charges',
    charges:'Total charges',net:'Net',trade_id:'Trade ID'});
}
async function refresh(){
  try {
    const response=await fetch('/snapshot',{cache:'no-store',signal:AbortSignal.timeout(4000)});
    if(!response.ok)throw Error();
    render(await response.json());
  }catch{
    render({source:'Snapshot unavailable',candles:[],signals:[],trades:[]});
    el('warning').hidden=false;
    el('warning').textContent='Position state unknown. Check the local journal before resuming.';
    el('status').textContent='Disconnected · Data unavailable';
    for(const id of ['signals','trades','position'])el(id).replaceChildren(node('div','Unavailable','empty'));
  }finally{setTimeout(refresh,3000);}
}
refresh();
"""

_ASSETS = {
    "/": ("text/html", _PAGE),
    "/app.css": ("text/css", _CSS),
    "/app.js": ("text/javascript", _JS),
}
