/* Offline design fixture. No feed, account, strategy or execution dependencies. */
(() => {
  'use strict';
  const up = '#32d3af', down = '#ff687e', accent = '#a49bfd', muted = '#96a6bc';
  const ns = 'http://www.w3.org/2000/svg';
  const price = n => n.toFixed(2);
  const time = i => {
    const m = 555 + i;
    return [Math.floor(m / 60), m % 60].map(v => String(v).padStart(2, '0')).join(':');
  };
  const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi, n));
  const svg = (parent, tag, attrs, label) => {
    const el = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (label !== undefined) el.textContent = label;
    parent.append(el);
    return el;
  };
  const tick = n => Math.round(n * 20) / 20;
  // Handmade geometry and deterministic noise. The levels are illustrative only.
  const path = [48, 93, 66, 80, 56, 31, 52, 40, 69, 46, 57, 99, 84, 125, 110, 143, 94, 107, 120];
  const bars = [];
  let seed = 31;
  function noise() {
    seed = seed * 16807 % 2147483647;
    return seed / 2147483647;
  }
  for (let i = 0; i < 180; i++) {
    const k = Math.floor(i / 10), f = (i % 10) / 10;
    const o = i ? bars[i - 1].c : 25048;
    const c = i === 179 ? 25120 : tick(25000 + path[k] * (1-f) + path[k+1] * f +
      Math.sin(i * 1.19) * 7 + (noise() - .5) * 13);
    const h = tick(Math.max(o,c) + 1 + noise() * 10);
    const l = tick(Math.min(o,c) - 1 - noise() * 10);
    const v = Math.round((4 + Math.abs(o-c)) * (80 + noise() * 400));
    bars.push({o, c, h, l, v});
  }
  const instances = new WeakMap();

  window.drawChart = (element, {compact = false} = {}) => {
    instances.get(element)?.();
    const root = document.createElement('div');
    root.style.cssText = 'height:100%;display:flex;flex-direction:column;color:#c1cee0;background:#10151e;font:12px system-ui;overflow:hidden';
    element.replaceChildren(root);
    const toolbar = document.createElement('div');
    toolbar.style.cssText = 'display:flex;align-items:center;gap:4px;padding:6px 8px;border-bottom:1px solid #222c39';
    root.append(toolbar);
    const disclaimer = document.createElement('div');
    disclaimer.textContent = 'SYNTHETIC  /  Independent chart and trade examples  ·  No execution';
    disclaimer.style.cssText = 'padding:6px 9px;color:#ffcf88;background:#211f1c;font-size:11px';
    root.append(disclaimer);
    const selectedInfo = document.createElement('span');
    selectedInfo.style.cssText = 'position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden';
    selectedInfo.setAttribute('role','status');
    root.append(selectedInfo);
    const plot = svg(root,'svg',{width:'100%',tabindex:0, role:'group',
      'aria-label':'Synthetic NIFTY Futures, one minute, IST. Left and right inspect candles. Shift and arrows pan. Plus and minus zoom. Home resets.'});
    plot.style.cssText = 'display:block;flex:1;min-height:0;touch-action:pan-y;cursor:crosshair;user-select:none;font:11px ui-monospace,Menlo,monospace;font-variant-numeric:tabular-nums';
    const legend = document.createElement('span');
    legend.textContent = '1m · IST';
    legend.style.cssText = 'white-space:nowrap;font-weight:600;margin:0 auto 0 2px;color:#99abc0';
    toolbar.append(legend);
    let width, height, count, start, selected, drag, pointerY, renderCursor;
    let average = !compact, levels = !compact;
    function button(label, title, action) {
      const b = document.createElement('button');
      b.type = 'button';
      b.title = title;
      b.setAttribute('aria-label',title);
      b.textContent = label;
      b.style.cssText = 'display:block;min-width:26px;min-height:28px;padding:0 5px;border:1px solid #303c4d;border-radius:5px;background:#18202b;color:#ced9ea;font:600 11px system-ui;cursor:pointer';
      b.onclick = action;
      toolbar.append(b);
      return b;
    }
    function toggle(b, active, color) {
      b.setAttribute('aria-pressed', String(active));
      b.style.color = active ? color : '#aab7c8';
      b.style.background = active ? color+'18' : '#18202b';
    }
    const ma = button('SMA 9','Toggle 9-bar simple moving average', () => {average = !average; draw();});
    const lines = button('Levels','Toggle illustrative entry, stop and target', () => {levels = !levels; draw();});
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
    function reset() {
      count = clamp(Math.floor((plot.clientWidth - 60) / 8), 28, 108);
      start = bars.length - count;
      selected = pointerY = null;
      draw();
    }
    function zoom(scale, fraction = 1) {
      const next = clamp(Math.round(count * scale), 14, bars.length);
      start = clamp(start + Math.round((count-next)*fraction), 0, bars.length-next);
      count = next;
      selected = pointerY = null;
      draw();
    }
    function pan(n) {
      start = clamp(n, 0, bars.length-count);
      selected = pointerY = null;
      draw();
    }
    function draw() {
      toggle(ma, average, accent);
      toggle(lines, levels, '#8cb9ff');
      width = plot.clientWidth - 66;
      height = plot.clientHeight - 23;
      if (width < 60 || height < 80) return;
      plot.replaceChildren();
      const data = bars.slice(start,start+count);
      const small = width < 430;
      const left = 8, top = small ? 44 : 31;
      const xStep = (width-left) / count;
      const x = j => left + (j+.5)*xStep;
      const bottom = height - (height-top)*.19;
      const means = data.map((_,j) => {
        const end = j+start+1;
        return end < 9 ? null : bars.slice(end-9,end).reduce((s,b) => s+b.c,0)/9;
      });
      const domain = average ? means.filter(n => n !== null) : [];
      if (levels) domain.push(25040,25160);
      const high = Math.max(...data.map(b=>b.h), ...domain) + 12;
      const low = Math.min(...data.map(b=>b.l), ...domain) - 12;
      const y = n => top+(high-n)/(high-low)*(bottom-top);
      const text = (parent,x,y,content,fill = muted,anchor='start') =>
        svg(parent,'text',{x,y,fill,'text-anchor':anchor},content);
      const line = (parent,x1,y1,x2,y2,stroke='#222c39',dash='none') =>
        svg(parent,'line',{x1,y1,x2,y2,stroke,'stroke-dasharray':dash});
      const box = (parent,x,y,width,height,fill,rx=0) =>
        svg(parent,'rect',{x,y,width,height,fill,rx});
      const dy = [5,10,20,25,50,100].find(d => y(low)-y(low+d)>35) || 100;
      const close = data[count-1].c;
      const tags = levels ? [[25160,up,'Target'], [25080,'#78b4ff','Entry'], [25040,down,'Stop']] : [];
      const shades = b => b.c >= b.o ? up : down;
      const latest = shades(data[count-1]);
      for (let i=Math.ceil(low/dy)*dy; i<high; i+=dy) {
        line(plot,0,y(i),width,y(i));
        if ([close,...tags.map(([n])=>n)].every(n=>Math.abs(y(i)-y(n))>16)) {
          text(plot,width+7,y(i)+4,price(i));
        }
      }
      const dx = [5,10,15,30,60,90,180].find(d=>d*xStep>59) || 180;
      for(let j=0;j<count;j++) {
        if ((j+start+555)%dx || x(j)<19) continue;
        line(plot,x(j),top,x(j),height);
        text(plot,x(j),height+15,time(j+start),muted,'middle');
      }
      const maxV = Math.max(...data.map(b=>b.v));
      const w = Math.max(1, xStep*.68);
      data.forEach((b,j) => {
        const a = x(j), color = shades(b);
        line(plot,a,y(b.h),a,y(b.l),color);
        box(plot,a-w/2,y(Math.max(b.o,b.c)),w,Math.max(1,Math.abs(y(b.o)-y(b.c))),color);
        const size = (height-bottom)*.92*b.v/maxV;
        box(plot,a-w/2,height-size,w,size,color+'73');
      });
      if (average) {
        const points = means.map((n,j)=>n===null ? '' : x(j)+','+y(n)).join(' ');
        svg(plot,'polyline',{points,stroke:accent,'stroke-width':1.6,fill:'none'});
      }
      line(plot,0,height,width,height);
      text(plot,width+7,height-5,'Volume');
      const pill = (parent, at, color, value) => {
        box(parent,width+2,at-9,61,18,color,3);
        text(parent,width+32,at+4,price(value),'#0b121d','middle');
      };
      for (const [n,color,label] of tags) {
        line(plot,0,y(n),width,y(n),color+'a0','5 5');
        box(plot,4,y(n)-9,54,18,'#10151eea',3);
        text(plot,9,y(n)+4,label,color);
        pill(plot,y(n),color,n);
      }
      line(plot,0,y(close),width,y(close),latest,'2 3');
      if (tags.every(([n])=>Math.abs(y(n)-y(close))>18)) pill(plot,y(close),latest,close);
      const overlay = svg(plot,'g',{'pointer-events':'none'});
      renderCursor = () => {
        overlay.replaceChildren();
        const j = selected ?? count-1;
        const b = data[j];
        const label = time(start+j)+'  O '+price(b.o)+'  H '+price(b.h);
        const tail = 'L '+price(b.l)+'  C '+price(b.c);
        selectedInfo.textContent = time(start+j)+' IST. Open '+price(b.o)+', high '+price(b.h)+
          ', low '+price(b.l)+', close '+price(b.c)+', volume '+b.v;
        if (small) {
          text(overlay,8,15,label,shades(b));
          text(overlay,8,31,tail+(width>190?'  V '+b.v:''),shades(b));
        } else text(overlay,8,19,label+'  '+tail+'  V '+b.v,shades(b));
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
      observer.disconnect();
      root.remove();
      instances.delete(element);
    };
    instances.set(element,cleanup);
    return cleanup;
  };
})();
