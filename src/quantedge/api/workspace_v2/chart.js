/* Geometry only. All intervals, volumes, ranges and trade levels come from Python. */
(() => {
  'use strict';
  const up = '#32d3af', down = '#ff687e', accent = '#a49bfd', muted = '#96a6bc';
  const ns = 'http://www.w3.org/2000/svg';
  const price = n => n.toFixed(2);
  const ist = new Intl.DateTimeFormat('en-GB', {
    timeZone:'Asia/Kolkata', hour:'2-digit', minute:'2-digit', hourCycle:'h23'
  });
  const modes = {demo:'Synthetic demo', history:'Historical replay', sample:'Sample', journal:'Journal'};
  const validPrice = v => Number.isFinite(Number(v)) && Number(v)>0;
  const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi, n));
  const svg = (parent, tag, attrs, label) => {
    const el = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (label !== undefined) el.textContent = label;
    parent.append(el);
    return el;
  };
  const instances = new WeakMap();

  window.createChart = (element, {observation=false}={}) => {
    const labels = observation ? {
      observation:'Observation · REST verified candles',
      synthetic_observation:'Synthetic · REST verified candles'
    } : modes;
    instances.get(element)?.();
    const root = document.createElement('div');
    Object.assign(root.style, {
      height:'100%',
      display:'flex',
      flexDirection:'column',
      color:'#c1cee0',
      background:'#10151e',
      font:'12px system-ui',
      overflow:'hidden'
    });
    element.replaceChildren(root);
    const toolbar = document.createElement('div');
    Object.assign(toolbar.style, {
      display:'flex',
      alignItems:'center',
      flexWrap:'wrap',
      gap:'4px',
      padding:'6px 8px',
      borderBottom:'1px solid #222c39'
    });
    root.append(toolbar);
    const disclaimer = document.createElement('div');
    disclaimer.className = 'chart-status';
    Object.assign(disclaimer.style, {
      padding:'6px 9px',
      color:'#ffcf88',
      background:'#211f1c',
      fontSize:'11px'
    });
    root.append(disclaimer);
    const selectedInfo = document.createElement('span');
    Object.assign(selectedInfo.style, {
      position:'absolute',
      clipPath:'inset(50%)',
      width:'1px',
      height:'1px',
      overflow:'hidden'
    });
    selectedInfo.setAttribute('role','status');
    root.append(selectedInfo);
    const plot = svg(root,'svg',{width:'100%',tabindex:0, role:'group',
      'aria-label':'Completed candles, IST. Left and right inspect candles. Shift and arrows pan. Plus and minus zoom. Home resets.'});
    Object.assign(plot.style, {
      display:'block',
      flex:'1',
      minHeight:'0',
      touchAction:'pan-y',
      cursor:'crosshair',
      userSelect:'none',
      font:'11px ui-monospace,Menlo,monospace',
      fontVariantNumeric:'tabular-nums'
    });
    const legend = document.createElement('span');
    legend.textContent = 'IST';
    Object.assign(legend.style, {
      whiteSpace:'nowrap',
      fontWeight:'600',
      margin:'0 auto 0 2px',
      color:'#99abc0'
    });
    toolbar.append(legend);
    let width, height, count, start, selected, drag, pointerY, renderCursor;
    let frame='1m', bars=[], range, levels=true, shading=true, latest, key, planned, tags=[];
    let preferred=0, fit=false, alive=true, levelTime, hasGap=false;
    const time = i => bars[i].time;
    function button(label, title, action) {
      const b = document.createElement('button');
      b.type = 'button';
      b.title = title;
      b.setAttribute('aria-label',title);
      b.textContent = label;
      Object.assign(b.style, {
        display:'block',
        minWidth:'26px',
        minHeight:'28px',
        padding:'0 5px',
        border:'1px solid #303c4d',
        borderRadius:'5px',
        background:'#18202b',
        color:'#ced9ea',
        font:'600 11px system-ui',
        cursor:'pointer'
      });
      b.onclick = action;
      toolbar.append(b);
      return b;
    }
    function toggle(b, active, color) {
      b.setAttribute('aria-pressed', String(active));
      b.style.color = active ? color : '#aab7c8';
      b.style.background = active ? color+'18' : '#18202b';
    }
    const frames = [1,5,15].map(n => button(n+'m', n===1?'1 minute':n+' minutes', () => {
      frame=n+'m';
      bars=[];
      key=null;
      update(latest);
    }));
    const orb = button('ORB','Toggle opening range', () => {shading=!shading; draw()});
    const lines = button('Levels','Toggle entry, stop and target', () => {levels=!levels; draw()});
    if (observation) {
      orb.remove();
      lines.remove();
      shading = levels = false;
    }
    button('−','Zoom out',() => zoom(1.3));
    button('+','Zoom in',() => zoom(.75));
    button('↺','Reset view',reset);
    if (document.fullscreenEnabled) {
      button('⛶','Toggle chart fullscreen',async () => {
        try {
          if (document.fullscreenElement === root) await document.exitFullscreen();
          else await root.requestFullscreen();
        } catch { legend.textContent = 'Blocked'; }
      });
    }
    function update(snapshot) {
      if (!alive) return;
      latest = snapshot?.schema_version===2 && Object.hasOwn(labels,snapshot.mode) ? snapshot : null;
      const input = latest?.series?.[frame] || [];
      const signal = latest?.signals?.at(-1);
      planned = !latest?.position && ['PENDING','ACCEPTED'].includes(signal?.status);
      const source = latest?.position || (planned ? signal : null);
      levelTime=Date.parse(source?.opened ?? source?.generated);
      const nextRange = latest?.opening_range;
      const nextKey = JSON.stringify([latest?.mode,frame,input,nextRange,source,planned]);
      if (key === nextKey) return;
      key=nextKey;
      const follow = !bars.length || start+count>=bars.length;
      const restart = bars.length>input.length || !bars.length ||
        bars[0].at!==Date.parse(input[0]?.timestamp);
      bars=input.map(b=>({
        at:Date.parse(b.timestamp), o:+b.open,c:+b.close,h:+b.high,l:+b.low,v:b.volume
      }));
      if (!bars.every(b=>Number.isFinite(b.at) && [b.o,b.c,b.h,b.l].every(validPrice))) bars=[];
      for (const b of bars) b.time=ist.format(b.at);
      hasGap=bars.some((b,i)=>i>0 && b.at-bars[i-1].at!==parseInt(frame,10)*60000);
      range=validPrice(nextRange?.high) && validPrice(nextRange?.low) &&
          Date.parse(nextRange.start)<Date.parse(nextRange.end) ? nextRange : null;
      tags=source && [source.target,source.entry,source.stop].every(validPrice) ?
        [[+source.target,up,'Target'],[+source.entry,'#78b4ff','Entry'],[+source.stop,down,'Stop']] : [];
      if (restart) return reset();
      count=Math.min(bars.length, fit ? bars.length : preferred);
      if (follow) start=bars.length-count;
      selected=pointerY=null;
      draw();
    }
    function reset() {
      preferred=clamp(Math.floor((plot.clientWidth-60)/8),28,108);
      count=Math.min(preferred,bars.length);
      fit=false;
      start=bars.length-count;
      selected=pointerY=drag=null;
      draw();
    }
    function zoom(scale, fraction = 1) {
      if (!bars.length) return;
      const next = clamp(Math.round(count * scale), Math.min(3,bars.length), bars.length);
      fit=scale>1 && next===bars.length;
      start = clamp(start + Math.round((count-next)*fraction), 0, bars.length-next);
      count = preferred = next;
      selected = pointerY = null;
      draw();
    }
    function pan(n) {
      start = clamp(n, 0, bars.length-count);
      selected = pointerY = null;
      draw();
    }
    function draw() {
      frames.forEach(b=>toggle(b,b.textContent===frame,up));
      toggle(orb, shading, accent);
      toggle(lines, levels, '#8cb9ff');
      const frameMs=parseInt(frame,10)*60000;
      const atTail = start+count===bars.length;
      const active = levels && count && (atTail || bars[start+count-1].at+frameMs>=levelTime) ? tags : [];
      const details = [latest ? labels[latest.mode] : 'Unavailable', frame, 'IST'];
      if (shading && range) details.push('ORB '+range.low+' – '+range.high);
      if (active.length) {
        details.push(planned ? 'Planned levels' : 'Position levels');
        if (Number.isFinite(levelTime)) details.push('From '+ist.format(levelTime));
      }
      if (hasGap) details.push('Gaps compressed');
      disclaimer.textContent = details.join(' · ');
      width = plot.clientWidth - 66;
      height = plot.clientHeight - 23;
      renderCursor = null;
      plot.replaceChildren();
      if (width < 60 || height < 80) return;
      if (!count) {
        selectedInfo.textContent='No completed '+frame+' candles available';
        svg(plot,'text',{x:'50%',y:'50%','text-anchor':'middle',fill:muted},selectedInfo.textContent);
        return;
      }
      const data = bars.slice(start,start+count);
      const small = width < 430;
      const left = 8, top = small ? 44 : 31;
      const xStep = (width-left) / count;
      const x = j => left + (j+.5)*xStep;
      const bottom = height - (height-top)*.19;
      const domain = active.map(([n])=>n);
      const rangeVisible = shading && range &&
        data.at(-1).at + parseInt(frame,10)*60000 >= Date.parse(range.end);
      if (rangeVisible) domain.push(+range.high,+range.low);
      const max = Math.max(...data.map(b=>b.h), ...domain);
      const min = Math.min(...data.map(b=>b.l), ...domain);
      const pad = Math.max((max-min)*.1,.01);
      const high = max+pad, low=min-pad;
      const y = n => top+(high-n)/(high-low)*(bottom-top);
      const text = (parent,x,y,content,fill = muted,anchor='start') =>
        svg(parent,'text',{x,y,fill,'text-anchor':anchor},content);
      const line = (parent,x1,y1,x2,y2,stroke='#222c39',dash='none') =>
        svg(parent,'line',{x1,y1,x2,y2,stroke,'stroke-dasharray':dash});
      const box = (parent,x,y,width,height,fill,rx=0) =>
        svg(parent,'rect',{x,y,width,height,fill,rx});
      const dy = (high-low)/Math.max(2,Math.floor((bottom-top)/46));
      const close = data[count-1].c;
      const shades = b => b.c >= b.o ? up : down;
      const closeColor = shades(data[count-1]);
      for (let k=1; k*dy<high-low; k++) {
        const i = low + k*dy;
        line(plot,0,y(i),width,y(i));
        if ([close,...active.map(([n])=>n)].every(n=>Math.abs(y(i)-y(n))>16)) {
          text(plot,width+7,y(i)+4,price(i));
        }
      }
      let lastLabel=-50;
      for(let j=0;j<count;j++) {
        if (x(j)-lastLabel<58 || x(j)<19) continue;
        lastLabel=x(j);
        line(plot,x(j),top,x(j),height);
        text(plot,x(j),height+15,time(j+start),muted,'middle');
      }
      if (rangeVisible) {
        const from = data.findIndex(b=>b.at>=Date.parse(range.start));
        if (from>=0) {
          const at=x(from)-xStep/2;
          const end=data.findIndex(b=>b.at>=Date.parse(range.end));
          const edge=end<0 ? width : x(end)-xStep/2;
          box(plot,at,y(+range.high),width-at,y(+range.low)-y(+range.high),accent+'13');
          box(plot,at,y(+range.high),edge-at,y(+range.low)-y(+range.high),accent+'22');
          for (const value of [range.high,range.low]) line(plot,at,y(+value),width,y(+value),accent+'a0','4 4');
        }
      }
      const maxV = Math.max(1,...data.map(b=>b.v ?? 0));
      const w = clamp(xStep*.68,1,36);
      data.forEach((b,j) => {
        const a = x(j), color = shades(b);
        line(plot,a,y(b.h),a,y(b.l),color);
        box(plot,a-w/2,y(Math.max(b.o,b.c)),w,Math.max(1,Math.abs(y(b.o)-y(b.c))),color);
        if (b.v == null) return;
        const size = (height-bottom)*.92*b.v/maxV;
        box(plot,a-w/2,height-size,w,size,color+'73');
      });
      line(plot,0,height,width,height);
      text(plot,width+7,height-5,'Volume');
      const pill = (parent, at, color, value) => {
        box(parent,width+2,at-9,61,18,color,3);
        text(parent,width+32,at+4,price(value),'#0b121d','middle');
      };
      for (const [n,color,label] of active) {
        const j = data.findIndex(b=>b.at+frameMs>=levelTime);
        const since = j<0 ? width : Math.max(0, x(j) + xStep * ((levelTime-data[j].at)/frameMs-.5));
        // Never extend signal or fill levels back over earlier bars.
        // An overlay arriving after the last closed bar has an axis label only.
        line(plot,since,y(n),width,y(n),color+'a0','5 5');
        const labelX = Math.max(4,width-57);
        box(plot,labelX,y(n)-9,54,18,'#10151eea',3);
        text(plot,labelX+5,y(n)+4,label,color);
        pill(plot,y(n),color,n);
      }
      line(plot,0,y(close),width,y(close),closeColor,'2 3');
      if (active.every(([n])=>Math.abs(y(n)-y(close))>18)) pill(plot,y(close),closeColor,close);
      const overlay = svg(plot,'g',{'pointer-events':'none'});
      renderCursor = () => {
        overlay.replaceChildren();
        const j = selected ?? count-1;
        const b = data[j];
        const volume = b.v ?? '—';
        const label = time(start+j)+'  O '+price(b.o)+'  H '+price(b.h);
        const tail = 'L '+price(b.l)+'  C '+price(b.c);
        selectedInfo.textContent = time(start+j)+' IST. Open '+price(b.o)+', high '+price(b.h)+
          ', low '+price(b.l)+', close '+price(b.c)+', volume '+volume;
        if (small) {
          text(overlay,8,15,label,shades(b));
          text(overlay,8,31,tail+(width>190?'  V '+volume:''),shades(b));
        } else text(overlay,8,19,label+'  '+tail+'  V '+volume,shades(b));
        if (selected===null) return;
        const at = pointerY ?? y(b.c);
        line(overlay,x(j),top,x(j),height,muted,'3 4');
        line(overlay,0,at,width,at,muted,'3 4');
        if (at>=top && at<=bottom) pill(overlay,at,'#d4e0f5', high-(at-top)/(bottom-top)*(high-low));
        const tx = Math.max(23,x(j));
        box(overlay,tx-22,height,44,20,'#39465d',3);
        text(overlay,tx,height+14,time(j+start),'white','middle');
      };
      renderCursor();
    }
    plot.onpointerdown = e => {
      plot.setPointerCapture(e.pointerId);
      drag = {x:e.clientX,start};
      plot.onpointermove(e);
    };
    plot.onpointermove = e => {
      if (!renderCursor) return;
      const rect = plot.getBoundingClientRect();
      const step = (width-8)/count;
      if (drag && (drag.moved || Math.abs(drag.x-e.clientX)>=step)) {
        drag.moved = true;
        pan(drag.start+Math.round((drag.x-e.clientX)/step));
        return;
      }
      selected = clamp(Math.floor((e.clientX-rect.left-8)/step),0,count-1);
      pointerY = clamp(e.clientY-rect.top,0,height);
      renderCursor();
    };
    plot.onlostpointercapture = () => { drag = null; };
    plot.onpointerleave = e => {
      if (e.pointerType==='mouse' && !drag) {
        selected = pointerY = null;
        renderCursor?.();
      }
    };
    plot.onwheel = e => {
      e.preventDefault();
      zoom(e.deltaY < 0 ? .85 : 1.18,clamp((e.clientX-plot.getBoundingClientRect().left)/width,0,1));
    };
    plot.onkeydown = e => {
      if (!count) return;
      const direction = e.key==='ArrowLeft' ? -1 : e.key==='ArrowRight' ? 1 : 0;
      if (direction) {
        if (e.shiftKey) pan(start+direction*5);
        else {
          selected = clamp((selected ?? count-1)+direction,0,count-1);
          pointerY = null;
          renderCursor?.();
        }
      } else if (e.key==='Home' || e.key==='Escape') reset();
      else if (['+','=','-'].includes(e.key)) zoom(e.key==='-' ? 1.3 : .75);
      else return;
      e.preventDefault();
    };
    const observer = new ResizeObserver(draw);
    observer.observe(plot);
    reset();
    const cleanup = () => {
      alive=false;
      observer.disconnect();
      root.remove();
      instances.delete(element);
    };
    instances.set(element,cleanup);
    return {update,destroy:cleanup};
  };
})();
