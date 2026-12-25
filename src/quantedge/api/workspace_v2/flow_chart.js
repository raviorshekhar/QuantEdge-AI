// Adapted from prototypes/v2/flow.js. Only the geometry and motion are local.
// Each eligible synthetic member occupies one slot at the root.
(() => {
  'use strict';
  const palette = new Map([['Banking','#39e6c2'],['Technology','#aa8bff'],['Energy','#52afff'],['Auto','#ffb75d']]);
  const directions = {Up:'#39e6c2',Flat:'#aebed8',Down:'#ff8190'};
  let serial = 0;

  function add(parent, tag, attrs, label) {
    const el = document.createElementNS('http://www.w3.org/2000/svg',tag);
    for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,value);
    if (label != null) el.textContent = label;
    parent.append(el);
    return el;
  }

  window.flowChart = (element, data, onSelect) => {
    const id = 'flow-'+(++serial)+'-';
    const sectors = data.sectors;
    // A contiguous run for each sector keeps its ribbon anchored to its own members.
    const members = sectors.flatMap(s => data.members.filter(m =>
      m.sector===s.name && Object.hasOwn(directions,m.direction)));
    let paused = matchMedia('(prefers-reduced-motion: reduce)').matches;
    let chosen = '', previous = '', svg, marks = [], tooltip;
    const matches = (key,m) => !key || key==='member:'+m.name ||
      key==='sector:'+m.sector || key==='direction:'+m.direction;

    function highlight(preview) {
      for (const mark of marks) {
        const active = mark.key===chosen;
        mark.group.setAttribute('opacity',mark.rows.some(m=>matches(preview ?? chosen,m))?1:.21);
        if (!mark.surface) continue;
        mark.group.setAttribute('aria-pressed',String(active));
        mark.surface.setAttribute('stroke',active || mark.key===preview?'white':mark.color);
        mark.surface.setAttribute('stroke-width',active || mark.key===preview?2:1);
      }
    }
    function select(key) {
      chosen=key;
      tooltip?.remove();
      highlight();
    }
    function pause(value) {
      paused=value;
      if (!svg) return;
      if (paused) svg.pauseAnimations();
      else svg.unpauseAnimations();
    }

    function paint() {
      const w=element.clientWidth, h=element.clientHeight;
      if (!w || !h || previous===w+'/'+h) return;
      previous=w+'/'+h;
      const small=w<620, narrow=w<420;
      const pad=narrow?8:16, top=30, span=h-top-8, slot=span/members.length;
      const x=[pad+(narrow?26:44), w*(small ? .48 : .331), small?w-pad-34:w*.635, w-pad-48];
      const widths=[narrow?44:76,narrow?78:w<760?92:112,small?66:84,96];
      const ink='#dfe8f7';
      const columns=['DEMO','SECTOR','DAILY %','LAST DAY'];
      const center=(index,count)=>top+span*(index+.5)/count;
      marks=[];
      svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
      const canvas=add(svg,'g',{'text-anchor':'middle',fill:ink});
      svg.setAttribute('width','100%');
      svg.setAttribute('height','100%');
      svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
      svg.setAttribute('role','group');
      svg.setAttribute('aria-label','Synthetic price relationships. Choose a node to inspect its members. Particles are decorative.');
      const defs=add(svg,'defs',{});
      const core=add(defs,'radialGradient',{id:id+'core',cx:'.35',cy:'.25',r:'.8'});
      add(core,'stop',{'stop-color':'#6267d0'});
      add(core,'stop',{offset:1,'stop-color':'#181d47'});
      const dots=add(defs,'pattern',{id:id+'dots',width:18,height:18,patternUnits:'userSpaceOnUse'});
      add(dots,'circle',{cx:2,cy:2,r:.65,fill:'#8495b1',opacity:.23});
      add(canvas,'rect',{width:w,height:h,fill:`url(#${id}dots)`});
      columns.slice(0,small?3:4).forEach((label,i)=>add(canvas,'text',{
        x:x[i],y:18,'font-size':narrow?9:10,'letter-spacing':1.2,fill:'#a2afc4'
      },label));

      function node(c,key,label,color,y,rows,description,tag) {
        const height=Math.min(c===2?32:54,slot*(c===2 ? .71 : 1.1));
        return {c,key,label,color,y,rows,description,tag,x:x[c],width:widths[c],height};
      }
      const root=node(0,'','DEMO','#949aff',center(0,1),members,'Show all synthetic members');
      const groups=sectors.map((s,i)=>node(1,'sector:'+s.name,s.name,palette.get(s.name) ?? '#aebed8',
        center(i,sectors.length),members.filter(m=>m.sector===s.name),
        s.up+' above prior close · '+s.eligible+' eligible',s.up+' / '+s.eligible+' up'));
      const aliases=members.map((m,i)=>node(2,'member:'+m.name,m.name,
        groups.find(s=>s.label===m.sector).color,center(i,members.length),[m],
        m.sector+' · '+m.direction+' · Momentum '+(m.momentum==null?'—':m.momentum+'%'),(m.direction==='Up'?'+':'')+m.daily+'%'));
      const ends=small?[]:Object.keys(directions).map((d,i)=>{
        const rows=members.filter(m=>m.direction===d);
        return node(3,'direction:'+d,d,directions[d],center(i,3),rows,
          rows.length+' vs prior close',rows.length===1?'1 member':rows.length+' members');
      });

      function band(a,b,rows,tint) {
        if (!rows.length) return;
        const x0=a.x+a.width/2-1, x1=b.x-b.width/2+1, bend=(x1-x0)*.51;
        const bounds=n=>{
          const scale=n===root?n.width*.89:n.height*.84;
          const step=scale/n.rows.length;
          return [n.y-scale/2+n.rows.indexOf(rows[0])*step,rows.length*step*.94];
        };
        const [y0,s0]=bounds(a), [y1,s1]=bounds(b);
        const path=p=>`M${x0},${y0+p*s0} C${x0+bend},${y0+p*s0} ${x1-bend},${y1+p*s1} ${x1},${y1+p*s1}`;
        const shape=path(0)+` L${x1},${y1+s1} C${x1-bend},${y1+s1} ${x0+bend},${y0+s0} ${x0},${y0+s0} Z`;
        const index=marks.length;
        const gradient=add(defs,'linearGradient',{id:id+index});
        for (const [offset,color,opacity] of [[0,a.color,.76],[.45,tint,.32],[1,b.color,.79]])
          add(gradient,'stop',{offset,'stop-color':color,'stop-opacity':opacity});
        const group=add(canvas,'g',{class:'route','aria-hidden':'true','pointer-events':'none'});
        marks.push({rows,group});
        add(group,'path',{d:shape,fill:`url(#${id+index})`,stroke:tint,'stroke-width':.6,'stroke-opacity':.66});
        for (const p of [.12,.31,.56,.83])
          add(group,'path',{d:path(p),fill:'none',stroke:tint,'stroke-opacity':.46,'stroke-width':.8});
        for(let j=0;j<(a===root?3:2);j++){
          const particle=add(group,'g',{opacity:.95});
          add(particle,'circle',{r:4,fill:tint,opacity:.36});
          add(particle,'circle',{r:1.55,fill:'#efffff'});
          add(particle,'animateMotion',{path:path(.26+j*.24),dur:3+(index%5)*.45+'s',
            begin:-(index*1.35+j*1.23)%4+'s',repeatCount:'indefinite'});
        }
      }
      groups.forEach(n=>band(root,n,n.rows,n.color));
      aliases.forEach(n=>{
        const [m]=n.rows;
        band(groups.find(s=>s.label===m.sector),n,n.rows,n.color);
        if (!small) band(n,ends.find(d=>d.label===m.direction),n.rows,n.color);
      });

      function preview(n) {
        tooltip?.remove();
        highlight(n.key);
        const width=Math.min(w-8,260);
        const left=Math.max(4,Math.min(n.x-width/2,w-width-4));
        const gap=(n===root?n.width:n.height)/2+8;
        const y=n.y+gap+47>h?n.y-gap-46:n.y+gap;
        tooltip=add(canvas,'g',{role:'tooltip','pointer-events':'none',transform:`translate(${left} ${y})`});
        add(tooltip,'rect',{width,height:44,rx:7,fill:'#0a1120',stroke:n.color});
        add(tooltip,'text',{x:width/2,y:16,'font-size':12,fill:n.color,'font-weight':650},n.label);
        add(tooltip,'text',{x:width/2,y:32,'font-size':11},n.description);
      }
      function glyph(n) {
        const {key,c,width,height,label,color}=n, r=width/2;
        const group=add(canvas,'g',{class:'node','data-key':key,role:'button',tabindex:0,cursor:'pointer',
          'aria-label':label+' · '+n.description,transform:`translate(${n.x} ${n.y})`});
        const surface=c===0?add(group,'circle',{r,fill:`url(#${id}core)`}):
          add(group,'rect',{x:-r,y:-height/2,width,height,rx:6,fill:'#131c2b'});
        if (c===0) {
          add(group,'circle',{r:r+4,stroke:color,'stroke-dasharray':'1 4',fill:'none'});
          add(group,'path',{d:'M-11 -5 L-6 -10 L-2 -7 L3 -14 L7 -11 L11 -16',fill:'none',stroke:'#d6d3ff','stroke-width':1.8});
        } else {
          add(group,'rect',{x:-r,y:-height/2+4,width:3,height:height-8,rx:1.5,fill:color});
        }
        const tag=n.tag && height>=30;
        add(group,'text',{y:c===0?11:tag?-3:4,fill:c===2?color:ink,
          'font-size':narrow?10.5:c===2?11:12,'font-weight':650},label);
        if (tag) add(group,'text',{y:c===2?10:13,fill:c===2?directions[n.rows[0].direction]:color,'font-size':10},n.tag);
        marks.push({...n,group,surface});
        const choose=value=>{select(value);onSelect(value);};
        group.onclick=()=>choose(chosen===key?'':key);
        group.onkeydown=e=>{
          if(e.key==='Escape') choose('');
          if(e.key==='Enter'||e.key===' '){
            e.preventDefault();
            if(!e.repeat) group.onclick();
          }
        };
        group.onfocus=()=>preview(n);
        group.onpointerenter=e=>{if(e.pointerType==='mouse')preview(n);};
        group.onpointerleave=group.onblur=()=>{tooltip?.remove();highlight();};
      }
      [root,...groups,...aliases,...ends].forEach(glyph);
      element.replaceChildren(svg);
      pause(paused);
      highlight();
    }
    const observer=new ResizeObserver(paint);
    observer.observe(element);
    paint();
    return {select,pause,destroy(){
      observer.disconnect();
      svg?.remove();
      svg=tooltip=null;
      marks=[];
    }};
  };
})();
