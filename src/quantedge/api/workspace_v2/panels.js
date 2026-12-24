// Read-only views. Preserve decimal strings and distinguish absent evidence from zero.
(() => {
  'use strict';
  const clock = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', second: '2-digit'
  });
  function time(value) {
    const at = value && new Date(value);
    return at && Number.isFinite(at.getTime()) ? clock.format(at) : '—';
  }
  const text = (tag, value, cls = '') => {
    const node = document.createElement(tag);
    node.className = cls;
    node.textContent = value ?? '—';
    return node;
  };
  const box = (cls, ...children) => {
    const node = text('div', '', cls);
    node.append(...children);
    return node;
  };
  // Keep exact decimal digits. Trim only redundant fractional zeros beyond paise.
  const amount = value => value == null ? '—' : String(value).replace(/(\.\d{2}\d*?)0+$/, '$1');
  const tone = value => !value || /^0(\.0+)?$/.test(value) ? '' :
    String(value).startsWith('-') ? 'qe-loss' : 'qe-gain';
  const card = (title, label) => box('qe-card', box('qe-heading',
    text('h2', title), text('span', label, 'qe-chip')));
  const pair = (name, value, cls) =>
    box('qe-pair', text('span', name), text('strong', amount(value), cls));
  const hint = msg => text('p', msg, 'qe-hint');
  const offlineOnly = d => d.mode === 'history' || d.mode === 'sample';

  function health(d, fresh) {
    const h = d.health || {};
    const check = d.reconciliation;
    const evidence = check ? (check.complete ? 'Verified' : check.outcome === 'VERIFIED' ? 'Pending' : check.outcome || 'Pending') : 'N/A · offline';
    const status = box('qe-health',
      pair('Local', h.status || 'Unknown'),
      pair('Replay book', fresh ? 'Fresh' : d.position && d.demo ? 'No fresh mark' : 'Unavailable', fresh ? 'qe-gain' : ''),
      pair('REST', evidence), pair('Recovery', d.recovery || '—'));
    if (h.last_received) status.append(pair('As of', time(h.last_received) + ' IST'));
    return status;
  }

  function depth(d, fresh) {
    const rows = fresh ? d.depth || [] : [];
    const cardNode = card('Market depth', rows.length ? 'D' + rows.length : 'No book');
    if (!rows.length) {
      cardNode.append(hint(offlineOnly(d) ? 'Candle replay has no depth.' :
        'No fresh replay quotes. Prices and sizes withheld.'));
      return cardNode;
    }
    const table = document.createElement('table');
    table.className = 'qe-book';
    table.setAttribute('aria-label', 'Displayed replay quotes and sizes');
    const header = table.createTHead().insertRow();
    for (const label of ['Size', 'Bid', 'Ask', 'Size']) header.append(text('th', label));
    const body = table.createTBody();
    const peak = Math.max(1, ...rows.flatMap(level => [level.bid_qty, level.ask_qty]));
    for (const level of rows) {
      const row = body.insertRow();
      for (const key of ['bid_qty', 'bid', 'ask', 'ask_qty']) {
        const cell = row.insertCell();
        cell.textContent = amount(level[key]);
        // Relative size shading only, never a value used by the replay engine.
        if (key.endsWith('_qty') && Number.isFinite(peak) && level[key] != null) {
          cell.style.setProperty('--size', (100 * level[key] / peak) + '%');
        }
      }
    }
    cardNode.append(table, hint(rows.length === 1 ?
      'Best bid and ask only. Full D5 unavailable.' : 'Shading shows relative displayed size.'));
    return cardNode;
  }

  function risk(d, fresh) {
    const p = d.position;
    const mark = p && fresh && d.valuation?.fresh === true ? d.valuation : null;
    const node = card('Position & risk', p ? p.direction + ' · ' + p.quantity : 'No position');
    if (offlineOnly(d)) {
      node.append(hint('Prices only. No paper account or valuation.'));
      return node;
    }
    if (p) {
      node.append(text('div', 'Estimated unrealized · ' + (d.capital?.currency || 'currency unknown'), 'qe-label'),
        text('strong', amount(mark?.unrealized), 'qe-mark ' + tone(mark?.unrealized)),
        hint(mark ? mark.source + ' ' + amount(mark.price) + ' · ' + time(mark.as_of) + ' IST · fresh in replay' :
          'No verified fresh mark. Estimate withheld.'),
        pair('Filled at ' + time(p.opened) + ' IST', p.entry),
        pair('Stop / target', amount(p.stop) + ' / ' + amount(p.target)),
        pair('Planned price risk', p.planned), pair('Filled price risk', p.risk),
        pair('Estimated stop costs', p.costs), pair('Estimated loss at stop', p.estimate),
        hint('Gaps and costs may increase losses.'));
    }
    node.append(box('qe-summary',
      pair('Initial capital · ' + (d.capital?.currency || 'unavailable'), d.capital?.initial),
      pair('Margin', p?.margin ?? d.capital?.margin),
      pair('Realized gross', d.gross, tone(d.gross)),
      pair('Realized net', d.net, tone(d.net))));
    return node;
  }

  function signals(d) {
    const rows = d.signals || [];
    const node = card('Signal activity', rows.length === 1 ? '1 signal' : rows.length + ' signals');
    if (!rows.length) node.append(hint(offlineOnly(d) ?
      'Signal generation disabled in this replay.' : 'No signal recorded.'));
    for (const s of rows) {
      node.append(box('qe-fields', ...[
        ['Side', s.direction], ['Decision', s.status], ['Generated IST', time(s.generated)],
        ['Available IST', time(d.report?.edge?.available)],
        ['Expires IST', time(s.expires)], ['Proposed entry', s.entry],
        ['Stop', s.stop], ['Target', s.target], ['Reason', s.reason]
      ].map(([key, val]) => pair(key, val))), hint('Signal ID · ' + amount(s.signal_id)));
    }
    return node;
  }

  function trades(d) {
    const node = card('Simulated trades', d.capital?.currency || 'Offline');
    if (!d.trades?.length) node.append(hint('No closed paper trades in this session.'));
    for (const t of d.trades || []) {
      const details = document.createElement('details');
      const summary = text('summary', time(t.opened) + ' IST · ' + t.direction + ' × ' + t.quantity);
      summary.append(text('strong', 'Net ' + amount(t.net), tone(t.net)));
      details.append(summary, box('qe-fields', ...[
        ['Entry', t.entry], ['Exit', t.exit], ['Closed IST', time(t.closed)],
        ['Reason', t.reason], ['Entry fee', t.opening_fee], ['Exit fee', t.closing_fee],
        ['Gross', t.gross], ['Charges', t.charges]
      ].map(([key, val]) => pair(key, val))), hint('Trade ID · ' + amount(t.trade_id)));
      node.append(details);
    }
    return node;
  }

  const views = {health, depth, risk, signals, trades};
  window.renderPanels = d => {
    const valid = d?.schema_version === 2 && ['demo', 'history', 'journal', 'sample'].includes(d.mode);
    const fresh = valid && d.mode === 'demo' && d.health?.fresh === true &&
      d.health.status === 'SIMULATED' && d.recovery !== 'Recovery required';
    for (const [id, render] of Object.entries(views)) {
      const parent = document.getElementById(id);
      if (!parent) continue;
      if (!valid) {
        parent.replaceChildren();
        continue;
      }
      const next = render(d, fresh);
      // Do not reset an expanded trade or its keyboard focus on identical updates.
      if (id === 'trades' && parent.firstElementChild) {
        const prior = parent.querySelectorAll('details');
        next.querySelectorAll('details').forEach((item, i) => {
          if (prior[i]?.textContent === item.textContent) item.open = prior[i].open;
        });
      }
      if (!next.isEqualNode(parent.firstElementChild)) parent.replaceChildren(next);
    }
  };
})();
