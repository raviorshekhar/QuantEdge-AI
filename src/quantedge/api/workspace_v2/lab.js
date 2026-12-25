// Local what-if study. The server reprices each run. Only plot coordinates use Number.
(() => {
  'use strict';
  let snapshotKey = null;
  const node = (tag, text, id) => {
    const n = document.createElement(tag);
    if (text != null) n.textContent = text;
    if (id) n.id = id;
    return n;
  };
  const stamp = new Intl.DateTimeFormat('en-GB', {
    timeZone:'Asia/Kolkata', hour:'2-digit', minute:'2-digit', second:'2-digit'
  });
  function shape(parent, tag, attrs) {
    const n = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key,value] of Object.entries(attrs)) n.setAttribute(key, value);
    parent.append(n);
    return n;
  }
  function plot(result) {
    const card = node('section', null, 'lab-plot');
    const tabs = node('div');
    const equity = node('button', 'Closed equity · INR', 'lab-equity');
    const drawdown = node('button', 'Drawdown · %', 'lab-drawdown');
    tabs.append(equity, drawdown);
    const legend = node('p');
    legend.append(node('span','━━ Baseline'),node('span','┄┄ Scenario'));
    const graphic = node('div');
    const text = node('div');
    card.append(tabs, legend, graphic, text);
    const series = [result.baseline.equity, result.scenario.equity];
    const points = series.flat();
    const times = points.map(p => Date.parse(p.at));
    const first = Math.min(...times), last = Math.max(...times);
    const x = p => 12 + (Date.parse(p.at)-first)/(last-first)*476;
    function draw(metric) {
      const loss = metric === 'drawdown';
      equity.setAttribute('aria-pressed',String(!loss));
      drawdown.setAttribute('aria-pressed',String(loss));
      graphic.replaceChildren();
      text.replaceChildren();
      const values = points.map(p => Number(p[metric]));
      const low = Math.min(...values), high = Math.max(...values);
      const y = p => high === low ? 90 :
        16 + 148*(loss ? Number(p[metric])-low : high-Number(p[metric]))/(high-low);
      const svg = shape(graphic,'svg',{viewBox:'0 0 500 180','aria-hidden':'true'});
      for (const level of [16,53,90,127,164]) {
        shape(svg,'path',{d:'M12 '+level+'H488',stroke:'#283343'});
      }
      series.forEach((rows,i)=>{
        const color = i ? '#ba9bff' : '#47e2c2';
        const path = rows.map((p,j)=>j?'H'+x(p)+'V'+y(p):'M'+x(p)+' '+y(p)).join(' ');
        shape(svg,'path',{d:path,stroke:color,'stroke-width':i?2:4,fill:'none',
          'stroke-dasharray':i?'7 5':'none'});
        for (const p of rows) {
          const dot = shape(svg,'circle',{cx:x(p),cy:y(p),r:i?3:5,fill:color});
          shape(dot,'title',{}).textContent = stamp.format(new Date(p.at))+' IST · '+p[metric];
        }
        const detail = node('p');
        detail.append(node('strong',i?'Scenario':'Baseline'),
          ' · '+rows.map(p=>stamp.format(new Date(p.at))+' → '+p[metric]).join('  /  '));
        text.append(detail);
      });
      text.append(node('p','IST · Realized checkpoints only. Matching values overlap. One synthetic day cannot establish an edge.'));
    }
    equity.onclick = () => draw('equity');
    drawdown.onclick = () => draw('drawdown');
    draw('equity');
    return card;
  }
  function comparison(result) {
    const table = node('table');
    table.setAttribute('aria-label','Synthetic experiment comparison');
    const header = table.createTHead().insertRow();
    for (const name of ['Measure','Baseline','Scenario']) header.append(node('th',name));
    const body = table.createTBody();
    for (const [key,label] of Object.entries({
      net:'Net INR',gross:'Gross INR',charges:'Costs INR',drawdown:'Max drawdown %',
      planned_risk:'Planned risk INR',filled_risk:'Filled risk INR',net_r_display:'Net R · rounded',
      trades:'Trades',reason:'Outcome',denials:'Denials',buy:'Buy fee INR',sell:'Sell fee INR',
      slippage:'Slippage bps'
    })) {
      const row = body.insertRow();
      const th = node('th',label);
      th.scope = 'row';
      row.append(th);
      for (const run of [result.baseline,result.scenario]) {
        const value = key === 'denials' ? run.denials.join(', ') || 'None' : run[key];
        row.insertCell().textContent = value ?? '—';
      }
    }
    const manifest = node('details',null,'lab-manifest');
    manifest.append(node('summary','Reproducibility record'));
    const entries = {...result.manifest,baseline_sha256:result.baseline.config_sha256,
                     scenario_sha256:result.scenario.config_sha256,
                     baseline_net_r:result.baseline.net_r??'—',scenario_net_r:result.scenario.net_r??'—'};
    for (const [key,value] of Object.entries(entries)) {
      manifest.append(node('p',key.replaceAll('_',' ')+' · '+value));
    }
    const experiment = node('section');
    const changes = result.changes;
    experiment.append(table,node('p','Scenario minus baseline · Net INR '+changes.net+
      ' · Gross INR '+changes.gross+' · Costs INR '+changes.charges+
      ' · Drawdown change '+changes.drawdown+' percentage points','lab-change'),
      window.confirmationPanel(result.context));
    return [plot(result),experiment,manifest];
  }
  window.renderLab = (d, query) => {
    const root = document.getElementById('experiment');
    const ready = d?.mode === 'demo' && d.health?.status === 'SESSION CLOSED' &&
      d.backtest && d.recovery !== 'Recovery required';
    const key = ready ? d.evidence_id : null;
    if (key && key === snapshotKey && root.childElementCount) return;
    snapshotKey = key;
    root.replaceChildren();
    root.append(node('h2','Cost & slippage sensitivity'));
    if (!ready) {
      if (d) root.append(node('p','Finish a synthetic demo to compare two research runs. Historical prices alone cannot validate charges.'));
      else root.replaceChildren();
      return;
    }
    root.append(node('p','Set hypothetical flat fees per side and slippage. Both cases rerun the same ORB rules on the completed demo. Manual trades stay unchanged.'));
    const form = node('form');
    const status = node('p',null,'lab-status');
    status.setAttribute('role','status');
    const result = node('div',null,'lab-result');
    const run = node('button','Compare runs','lab-run');
    for (const [name,label] of [['buy','Buy fee · INR'],['sell','Sell fee · INR'],['slippage','Slippage · bps']]) {
      const field = node('label',label);
      const input = node('input',null,'lab-'+name);
      input.name = name;
      input.type = 'text';
      input.inputMode = 'decimal';
      input.autocomplete = 'off';
      input.required = true;
      input.pattern = name==='slippage'?'[0-9]{1,4}([.][0-9]{1,6})?':'[0-9]{1,12}([.][0-9]{1,2})?';
      input.title = name==='slippage'?'Nonnegative bps below 10000, up to six decimal places':'Nonnegative fee, up to two decimal places';
      field.append(input);
      form.append(field);
    }
    form.append(run);
    root.append(form,status,result);
    let generation = 0;
    form.oninput = () => {
      generation++;
      status.textContent = '';
      result.replaceChildren();
    };
    form.onsubmit = async event => {
      event.preventDefault();
      if (run.disabled) return;
      const request = ++generation;
      run.disabled = true;
      result.replaceChildren();
      status.textContent = 'Replaying both configurations…';
      try {
        const response = await query('study',Object.fromEntries(new FormData(form)));
        if (generation !== request || !form.isConnected) return;
        if (response.manifest.revision !== d.revision) throw Error('revision');
        result.replaceChildren(...comparison(response));
        if(d.review && response.manifest.signal_id===d.review.signals[0].signal_id)
          result.append(window.reviewButton(d.review));
        status.textContent = response.manifest.strategy+' · '+response.manifest.session_date+' · Synthetic session only';
      } catch {
        if (generation === request) status.textContent = 'Comparison unavailable. Check inputs and refresh the completed session.';
      } finally {
        run.disabled = false;
      }
    };
  };
})();
