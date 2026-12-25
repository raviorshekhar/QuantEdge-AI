// This panel can only read the fictional daily fixture. No replay actions.
(() => {
  'use strict';
  const get = id => document.getElementById('flow-'+id);
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  let paused = motion.matches, chart, selection='', source, pending, visible=false;
  function node(tag,text){
    const el=document.createElement(tag);
    el.textContent=text;
    return el;
  }
  function button(label,key){
    const el=node('button',label);
    el.type='button';
    el.setAttribute('aria-pressed',String(key===selection));
    el.onclick=()=>choose(key===selection?'':key);
    return el;
  }
  function sync(){
    chart?.pause(paused || !visible || document.hidden);
    get('motion').textContent=paused?'Play motion':'Pause motion';
  }
  motion.onchange=()=>{if(motion.matches)paused=true;sync()};
  document.addEventListener('visibilitychange',sync);
  get('motion').onclick=()=>{paused=!paused;sync()};
  get('reset').onclick=()=>choose('');
  get('window').onchange=()=>{if(source)draw()};

  function choose(key){
    const horizon=get('window').value;
    const d=source.windows[horizon];
    selection=key;
    chart.select(key);
    const rows=d.members.filter(m=> !key || key==='sector:'+m.sector ||
      key==='member:'+m.name || key==='direction:'+m.direction);
    const member=d.members.find(m=>'member:'+m.name===key);
    const sector=d.sectors.find(s=>'sector:'+s.name===key);
    const title=key?key.split(':')[1]:'All sectors';
    const info=get('details');
    info.replaceChildren(node('p','FOCUS  /  '+horizon+' sessions'),node('h2',title),
      node('p',member?member.sector+' · '+member.direction+' · '+member.daily+'% last session':
        sector?sector.breadth+'% breadth · '+sector.eligible+' eligible':
        rows.length+' aliases · DEMO return '+d.benchmark_momentum+'%'));
    const stats=node('div','');
    stats.className='strip';
    if(member){
      stats.append(node('strong',member.momentum+'% momentum'),node('span',member.relative+' pp vs DEMO'),
        node('span','r '+member.correlation));
    }else{
      for(const [label,count] of Object.entries(d.directions)){
        const el=button(label+' '+count,'direction:'+label);
        el.title='Filter all sectors by last session';
        stats.append(el);
      }
      stats.setAttribute('aria-label','All sectors · last session');
      if(key)info.append(node('p','Across all sectors'));
    }
    info.append(stats);
    get('sectors').replaceChildren(...d.sectors.map(s=>{
      const el=button(s.name,'sector:'+s.name);
      el.append(node('strong',s.up+' / '+s.eligible+'  ·  '+s.breadth+'%'));
      const meter=node('span','');
      meter.style.width=s.breadth+'%';
      el.append(meter);
      return el;
    }));
    get('rows').replaceChildren(...rows.map(m=>{
      const row=node('tr','');
      const name=node('th','');
      name.scope='row';
      name.append(button(m.name,'member:'+m.name));
      row.append(name);
      for(const [label,value] of Object.entries({Sector:m.sector,Direction:m.direction+' '+m.daily+'%',
          Momentum:m.momentum+'%',Relative:m.relative+' pp',Correlation:m.correlation})){
        const cell=node('td',value);
        cell.dataset.label=label;
        if(label==='Direction')cell.className='flow-'+m.direction;
        row.append(cell);
      }
      return row;
    }));
  }

  function draw(){
    chart?.destroy();
    const data=source.windows[get('window').value];
    get('status').hidden=true;
    get('demo').hidden=false;
    get('origin').textContent='Fictional calendar · '+source.as_of+' · '+source.version+' · '+source.evidence_id.slice(0,10);
    chart=window.flowChart(get('chart'),data,choose);
    choose(selection);
    sync();
  }
  window.showFlow=async(active,mode,load)=>{
    visible=active;
    if(mode!=='demo'){
      pending?.abort();
      pending=null;
      chart?.destroy();
      chart=source=null;
      selection='';
      for(const id of ['rows','details','sectors','origin'])get(id).replaceChildren();
      get('demo').hidden=true;
      get('status').hidden=false;
      get('status').textContent='No relationship dataset here. Open Synthetic Demo to explore the fictional basket.';
      return;
    }
    sync();
    if(!active || pending || source)return;
    get('status').textContent='Loading the offline basket…';
    const controller=new AbortController();
    pending=controller;
    const timer=setTimeout(()=>controller.abort(),5000);
    try {
      const data=await load(controller.signal);
      if(pending!==controller)return;
      if(data.mode!=='SYNTHETIC_ONLY' || data.version!=='flow/1')throw Error();
      source=data;
      draw();
    }catch{
      if(pending!==controller)return;
      source=null;
      get('demo').hidden=true;
      get('status').hidden=false;
      get('status').textContent='Offline relationships unavailable. Reopen Flow to retry.';
    }finally{
      clearTimeout(timer);
      if(pending===controller)pending=null;
    }
  };
})();
