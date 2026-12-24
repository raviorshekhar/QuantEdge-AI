// Local read-only capability lives only for this page. Reopen the launcher after refresh.
(() => {
  'use strict';
  const get=id=>document.getElementById(id);
  const set=(id,v)=>{get(id).textContent=v??'—'};
  const clock=new Intl.DateTimeFormat('en-GB',{
    timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',second:'2-digit'
  });
  const time=value=>value?clock.format(new Date(value)):'—';
  const key=location.hash.slice(1);
  history.replaceState(null,'','/');
  const chart=window.createChart(get('chart'),{observation:true});
  function clear(){
    get('error').hidden=false;
    get('depth').replaceChildren();
    get('empty').hidden=false;
    chart.update(null);
    for(const id of ['price','clock','update','trade','envelope','checked','deadline','rest','merged','expected','missing'])set(id,null);
    for(const id of ['coverage','status'])get(id).classList.remove('good');
    set('status','Disconnected');
    set('coverage','Unavailable');
    set('verified','No current snapshot');
    set('note','Reopen the private launcher if the session is still active.');
  }
  function render(d){
    const h=d.health,c=d.reconciliation;
    const synthetic=d.mode==='synthetic_observation';
    if(d.schema_version!==2 || d.observation!==true || (!synthetic && d.mode!=='observation') ||
       h.execution_eligible!==false || h.quote_age!=='UNKNOWN')throw Error();
    set('mode',synthetic?'SYNTHETIC · READ ONLY':'UPSTOX · READ ONLY');
    set('contract',d.contract);
    set('clock',time(d.now)+' IST');
    set('price',h.price);
    set('status',h.status);
    get('status').classList.toggle('good',h.status==='OBSERVING');
    const pending=c.outcome==='PENDING_HISTORY';
    const waiting=!c.complete && (!c.outcome || c.outcome==='VERIFIED');
    set('coverage',waiting?'Awaiting REST':pending?'Pending latest minute':c.outcome.replaceAll('_',' '));
    get('coverage').classList.toggle('good',c.complete===true);
    for(const id of ['update','trade','envelope']){
      const age=h[id+'_age_ms'];
      set(id,Number.isInteger(age)?age+' ms':null);
    }
    set('expected',c.current_expected);
    set('rest',c.rest_eligible);
    set('merged',c.current_merged);
    set('checked',time(c.checked_at));
    set('missing',time(c.pending_open||c.first_missing));
    set('deadline',time(c.pending_deadline));
    set('note',c.complete?'All expected minutes covered by REST.':
      pending?'Latest minute withheld until independently verified.':
      waiting?'Waiting for independent candle coverage.':'Independent coverage unavailable.');
    const count=d.series['1m'].length;
    set('verified',count?count+' minutes verified through '+time(c.verified_through)+' IST':'No verified candles displayed');
    get('depth').replaceChildren();
    get('empty').hidden=d.depth.length>0;
    for(const level of d.depth){
      const row=get('depth').insertRow();
      for(const field of ['bid_qty','bid','ask','ask_qty'])row.insertCell().textContent=level[field]??'—';
    }
    chart.update(d);
    get('error').hidden=true;
  }
  let timer, controller;
  async function poll(){
    if(document.hidden || !/^[A-Za-z0-9_-]{43}$/.test(key))return clear();
    const request=new AbortController();
    controller=request;
    const timeout=setTimeout(()=>request.abort(),1500);
    try{
      const response=await fetch('/snapshot',{headers:{Authorization:'Bearer '+key},
        signal:request.signal,cache:'no-store',credentials:'omit',redirect:'error'});
      if(!response.ok)throw Error();
      const data=await response.json();
      if(request===controller && !request.signal.aborted)render(data);
    }catch{
      if(request===controller)clear();
    }finally{
      clearTimeout(timeout);
      if(request===controller)timer=setTimeout(poll,750);
    }
  }
  function withdraw(){
    clearTimeout(timer);
    controller?.abort();
    controller=null;
    clear();
  }
  document.addEventListener('visibilitychange',()=>document.hidden?withdraw():poll());
  window.addEventListener('pagehide',withdraw);
  poll();
})();
