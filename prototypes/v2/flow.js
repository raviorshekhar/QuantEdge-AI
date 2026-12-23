// Concept B. All links are fictional associations. No prices, forecasts or capital flows.
(() => {
  let serial = 0;
  const colors = ["#39e6c2", "#aa8bff", "#52afff", "#ffb75d"];
  const sectors = ["Banking", "Technology", "Energy", "Auto"];
  const groups = ["Watch", "Review", "Quiet"];
  const routes = [
    [0, "BNK 01", 0], [0, "BNK 02", 1], [1, "TEC 01", 0], [1, "TEC 02", 2],
    [2, "NRG 01", 1], [2, "NRG 02", 0], [3, "AUT 01", 2]
  ];
  window.drawFlow = el => {
    el.stopFlow?.();
    const id = "qflow" + ++serial;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    let paused = reduced.matches, chosen = "", previous = "";
    el.style.position = "relative";

    function paint() {
      const w = el.clientWidth, h = el.clientHeight;
      if (!w || !h || previous === w + "/" + h) return;
      previous = w + "/" + h;
      const small = w < 620, narrow = w < 420;
      const pad = narrow ? 8 : 16;
      const top = 31, base = h - 45;
      const slot = (base - top) / 7;
      const mid = (top + base) / 2;
      const x = [pad + (narrow ? 26 : 44), w * (small ? .49 : .331),
                 small ? w - pad - 33 : w * .635, w - pad - 48];
      const col = [narrow ? 44 : 76, narrow ? 78 : w < 760 ? 92 : 112,
                   small ? 66 : 82, 96];
      const ink = "#dfe8f7";
      const nodes = [], links = [];
      function node(c, i, label, color, center, rows) {
        const key = c + "-" + i;
        const height = Math.min(c === 2 ? 29 : 52, c === 2 ? slot*.69 : slot*1.06);
        const n = {key, c, i, rows, label, color, y:center, x:x[c], width:col[c], height};
        nodes.push(n);
        return n;
      }
      const all = routes.map((_, i) => i);
      const market = node(0, 0, "NIFTY", "#949aff", mid, all);
      const sectorNodes = sectors.map((label, i) =>
        node(1, i, label, colors[i], top + (base-top)*(i+.5)/4, all.filter(k => routes[k][0] === i)));
      const aliases = routes.map(([s, name], i) =>
        node(2, i, name, colors[s], top + slot*(i+.5), [i]));
      const outcomes = small ? [] : groups.map((label, i) =>
        node(3, i, label, ["#39e6c2", "#aa8bff", "#8ea7c7"][i],
             top + (base-top)*(i+.5)/3, all.filter(k => routes[k][2] === i)));
      function band(a,b,rows,tint) {
        const [x0,x1] = [a.x+a.width/2-1,b.x-b.width/2+1];
        const offset = (n,scale) => {
          const step = scale/n.rows.length;
          return [n.y - scale/2 + n.rows.indexOf(rows[0])*step, rows.length*step*.94];
        };
        const [y0,size0] = offset(a,a === market ? a.width*.89 : a.height*.84);
        const [y1,size1] = offset(b,b.height*.84);
        const bend = (x1-x0)*.51;
        const path = p => `M${x0},${y0+p*size0} C${x0+bend},${y0+p*size0} ${x1-bend},${y1+p*size1} ${x1},${y1+p*size1}`;
        const shape = path(0) + ` L${x1},${y1+size1} C${x1-bend},${y1+size1} ${x0+bend},${y0+size0} ${x0},${y0+size0} Z`;
        const gradient = id+"g"+links.length;
        const count = a === market ? 3 : 2;
        links.push({rows, svg:`<g class="route">
          <linearGradient id="${gradient}">
            <stop stop-color="${a.color}" stop-opacity=".76"/>
            <stop offset=".45" stop-color="${tint}" stop-opacity=".32"/>
            <stop offset="1" stop-color="${b.color}" stop-opacity=".79"/>
          </linearGradient>
          <path d="${shape}" fill="url(#${gradient})" stroke="${tint}" stroke-width=".6" stroke-opacity=".66"/>
          ${[.12,.31,.56,.83].map(p=>`<path d="${path(p)}" fill="none" stroke="${tint}" stroke-opacity=".46" stroke-width=".8"/>`).join("")}
          ${Array.from({length:count},(_,j)=>`<g opacity=".95">
            <circle r="4" fill="${tint}" opacity=".36"/><circle r="1.55" fill="#efffff"/>
            <animateMotion path="${path(.26+j*.24)}" dur="${3+(links.length%5)*.45}s" begin="-${(links.length*1.35+j*1.23)%4}s" repeatCount="indefinite"/>
          </g>`).join("")}
        </g>`});
      }
      sectorNodes.forEach(n=> band(market,n,n.rows,n.color));
      aliases.forEach((n,i) => {
        const [s,,g] = routes[i];
        band(sectorNodes[s],n,[i],n.color);
        if (!small) band(n,outcomes[g],[i],n.color);
      });
      function glyph(n) {
        const {c,width:width,height:ht,label,color,y,key} = n;
        const r = width/2;
        const tag = c === 1 && !narrow && ht >= 35;
        return `<g class="node" tabindex="0" role="button" aria-label="${label}, ${n.rows.length} synthetic associations" data-key="${key}" transform="translate(${n.x} ${y})">
          ${c === 0 ? `
            <circle r="${r+6}" stroke="${color}" stroke-opacity=".38" fill="#151a31"/>
            <circle r="${r+3}" stroke="${color}" stroke-dasharray="1 5" fill="none"/>
            <circle class="surface" r="${r}" stroke="${color}" fill="url(#${id}core)"/>
            <path d="M-11 -5 L-6 -10 L-2 -7 L3 -14 L7 -11 L11 -16" fill="none" stroke="#d6d3ff" stroke-width="1.8"/>
            <text y="11" font-size="${narrow?10:14}" font-weight="750">${label}</text>
          ` : `
            <rect class="surface" x="${-r}" y="${-ht/2}" width="${width}" height="${ht}" rx="6" fill="#131c2b" stroke="${color}" stroke-opacity=".57"/>
            <rect x="${-r}" y="${-ht/2+4}" width="3" height="${ht-8}" rx="1.5" fill="${color}"/>
            <text y="${tag?-2:4}" fill="${c===2?color:ink}" font-size="${narrow?10.5:c===2?11:12}" font-weight="650">${label}</text>
            ${tag?`<text y="12" font-size="10" fill="${color}">${n.rows.length} ${n.rows.length===1?'alias':'aliases'}</text>`:""}
          `}
        </g>`;
      }
      el.innerHTML = `
        <style>
          #${id} .node {cursor:pointer;outline:none}
          #${id} .node:focus-visible .surface, #${id} .node:hover .surface, #${id} [aria-pressed=true] .surface {stroke:white;stroke-opacity:1;stroke-width:2}
          @media(prefers-reduced-motion:no-preference){#${id} .route, #${id} .node {transition:opacity .2s}}
        </style>
        <svg id="${id}" role="group" aria-label="Synthetic relationships, not capital flows. Select a node to isolate its links." width="100%" height="100%" style="display:block" viewBox="0 0 ${w} ${h}" text-anchor="middle" fill="${ink}" font-family="inherit">
          <defs>
            <radialGradient id="${id}core" cx=".35" cy=".25" r=".8">
              <stop stop-color="#6267d0"/><stop offset="1" stop-color="#181d47"/>
            </radialGradient>
            <pattern id="${id}dots" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r=".65" fill="#8495b1" opacity=".23"/></pattern>
          </defs>
          <rect width="100%" height="${base}" fill="url(#${id}dots)"/>
          ${["MARKET","SECTOR","ALIAS","GROUP"].slice(0,small?3:4).map((s,i)=>`<text x="${x[i]}" y="18" font-size="${narrow?9:10}" letter-spacing="1.2" fill="#a2afc4">${s}</text>`).join("")}
          ${links.map(l=>l.svg).join("")}
          ${nodes.map(glyph).join("")}
        </svg>
        <div style="position:absolute;bottom:0;left:0;right:0;height:40px;display:flex;align-items:center;justify-content:space-between;padding:0 ${pad}px;gap:5px;border-top:1px solid #263140;color:#b6c3d9;font-size:${narrow?10:12}px">
          <span aria-live="polite"></span>
          <button type="button" style="font:inherit;background:transparent;border:1px solid #394961;border-radius:6px;color:#cbd6e6;padding:6px 9px;white-space:nowrap;cursor:pointer"></button>
        </div>`;
      const svg = el.querySelector("svg");
      const btn = el.querySelector("button");
      const detail = el.querySelector("span");
      const marks = svg.querySelectorAll(".node");
      const paths = svg.querySelectorAll(".route");
      function motion() {
        if (paused) svg.pauseAnimations(); else svg.unpauseAnimations();
        btn.textContent = paused ? "▶ Play" : "Ⅱ Pause";
        btn.setAttribute("aria-label", (paused?"Play":"Pause")+" ribbon animation");
      }
      motion();
      btn.onclick = () => { paused = !paused; motion(); };
      function highlight(key) {
        const n = nodes.find(a=>a.key===key);
        const opacity = a => !n || a.rows.some(i=>n.rows.includes(i)) ? "1" : ".23";
        marks.forEach((m,i)=>{
          m.setAttribute("aria-pressed", String(nodes[i].key === chosen));
          m.style.opacity = opacity(nodes[i]);
        });
        paths.forEach((m,i)=> m.style.opacity = opacity(links[i]));
        if (!n) detail.textContent = narrow ? "Synthetic · Tap a node to explore" : "Synthetic associations only · Select a node to isolate its links";
        else if (n.c===2) detail.textContent = [sectors[routes[n.i][0]],n.label,groups[routes[n.i][2]]].join("  ·  ");
        else detail.textContent = n.label+"  ·  "+(n===market?"7 synthetic aliases":n.rows.map(i=>routes[i][1]).join(", "));
      }
      if (!nodes.some(n=>n.key===chosen)) chosen = "";
      highlight(chosen);
      marks.forEach((m,i)=>{
        const key = nodes[i].key;
        m.onclick = () => { chosen = chosen===key?"":key; highlight(chosen); };
        m.onkeydown = e => {
          if (e.key === "Escape") {chosen = ""; highlight(chosen);}
          if (["Enter"," "].includes(e.key)) {e.preventDefault(); m.onclick();}
        };
        m.onpointerenter = e => {if (e.pointerType==="mouse" && !chosen) highlight(key);};
        m.onpointerleave = () => highlight(chosen);
      });
    }
    const observer = new ResizeObserver(() => {
      if (!el.isConnected) observer.disconnect(); else paint();
    });
    el.stopFlow = () => observer.disconnect();
    observer.observe(el);
    paint();
  };
})();
