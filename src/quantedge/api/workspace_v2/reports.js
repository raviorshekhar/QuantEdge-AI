// Presentation only. No provider access, sizing, P&L or outcome arithmetic.
(() => {
  'use strict';
  const get=id=>document.getElementById(id);
  const node=(tag,label,cls)=>{
    const n=document.createElement(tag);
    if(label!=null)n.textContent=label;
    if(cls)n.className=cls;
    return n;
  };
  const fmt=x=>x==null?'—':String(x).replace(/^(-?[0-9]+\.[0-9]{2}[0-9]*?)0+$/,'$1');
  const group=(...children)=>{
    const n=node('div',null,'metrics');
    n.append(...children);
    return n;
  };
  const tile=(label,value,note)=>{
    const n=node('div',null,'measure');
    n.append(node('span',label),node('strong',fmt(value)));
    if(note)n.append(node('small',note));
    return n;
  };
  const heading=text=>node('h2',text,'section-heading');
  const note=text=>node('p',text,'evidence-note');
  const labelTime=t=>t?new Date(t).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata'}):'—';
  const btn=(text,action)=>{
    const n=node('button',text);
    n.type='button';n.onclick=action;
    return n;
  };
  // The modal gets only a server-projected prefix. Its chart has no replay writer.
  const dialog=get('review');
  let reviewChart;
  function clearReview(){
    reviewChart?.destroy();
    reviewChart=null;
    get('review-summary').replaceChildren();
    get('review-context').replaceChildren();
  }
  dialog.onclose=clearReview;
  get('review-close').onclick=()=>dialog.close();
  function reviewButton(review){
    const open=btn('Replay this decision',()=>{
      const signal=review.signals[0];
      get('review-title').textContent=review.anchor==='BEFORE_CHOICE'?'Before your choice':'At proposal';
      get('review-summary').replaceChildren(
        note('Synthetic · Read only · '+review.strategy+' · '+review.series['1m'][0].instrument_id),
        group(tile('Replay time · IST',labelTime(review.now),review.series['1m'].length+' completed minutes'),
          tile(signal.direction+' · Entry',signal.entry,'Proposed'),
          tile('Stop / target',signal.stop+' / '+signal.target,'Planned levels'),
          tile('Time left',review.remaining_seconds+'s','Expires '+labelTime(signal.expires)+' IST')));
      get('review-context').replaceChildren(window.confirmationPanel(review.context),
        note('Signal '+signal.signal_id+' · Proposal #'+review.proposal_sequence+
             ' · Snapshot '+review.snapshot_id.slice(0,12)+' · Later outcomes hidden.'));
      dialog.showModal();
      dialog.scrollTop=0;
      reviewChart=createChart(get('review-chart'));
      reviewChart.update(review);
    });
    open.className='review-open';
    return open;
  }
  window.reviewButton=reviewButton;
  function journal(d) {
    const r=d.report, t=d.trades[0], j=r.journal;
    const host=get('journal-report');
    if(r.unavailable||!r.strategy){
      get('trades').hidden=true;
      host.replaceChildren(note(r.unavailable?'Journal evidence unavailable.':'Price-only mode has no simulated ledger.'));
      return;
    }
    const filters=node('div',null,'filters'), summary=node('div'), detail=node('div');
    const options=[
      ['date','Session',r.date],['instrument','Instrument',r.instrument],
      ['strategy','Strategy',r.strategy],['side','Direction',t?.direction,['LONG','SHORT']],
      ['outcome','Outcome',j?.outcome,['Win','Loss','Flat']],
      ['source','Source','Simulated',['Simulated','Manual broker']]
    ];
    function apply() {
      const match=options.every(([key,,value])=>!get('filter-'+key).value||get('filter-'+key).value===value);
      const found=Boolean(match&&t&&j);
      get('trades').hidden=!found;
      const money=d.capital?.currency??'';
      summary.replaceChildren(group(tile('Closed trades',found?r.closed:0,'Filtered session'),
        tile('Gross · '+money,found?t.gross:null),tile('Charges',found?t.charges:null),
        tile('Net · '+money,found?t.net:null),tile('Net R',found?j.net_r:null,'Filled risk basis')));
      detail.replaceChildren();
      if(!found){
        detail.append(note(get('filter-source').value==='Manual broker'?
          'No manual broker ledger is attached. Simulated trades are excluded.':
          d.position?'Open exposure is tracked separately in Terminal.':'No matching verified closed trade.'));
        return;
      }
      detail.append(heading(r.instrument+' · '+r.strategy+' · '+r.date),
        group(tile('Planned risk',j.planned),tile('Filled risk',j.filled),tile('Effective stop',j.stop),tile('Target',j.target)));
      const history=node('details',null,'timeline');
      history.append(node('summary','Trade lifecycle · IST'));
      for(const e of d.events)history.append(node('p',[labelTime(e.at),e.type,e.reason].filter(Boolean).join(' · ')));
      if(d.review)detail.append(reviewButton(d.review));
      detail.append(history);
    }
    for(const [key,name,value,values] of options){
      const label=node('label',name),field=node('select');
      field.id='filter-'+key;
      field.add(new Option('All',''));
      for(const v of values||[value])if(v)field.add(new Option(v,v));
      field.onchange=apply;
      label.append(field);filters.append(label);
    }
    const clear=btn('Clear filters',()=>{for(const f of filters.querySelectorAll('select'))f.value='';apply()});
    clear.id='clear-filters';filters.append(clear);
    host.replaceChildren(filters,summary,detail);apply();
  }
  function regime(d) {
    const host=get('regime'),r=d.report.regime;
    if(!r){host.replaceChildren(note('No verified context.'));return}
    host.replaceChildren(heading('Minute context · '+r.label),
      note(r.explanation),group(tile('First visible open',r.evidence.first_open),
      tile('VWAP',r.evidence.vwap),tile('Last close',r.evidence.last_close),
      tile('Coverage',r.coverage,'Completed minutes')),
      note(r.version+' · '+r.factor_version+' · '+r.score_status+' · No calibrated score or trade recommendation.'));
  }
  window.confirmationPanel=context=>{
    const panel=node('details',null,'timeline confirmation');
    const summary=node('summary','Confirmation evidence');
    panel.append(summary);
    if(!context){
      panel.append(note('No verified proposal receipt.'));
      return panel;
    }
    summary.append(' · '+context.direction+' · '+context.coverage+' minutes · '+context.score_status);
    panel.append(note(labelTime(context.as_of)+' IST · '+context.label+' · '+context.review_version));
    if(context.abstention){
      panel.append(note('Directional evidence withheld · '+context.abstention));
      return panel;
    }
    const labels={first_open:'vs first open · pts',vwap:'vs VWAP · pts'};
    panel.append(group(...context.factors.map(f=>tile(labels[f.reference],f.points_display,f.relation))),
      note('Price points signed toward the proposed side, rounded to four decimal places. Both factors share the same close. No combined score or forecast.'),
      note('Confirmation close · '+context.evidence.last_close+' · '+context.version+' · '+context.factor_version));
    return panel;
  };
  function edge(d) {
    const host=get('analytics'),r=d.report,e=r.edge;
    if(!e){host.replaceChildren(note(r.unavailable?'Signal evidence unavailable.':'No verified signal for this session.'));return}
    host.replaceChildren(heading(r.strategy+' · '+e.direction+' · '+e.status),
      note(r.instrument+' · '+r.date+' · '+r.signal_count+' signal · Confirmation context · '+(e.context?.label||'Unknown')),
      group(...Object.entries(e.counts).map(([name,count])=>tile(name,count))),
      note('Acceptance and terminal status can overlap. Missed counts explicit missed opens only. Ignored requires an explicit event.'),
      group(tile('Available IST',labelTime(e.available)),tile('Decision',e.decision),
        tile('Decision latency · microseconds',e.latency_us),tile('Reason',e.reason||'—')));
    if(d.review)host.append(reviewButton(d.review));
    host.append(window.confirmationPanel(e.context));
    if(Object.keys(e.rejection_reasons).length)host.append(heading('Rejection reasons'),
      group(...Object.entries(e.rejection_reasons).map(([k,v])=>tile(k,v))));
    const x=r.excursions, section=node('div');
    section.id='excursions';
    section.append(heading('Exposure · observed excursion bounds'),
      group(tile('MFE · points',x?.mfe),tile('MAE · points',x?.mae),
        tile('Full bars',x?.bars),tile('Volume exclusions',x?.excluded_volume)),
      note('Whole minutes inside actual exposure only. Partial intervals and ambiguous exit bars are excluded. No fill means no excursion estimate.'));
    const table=node('table');table.id='forwards';
    const h=table.createTHead().insertRow();
    for(const label of ['Horizon','Endpoint IST','Directional points','Evidence'])h.append(node('th',label));
    const body=table.createTBody();
    for(const row of e.forward) {
      const tr=body.insertRow();
      for(const value of [row.minutes+'m',labelTime(row.at),fmt(row.points),row.reason||'Complete'])tr.insertCell().textContent=value;
    }
    host.append(section,heading('Hypothetical forward movement'),
      note('Change from the completed close at availability, signed by side. No assumed fill or P&L.'),
      table,note(e.withheld||e.measured+' of 4 horizons measured. Overlapping windows from one session cannot establish statistical confidence or comparative performance.'));
  }
  let generation=0;
  function conversation(d,query,navigate){
    const answers=get('answers'),form=get('ask-form'),field=get('ask-question'),send=get('ask-send');
    const clear=()=>{generation++;answers.replaceChildren();field.value='';send.disabled=false};
    clear();
    if(!d)return;
    get('clear-chat').onclick=clear;
    const prompts=['What happened to the signal?','What is my net P&L?','Explain slippage','What is my position risk?'];
    if(d.review && d.signals[0].status==='EXPIRED' && d.now===d.signals[0].expires)
      prompts.unshift('Why was this missed?');
    get('suggestions').replaceChildren(...prompts.map(q=>
      btn(q,()=>{field.value=q;form.requestSubmit()})));
    form.onsubmit=async ev=>{
      ev.preventDefault();
      const question=field.value.trim(), ticket=generation;
      if(!question||send.disabled)return;
      field.value='';send.disabled=true;
      const card=node('article');
      card.append(node('strong',question));
      answers.append(card);
      try {
        const response=await query('ask',{question});
        if(ticket!==generation)return;
        card.append(node('p',response.answer));
        if(d.review && response.signal_id===d.signals[0].signal_id)
          card.append(reviewButton(d.review));
        for(const ref of response.citations){
          const source=btn(ref.label+' ↗',()=>navigate(ref.page));
          card.append(source,node('small',ref.fields.join(' · ')));
        }
      } catch {
        if(ticket===generation)card.append(note('Evidence changed or unavailable. Refresh before asking again.'));
      } finally {
        if(ticket===generation)send.disabled=false;
      }
    };
  }
  window.renderReports=(d,query,navigate)=>{
    if(dialog.open)dialog.close();
    for(const id of ['edge','journal']){
      get('review-'+id).onclick=()=>{
        dialog.close();
        navigate(id);
        get(id==='edge'?'analytics':'journal-report').scrollIntoView({block:'start'});
      };
    }
    conversation(d,query,navigate);
    if(!d)return;
    get('signals').querySelector('.review-open')?.remove();
    if(d.review)get('signals').append(reviewButton(d.review));
    journal(d);edge(d);regime(d);
  };
})();
