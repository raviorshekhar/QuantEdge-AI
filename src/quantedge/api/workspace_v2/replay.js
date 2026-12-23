'use strict';
// Only the existing offline controller advances replay or records a human decision.
window.replayControls = send => {
  const el = id => document.getElementById(id);
  const chart = createChart(el('chart'));
  let data, locked=false, running=false, timer, armed, resetTimer;
  const buttons = ['tick','step','fast','finish','reset','reload','accept','reject'];
  const finished = () => data.candles.length >= data.total;
  const blocked = () => data.recovery === 'Recovery required' ||
    ['STALE','DISCONNECTED','HALTED','HISTORY_CONFLICT','UNRESOLVED','AUTH_REQUIRED','SYNCING'].includes(data.health.status);
  function disarm() {
    clearTimeout(resetTimer);
    armed=false;
    el('reset').textContent='Reset';
  }
  function sync() {
    if (!data) return;
    const stop = blocked() || finished();
    for (const id of buttons) {
      el(id).disabled = locked || (id==='reset' ? !!data.position : id!=='reload' && stop);
    }
    el('play').disabled = !running && (locked || stop);
    el('play').textContent = running ? 'Pause' : 'Play';
    el('play').setAttribute('aria-pressed',String(running));
  }
  function pause() {
    running=false;
    clearTimeout(timer);
    disarm();
    sync();
  }
  function schedule() {
    clearTimeout(timer);
    if (!running) return;
    timer=setTimeout(async()=>{
      if (document.hidden || !running || !data || finished() || blocked()) return pause();
      if (!await send('TICK')) return pause();
      schedule();
    },1000/Number(el('speed').value));
  }
  el('play').onclick=()=>{
    if (running) return pause();
    disarm();
    running=true;
    sync();
    schedule();
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
  window.addEventListener('pagehide',pause);
  for (const id of buttons) el(id).onclick=()=>{
    if (locked || !data) return;
    const confirmed=armed;
    pause();
    if (id==='reset' && !confirmed) {
      armed=true;
      el('reset').textContent='Confirm reset';
      resetTimer=setTimeout(disarm,4000);
      return;
    }
    send(id.toUpperCase());
  };
  function render(d) {
    if (armed && data?.revision !== d.revision) disarm();
    data=d;
    const demo=d.mode==='demo';
    el('replay').hidden=!(demo||d.mode==='history');
    el('tick').textContent=demo?'+1 sec':'+1 min';
    el('step').hidden=!demo;
    el('count').textContent=d.candles.length+' / '+d.total+' bars';
    el('progress').max=d.total||1;
    el('progress').value=d.candles.length;
    const signal=d.signals.at(-1);
    const pending=demo && !blocked() && signal?.status==='PENDING' && d.remaining>0;
    el('decision').hidden=!pending;
    el('remaining').textContent=pending?d.remaining+'s left':'';
    el('proposal').textContent=pending?
      signal.direction+' · Entry '+signal.entry+' · Stop '+signal.stop+' · Target '+signal.target:'';
    if (finished() || blocked()) pause();
    sync();
    chart.update(d);
    renderPanels(d);
  }
  function clear() {
    pause();
    data=null;
    chart.update(null);
    renderPanels(null);
    if (document.fullscreenElement) document.exitFullscreen().catch(()=>{});
  }
  return {pause,render,clear,playing:()=>running,lock(value){locked=value;sync()}};
};
