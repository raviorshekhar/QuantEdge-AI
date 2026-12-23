// Isolated sketches. Only predefined synthetic display fixtures enter the DOM.
'use strict';
const $ = id => document.getElementById(id);
const pages = {
  terminal:['Terminal','M5 3v18M3 8h4v8H3zM12 1v19M10 5h4v7h-4zM19 6v16M17 11h4v7h-4z'],
  flow:['Flow','M2 4c12 0 8 16 20 16M2 12h20M2 20C14 20 10 4 22 4'],
  markets:['Markets','M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z'],
  lab:['Lab','M8 3h8M10 3v7l-7 10h18l-7-10V3M7 15h10'],
  edge:['Edge','M3 20V4M3 20h18M7 15l5-6 4 3 5-8'],
  journal:['Journal','M5 3h15v18H5zM3 7h4M3 12h4M3 17h4M10 8h7M10 12h7'],
  copilot:['Copilot','M10 3q1 9 9 10-8 1-9 9-1-8-9-9 8-1 9-10M19 1v7M15.5 4.5h7']
};
$('rail').innerHTML=Object.entries(pages).map(([id,[title,path]])=>
  `<a href="#${id}" class="railLink"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>${title}</a>`).join('');
const panel=(label,body,right='',pad=true)=>`<section class="panel"><div class="title row"><h2>${label}</h2>${right}</div><div class="${pad?'pad':''}">${body}</div></section>`;
const title=(name,desc,controls='')=>`<div class="head"><div><h1>${name}</h1><p>${desc}</p></div><div class="tools">${controls}</div></div>`;
const pair=(label,value)=>`<div class="pair row"><span class="sub">${label}</span><b>${value}</b></div>`;
const bar=(name,width,value,color)=>`<div class="item"><span>${name}</span><div class="bar"><i style="width:${width}%;background:${color}"></i></div><strong>${value}</strong></div>`;
const tag=t=>`<span class="tag">${t}</span>`;
const link=(id,t)=>`<a class="link" href="#${id}">${t} ↗</a>`;
const grid=(left,right)=>`<div class="layout"><div class="stack">${left}</div><aside class="stack">${right}</aside></div>`;
const table=(cols,items)=>`<div class="scroll" tabindex="0"><table><thead><tr>${cols.map(t=>`<th>${t}</th>`).join('')}</tr></thead><tbody>${items.map(row=>`<tr>${row.map((t,i)=>`<td data-label="${cols[i]}">${t}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const tiles=items=>`<div class="tiles">${items.map(([name,val,caption,color],i)=>`<div class="panel tile"><small>${name}</small><div class="big">${val}</div><small style="color:${color}">${caption}</small><svg viewBox="0 0 100 50" aria-hidden="true"><path d="M0 35 ${[ '8 32 15 37 26 22 34 27 45 18 52 24 63 13 76 18 87 7 99 4','10 30 23 32 33 20 42 36 50 22 60 27 67 15 80 20 90 8 99 15','14 22 22 23 30 13 39 22 46 17 56 34 62 29 75 40 82 32 99 41','10 22 22 30 36 10 44 18 53 14 64 30 74 18 84 23 99 8'][i]}" stroke="${color}" stroke-width="2" fill="none"/></svg></div>`).join('')}</div>`;
let cleanup, timer, route;
const cases=[
 ['11:56','Accepted','Long','User confirmed','Position open','12 s'],
 ['11:24','Rejected','Short','User declined','No fill','8 s'],
 ['10:48','Expired','Long','Validity elapsed','No fill','—'],
 ['10:17','Ignored','Short','Position occupied','No fill','—'],
 ['10:10','Accepted','Long','User confirmed','Closed','9 s'],
 ['09:56','Missed','Long','Depth insufficient','No fill','4 s'],
 ['09:42','Accepted','Short','User confirmed','Closed','7 s']
];
const journal=[
 ['11:56','Long','25,080','Open','—','—','—'],
 ['10:10','Long','25,036','25,052','+₹160','₹12','+₹148'],
 ['09:42','Short','25,076','25,084','−₹80','₹12','−₹92']
];
function records(trades=false,limit=10,filter='All'){
  const rows=trades?journal:cases;
  const filtered=rows.flatMap((r,i)=>filter==='All'||r.includes(filter)?[[...r,`<button data-row="${i}" data-kind="${trades?'trade':'signal'}">Inspect ↗</button>`]]:[]);
  return filtered.length?table(trades?['Entry IST','Side','Entry','Exit','Gross','Costs','Net','Detail']:['Time IST','Decision','Side','Reason','Outcome','Latency','Detail'],filtered.slice(0,limit)):'<p class="pad">No manually recorded broker trades in this synthetic session.</p>';
}
function depth(){
 const sizes=[[140,80],[230,110],[320,270],[170,190],[260,150]];
 return panel('Market depth',`<div class="depth"><small>Size</small><small>Bid</small><small>Ask</small><small>Size</small></div>${sizes.map(([a,b],i)=>`<div class="depth" style="background:linear-gradient(to right, transparent ${50-a/8}%, #193934 0 50%,#39212c 50% ${50+b/8}%,transparent 0)"><span>${a}</span><span class="up">${(25119.95-i*.05).toFixed(2)}</span><span class="down">${(25120.05+i*.05).toFixed(2)}</span><span>${b}</span></div>`).join('')}<div class="split"><i style="width:58.3%"></i></div><div class="row sub"><span class="up">58.3% bid</span>0.10 spread<span class="down">41.7% ask</span></div>`,tag('D5 FIXTURE'));
}
function terminal(){
 const position=panel('Position & risk',`<small>Unrealized · synthetic bid mark</small><div class="big up">+₹399.50</div>${pair('Entry × units','25,080 × 10')}${pair('Stop • target','25,040 • 25,160')}${pair('Price risk, before costs','₹400')}${pair('Closed gross • net','+₹80 • +₹56')}<p class="call">Illustrative units only. Gaps and costs can increase loss beyond stop risk.</p>`,tag('LONG'));
 return `<div class="head"><div><div class="line priceLine"><h1>NIFTY Futures</h1><span class="price">25,120.00</span><span class="up">+72.00 (+0.29%)</span></div><p>Demo contract &nbsp; / &nbsp; Change from open &nbsp; / &nbsp; 12:15 IST</p></div><div class="tools"><button id="focus">Chart focus</button>${link('journal','Journal')}</div></div>`+
 grid('<section class="panel" id="chart"></section>'+panel('Signal activity',records(false,3),link('edge','All signals'),false),depth()+position);
}
const sectorRows=[['Banking',92,'+1.42%','#39e6c2'],['Technology',68,'+0.98%','#aa8bff'],['Energy',46,'+0.61%','#52afff'],['Auto',25,'−0.29%','#ffb75d']];
function markets(){
 const metrics=tiles([['Breadth','32 / 50','Advancing','var(--g)'],['Relative strength','Banking','Leading sector','#8cc0ff'],['Decliners','16','2 unchanged','var(--r)'],['Relative volume','1.24×','Illustrative','#b197fe']]);
 const rotation=panel('Sector rotation',sectorRows.map(a=>bar(...a)).join('')+'<p class="call">Session changes • bar length shows absolute magnitude.</p>');
 const breadth=panel('Market breadth','<div class="big">64% <small>advancing</small></div><div class="split"><i style="width:64%"></i><i style="width:4%;background:#718297"></i></div>'+pair('Advancing • flat • declining','32 • 2 • 16')+pair('Regime','Unclassified'));
 const map=panel('Relationship map','<div id="flowMap"></div>',tag('SELECT A NODE'),false);
 return title(route==='flow'?'QuantEdge <em>Flow</em>':'Market intelligence','Fictional associations only. Ribbons do not measure capital flows.',link(route==='flow'?'markets':'flow',route==='flow'?'Market detail':'Explore Flow'))+metrics+
 grid(route==='flow'?map:panel('Session monitor',table(['Sector','Change','Relative volume','Coverage'],sectorRows.map(([s,,v],i)=>[s,v,['1.41×','1.12×','0.92×','0.85×'][i],'Fixture'])),tag('SYNTHETIC'),false)+depth(),rotation+breadth);
}
const questions=[
 ['Why was a signal missed?','The 09:56 long idea lacked sufficient displayed size. The simulated record shows no fill. An observed price alone cannot establish execution.','edge','Signal 09:56'],
 ['Explain the open risk','The example long has ₹400 of entry-to-stop price risk. This excludes charges and gap risk. There is no guaranteed loss ceiling.','terminal','Position & risk'],
 ['How did costs affect P&L?','Two closed examples show ₹80 combined gross and ₹24 in illustrative costs. Net is ₹56. Open marks are excluded.','journal','Closed trades']
];
function copilot(){
 return `<section class="panel intro pad"><div class="row"><h3><em>✦</em> &nbsp; AI Copilot</h3>${tag('SCRIPTED')}</div><p id="answer" aria-live="polite"></p><div id="source"></div><p style="margin-top:24px">Explore the evidence</p>${questions.map(([q],i)=>`<button class="question" data-q="${i}">${q}</button>`).join('')}<p class="call">Offline explanation preview. No model, advice or execution access.</p></section>`;
}
function lab(){
 return title('Strategy Lab','NIFTY Futures &nbsp; / &nbsp; Opening range breakout &nbsp; / &nbsp; Research only','<button id="config">View configuration</button>')+
 grid(panel('Equity study',`<div class="tabs"><button class="selected" id="equity">Equity</button><button id="draw">Drawdown</button></div><svg id="curve" aria-label="Illustrative study curve"></svg><div class="line"><button id="play">Play</button><button id="reset">Reset</button><label for="range" id="cursor"></label></div><input class="range" id="range" type="range" min="0" max="60" value="60" aria-label="Review sample"></input>`,tag('ILLUSTRATIVE ONLY'))+
 panel('Experiment comparison',table(['Scenario','Stop','Target','Cost model','Outcome'],[['Baseline','Opposite boundary','2R','Fixture','Unverified'],['Cost stress','Opposite boundary','2R','Higher fees','Unverified'],['Fill stress','Opposite boundary','2R','More slippage','Unverified']]),link('edge','Edge report'),false),
 copilot()+panel('Study context',pair('Opening range','15 minutes')+pair('Confirmation','Closed candle')+pair('Entry','Next eligible open')+'<p class="call">Illustrative curves only. No historical performance or optimization result.</p>'));
}
function study(){
 const svg=$('curve'), range=$('range');
 const points=Array.from({length:61},(_,i)=>Math.round(100+i*.47+Math.sin(i*.32)*4+Math.sin(i*1.36)*2+Math.sin(i*.8)*2));
 const draw=points.map((v,i)=>v-Math.max(...points.slice(0,i+1)));
 let dd=false;
 function paint(){
  const w=svg.clientWidth,h=svg.clientHeight,x=i=>12+i*(w-65)/60,y=v=>dd?22-v*(h-45)/18:h-26-(v-94)*(h-45)/42;
  const n=+range.value, series=dd?draw:points, color=dd?'#ff788b':'#b398ff';
  const line=arr=>arr.slice(0,n+1).map((v,i)=>(i?'L':'M')+x(i)+' '+y(v)).join(' ');
  svg.innerHTML=`<defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".35"/><stop offset="1" stop-color="${color}" stop-opacity=".01"/></linearGradient></defs>
   ${(dd?[0,-4,-8,-12,-16]:[95,105,115,125,135]).map(v=>`<path d="M10 ${y(v)}H${w-50}" stroke="#273040" stroke-dasharray="3 4"/><text x="${w-41}" y="${y(v)+4}" font-size="11" fill="#afbdd2">${v}</text>`).join('')}
   <path d="${line(series)} V${y(dd?0:94)}H12Z" fill="url(#fill)"/><path d="${line(series)}" stroke="${color}" fill="none" stroke-width="2.6"/>
   ${[0,15,30,45,60].map(i=>`<text x="${x(i)}" y="${h-6}" fill="#acb8cc" font-size="11" text-anchor="middle">${i}</text>`).join('')}
   <circle r="5" cx="${x(n)}" cy="${y(series[n])}" fill="${color}" stroke="#fff"/>`;
  $('cursor').textContent=`Sample ${n} / 60 · ${dd?'Drawdown':'Index'} ${series[n]}`;
 }
 function pause(){clearInterval(timer);timer=null;$('play').textContent='Play'}
 range.oninput=()=>{pause();paint()};
 svg.onpointerdown=e=>{range.value=Math.round((e.clientX-svg.getBoundingClientRect().left-12)*60/(svg.clientWidth-65));range.oninput()};
 $('play').onclick=()=>{if(timer)return pause();if(+range.value===60)range.value=0;paint();$('play').textContent='Pause';timer=setInterval(()=>{range.stepUp();paint();if(+range.value===60)pause()},180)};
 $('reset').onclick=()=>{pause();range.value=0;paint()};
 for(const id of ['draw','equity'])$(id).onclick=()=>{dd=id==='draw';$('draw').classList.toggle('selected',dd);$('equity').classList.toggle('selected',!dd);paint()};
 $('config').onclick=()=>modal('Research fixture',pair('Window','15 minutes')+pair('Daily fills','One per date')+pair('Stop','Opposite boundary')+pair('Target','2R')+'<p>Read-only hypothesis. The curve is a design fixture independent of these settings.</p>');
 const observer=new ResizeObserver(paint);observer.observe(svg);cleanup=()=>{clearInterval(timer);timer=null;observer.disconnect()};paint();
}
function ledger(trades){
 const opts=trades?['All','Long','Short','Manual broker']:['All','Accepted','Rejected','Ignored','Expired','Missed'];
 return title(trades?'Trade journal':'Edge report',trades?'Synthetic simulations • manually recorded broker activity stays separate.':'Review every decision, including signals with no fill.')+
 panel(trades?'Transactions':'Signal ledger','<div id="rows">'+records(trades)+'</div>',`<select id="filter" aria-label="Filter records">${opts.map(x=>`<option>${x}</option>`).join('')}</select>`,false);
}
function modal(name,body){$('detail').querySelector('section').innerHTML=`<h3>${name}</h3><p>Synthetic record</p>${body}`;$('detail').showModal()}
$('close').onclick=()=>$('detail').close();
function explain(i){const [,a,id,t]=questions[i];$('answer').textContent=a;$('source').innerHTML=link(id,t)}
$('stage').onclick=e=>{
 const d=e.target.dataset;
 if(d.q!==undefined)explain(+d.q);
 if(d.row!==undefined){
  const trade=d.kind==='trade', row=(trade?journal:cases)[d.row];
  modal(trade?'Simulated trade':'Signal evidence',(trade?['Time IST','Side','Entry','Exit','Gross','Costs','Net']:['Time IST','Decision','Side','Reason','Outcome','Latency']).map((k,i)=>pair(k,row[i])).join('')+pair('MFE / MAE','Unavailable')+'<p>No excursion path supplied.</p>');
 }
};
function render(){
 cleanup?.();cleanup=null;
 const id=location.hash.slice(1);route=Object.hasOwn(pages,id)?id:'terminal';
 const concept=({markets:'flow',copilot:'lab',edge:'lab',journal:'terminal'})[route]||route;
 document.body.className={terminal:'A',flow:'B',lab:'C'}[concept];
 document.querySelectorAll('nav a').forEach(a=>{const active=a.hash==='#'+(a.parentElement.id==='rail'?route:concept);a.classList.toggle('active',active);if(active)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});
 const status=$('feed').selectedIndex;

 const notices=['','Live state preview • fictional feed only. No connection.','Stale • market values withdrawn. Historical examples only.','Unavailable • no feed. Market values withheld.'];
 $('stage').innerHTML=(status?`<div role="status" class="notice">${notices[status]}</div>`:'')+
 (status>=2&&['terminal','flow','markets'].includes(route)?title('Market data withheld','Return to Offline to inspect the synthetic fixture.')+panel('Connection health',pair('Transport','Offline')+pair('Book age','Unknown')+pair('Execution','Disabled')):
 ({terminal,flow:markets,markets,lab,edge:()=>ledger(false),journal:()=>ledger(true),copilot:()=>title('AI Copilot','Synthetic case review')+grid(copilot(),panel('Evidence sources',pair('Market data','Offline')+pair('Signals','7 examples')+pair('Trades','3 examples')))})[route]())+
 '<footer><span>● &nbsp; Synthetic design study &nbsp; / &nbsp; No external connection</span><span>Book freshness unknown &nbsp; · &nbsp; Execution disabled</span></footer>';
 if($('chart')){cleanup=drawChart($('chart'));$('focus').onclick=()=>{$('focus').textContent=document.body.classList.toggle('focus')?'Restore layout':'Chart focus'}}
 if($('flowMap')){const el=$('flowMap');drawFlow(el);cleanup=()=>el.stopFlow()}
 if($('range'))study();
 if($('answer')){
   explain(0);
   if(status>=2){
    document.querySelector('[data-q="1"]').disabled=true;
    document.querySelector('[data-q="1"]').textContent='Open risk unavailable';
   }
 }
 if($('filter'))$('filter').onchange=()=>{$('rows').innerHTML=records(route==='journal',10,$('filter').value)};
 window.scrollTo(0,0);
}
$('feed').onchange=render;window.onhashchange=render;render();
