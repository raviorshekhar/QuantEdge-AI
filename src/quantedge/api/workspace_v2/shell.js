'use strict';
const $ = id => document.getElementById(id);
const pages = {
  terminal:['Terminal','M5 3v18M3 8h4v8H3zM12 1v19M10 5h4v7h-4zM19 6v16M17 11h4v7h-4z'],
  flow:['Flow','M2 4c12 0 8 16 20 16M2 12h20M2 20C14 20 10 4 22 4'],
  markets:['Markets','M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z'],
  lab:['Strategy Lab','M8 3h8M10 3v7l-7 10h18l-7-10V3M7 15h10'],
  edge:['Edge Report','M3 20V4M3 20h18M7 15l5-6 4 3 5-8'],
  journal:['Journal','M5 3h15v18H5zM3 7h4M3 12h4M3 17h4M10 8h7M10 12h7'],
  copilot:['Copilot','M10 3q1 9 9 10-8 1-9 9-1-8-9-9 8-1 9-10M19 1v7M15.5 4.5h7']
};
const modes = {demo:'SYNTHETIC DEMO', history:'HISTORICAL REPLAY', sample:'SAMPLE', journal:'PAPER JOURNAL'};
const time = new Intl.DateTimeFormat('en-GB', {
  timeZone:'Asia/Kolkata', day:'2-digit', month:'short', year:'numeric',
  hour:'2-digit', minute:'2-digit', second:'2-digit'
});
const sessionKey = 'qe.offline.v2';
let capability = location.hash.slice(1);
history.replaceState(null, '', '/');
function remember(key, value) {
  try {
    if (value === undefined) return sessionStorage.getItem(sessionKey + key);
    sessionStorage.setItem(sessionKey + key, value);
  } catch { /* Memory-only session when storage is blocked. */ }
}
if (/^[A-Za-z0-9_-]{43}$/.test(capability)) remember('.access', capability);
else capability = capability ? '' : remember('.access');
let page = remember('.page');
let snapshot = null, busy = false;
const interactive = () => snapshot && ['demo','history'].includes(snapshot.mode);
const controls = window.replayControls(request);
function navigate(id) {
  page = Object.hasOwn(pages, id) ? id : 'terminal';
  controls.pause();
  remember('.page',page);
  for (const tab of $('nav').children) {
    if (tab.dataset.page === page) tab.setAttribute('aria-current','page');
    else tab.removeAttribute('aria-current');
  }
  for (const section of document.querySelectorAll('.page')) section.hidden = section.id !== page;
  $('title').textContent = pages[page][0];
  document.title = pages[page][0] + ' · QuantEdge AI';
  $('instrument').hidden = page !== 'terminal';
  flowView();
}
function flowView(){
  const active=page==='flow';
  $('clock').hidden=active;
  $('source').textContent=active && snapshot?.mode==='demo'?
    'Independent fictional basket · Separate from intraday replay':snapshot?.source??'Connecting…';
  window.showFlow(active,snapshot?.mode,async signal=>{
    const response=await fetch('/flow',{headers:{Authorization:'Bearer '+capability},
      credentials:'omit',redirect:'error',cache:'no-store',signal});
    if(!response.ok)throw Error('Flow unavailable');
    return response.json();
  });
}
function button(label, action) {
  const node = document.createElement('button');
  node.type = 'button';
  node.textContent = label;
  node.onclick = action;
  return node;
}
for (const [id,[title,path]] of Object.entries(pages)) {
  const item = button('',()=>navigate(id));
  item.dataset.page = id;
  item.className = 'navitem';
  item.title = title;
  item.setAttribute('aria-label',title);
  // Static, local icon paths. Snapshot values are inserted only through textContent.
  const icon = document.createElementNS('http://www.w3.org/2000/svg','svg');
  icon.setAttribute('viewBox','0 0 24 24');
  icon.setAttribute('aria-hidden','true');
  const glyph = document.createElementNS(icon.namespaceURI,'path');
  glyph.setAttribute('d',path);
  icon.append(glyph);
  const label = document.createElement('span');
  label.textContent = title;
  item.append(icon,label);
  $('nav').append(item);
}
function collapse(compact) {
  document.body.classList.toggle('compact',compact);
  $('collapse').setAttribute('aria-expanded',String(!compact));
  $('collapse').setAttribute('aria-label',compact?'Expand navigation':'Collapse navigation');
  remember('.compact',String(compact));
}
collapse(remember('.compact') === 'true');
$('collapse').onclick = () => collapse(!document.body.classList.contains('compact'));
const divider = $('divider');
function resize(value) {
  const max = Math.max(290,Math.min(560,$('columns').clientWidth-486));
  const width = Math.min(max, Math.max(290,Math.round(value)));
  $('columns').style.setProperty('--side',width+'px');
  divider.setAttribute('aria-valuemin',290);
  divider.setAttribute('aria-valuemax',max);
  divider.setAttribute('aria-valuenow',width);
}
let preferred = Number(remember('.width')) || 340;
function setSize(value) {
  resize(value);
  preferred = Number(divider.getAttribute('aria-valuenow'));
  remember('.width',preferred);
}
divider.onpointerdown = e => divider.setPointerCapture(e.pointerId);
divider.onpointermove = e => {
  if (divider.hasPointerCapture(e.pointerId)) setSize($('columns').getBoundingClientRect().right-e.clientX-8);
};
divider.onkeydown = e => {
  const now = Number(divider.getAttribute('aria-valuenow'));
  const values = {ArrowLeft:now+16,ArrowRight:now-16,Home:290,End:560};
  if (Object.hasOwn(values,e.key)) {e.preventDefault();setSize(values[e.key])}
};
new ResizeObserver(()=>resize(preferred)).observe($('columns'));
function facts(id, rows) {
  $(id).replaceChildren(...rows.map(([k,v])=>{
    const row=document.createElement('div');
    row.className='fact';
    const label=document.createElement('span'), value=document.createElement('strong');
    label.textContent=k;
    value.textContent=v??'—';
    row.append(label,value);
    return row;
  }));
}
function validate(d) {
  if (d.schema_version !== 2 || !Object.hasOwn(modes,d.mode) || d.observation ||
      d.health.execution_eligible !== false || !Array.isArray(d.series['1m'])) throw Error('schema');
}
function render(d) {
  snapshot = d;
  $('error').hidden = true;
  $('content').hidden = false;
  $('source').textContent=d.source;
  $('mode').textContent=modes[d.mode];
  $('priceLabel').textContent=d.mode==='journal'?'Last reported':'Last close';
  $('price').textContent=d.health.price??'—';
  $('contract').textContent=d.candles.at(-1)?.instrument_id || 'No visible bars';
  const at=d.now||d.health.last_received;
  $('clock').textContent=at?time.format(new Date(at))+' IST':'';
  $('coverage').textContent=d.candles.length+' completed one-minute bars · '+$('contract').textContent;
  const bt=d.backtest;
  facts('study',bt?[
    ['Research trades',bt.trades],['Gross',bt.gross],['Net',bt.net],
    ['Charges',bt.charges],['Maximum drawdown (%)',bt.drawdown],['Exit',bt.reason]
  ]:[['Comparison',d.demo?'Available after Finish':'Unavailable for this source']]);
  facts('events',d.events.length?d.events.slice().reverse().map(e=>[
    time.format(new Date(e.at))+' IST', [e.type,e.reason].filter(Boolean).join(' · ')
  ]):[['Signal timeline','No events supplied']]);
  renderLab(d, query);
  controls.render(d);
  renderReports(d, query, navigate);
  flowView();
}
async function query(route, payload) {
  if (!snapshot || !['ask','study'].includes(route)) throw Error('Unavailable');
  const id = snapshot.evidence_id;
  const response = await fetch('/'+route,{
    method:'POST',cache:'no-store',credentials:'omit',redirect:'error',
    headers:{Authorization:'Bearer '+capability,'Content-Type':'application/json'},
    body:JSON.stringify({...payload,evidence_id:id}),signal:AbortSignal.timeout(15000)
  });
  if (!response.ok) throw Error('Refresh required');
  const outcome = await response.json();
  if (outcome.evidence_id !== id || snapshot?.evidence_id !== id) throw Error('Stale evidence');
  return outcome.result;
}
async function request(action=null) {
  if (busy || (action && !interactive())) return false;
  busy=true;
  controls.lock(true);
  $('retry').disabled=true;
  try {
    if (!capability) throw Error('403');
    const headers={Authorization:'Bearer '+capability};
    const options={headers,cache:'no-store',redirect:'error',credentials:'omit',signal:AbortSignal.timeout(15000)};
    if (action) {
      headers['Content-Type']='application/json';
      options.method='POST';
      options.body=JSON.stringify({action,revision:snapshot.revision,signal_id:snapshot.signals.at(-1)?.signal_id??null});
    }
    const response=await fetch(action?'/action':'/snapshot',options);
    if (!response.ok) throw Error(String(response.status));
    const next=await response.json();
    validate(next);
    // A paused session may be advanced from a second tab. Refresh, never retry a decision.
    if (action || snapshot?.evidence_id !== next.evidence_id) render(next);
    return true;
  } catch (error) {
    snapshot=null;
    flowView();
    $('content').hidden=true;
    $('error').hidden=false;
    $('error').querySelector('span').textContent=error.message==='403'?'Access denied. Reopen your private launcher.':
      error.message==='409'?'Session changed. Refresh and review before continuing.':
      action?'Action unconfirmed. Refresh and inspect the journal before retrying.':
      'Snapshot unavailable or incompatible. Verify the local session.';
    $('mode').textContent='OFFLINE';
    $('source').textContent='Session unavailable';
    for (const key of ['price','contract','clock']) $(key).textContent='';
    controls.clear();
    renderReports(null);
    renderLab(null);
    return false;
  } finally {
    busy=false;
    controls.lock(false);
    $('retry').disabled=false;
  }
}
$('retry').onclick=()=>request();
navigate(page);
request();

// Read-only refresh keeps paused views current if the backend changes or stops.
setInterval(()=>{
  if (snapshot && !document.hidden && !controls.playing()) request();
}, 2500);
