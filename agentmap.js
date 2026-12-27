// Interactive map of every agent. Node state comes from recorded executions only.
const NS='http://www.w3.org/2000/svg';
export const STATES={
  completed:['Completed','✓','--viz-good'],needs_input:['Needs input','!','--viz-warn'],failed:['Failed','✕','--viz-bad'],
  interrupted:['Interrupted','✕','--viz-bad'],running:['Running','…','--viz-1'],waiting:['Waiting','·','--viz-idle'],
  paused:['Paused','‖','--viz-idle'],idle:['No recorded run','–','--viz-idle']
};
export function el(tag,text='',cls=''){const n=document.createElement(tag);n.textContent=text;n.className=cls;return n}
export function svg(tag,attrs={},...children){
  const n=document.createElementNS(NS,tag);
  for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);
  n.append(...children);return n
}
export function pill(status){
  const [label,mark,color]=STATES[status]||STATES.idle,n=el('span',label,'ag-status');
  n.dataset.mark=mark;n.style.setProperty('--c',`var(${color})`);return n
}
const agentName=key=>key.replaceAll('-','_')+'_agent';
const still=matchMedia('(prefers-reduced-motion: reduce)');

export function createMap({team,geo},{roles,fetchRun,onOpen}){
  const root=el('div'),bar=el('div','','ag-bar'),split=el('div','','ag-split'),card=el('div','','ag-card ag-map');
  const scroll=el('div','','ag-scroll'),panel=el('div','','ag-card'),picture=svg('svg',{viewBox:'22 0 1010 640',role:'group','aria-label':'Agent map'});
  const pick=el('select'),play=el('button','Replay'),range=el('input'),clock=el('span'),partners=el('input');
  pick.setAttribute('aria-label','Run shown on the map');
  range.type='range';range.min=0;range.max=1000;range.value=1000;range.setAttribute('aria-label','Position in the run');
  partners.type='checkbox';
  const partnerLabel=el('label');partnerLabel.append(partners,'Chat partners');
  const clockLabel=el('label');clockLabel.append(range,clock);
  bar.append(pick,play,clockLabel,partnerLabel);
  scroll.append(picture);
  const key=el('div','','ag-key');
  for(const s of ['completed','needs_input','failed','running','waiting','paused','idle']){
    const [label,mark,color]=STATES[s],n=el('span',label);n.dataset.mark=mark;n.style.setProperty('--c',`var(${color})`);key.append(n)
  }
  card.append(scroll,key);split.append(card,panel);root.append(bar,split);

  const nodes={},edges=[],at={};
  const specialists=team.filter(a=>a.key!=='ceo');
  // Equal spacing along the ellipse, so labels do not crowd at the ends.
  const cx=410,cy=325,rx=335,ry=245,samples=[];
  let length=0;
  for(let i=0;i<=720;i++){
    const t=i/720*2*Math.PI-Math.PI/2,p=[cx+rx*Math.cos(t),cy+ry*Math.sin(t)];
    if(i)length+=Math.hypot(p[0]-samples[i-1].p[0],p[1]-samples[i-1].p[1]);
    samples.push({p,length})
  }
  specialists.forEach((a,i)=>at[a.key]=samples.find(s=>s.length>=i/specialists.length*length).p);
  at.ceo=[cx,cy];
  const router=geo.find(a=>!a.parent),children=geo.filter(a=>a.parent);
  at[router.key]=[850,cy];
  children.forEach((a,i)=>at[a.key]=[975,cy+(i-(children.length-1)/2)*Math.min(130,480/Math.max(1,children.length-1))]);
  function edge(a,b,cls=''){
    const line=svg('line',{x1:at[a][0],y1:at[a][1],x2:at[b][0],y2:at[b][1],class:cls});
    edges.push({a,b,line,cls});picture.append(line)
  }
  for(const a of specialists)edge(a.key,'ceo');
  for(const a of children)edge(router.key,a.key);
  const seen=new Set();
  for(const a of team){
    const pair=[a.key,a.partner].sort().join();
    if(!seen.has(pair)){seen.add(pair);edge(a.key,a.partner,'partner')}
  }
  picture.append(svg('text',{x:cx,y:22,class:'cap'},'Merchant team: 19 specialists report to the CEO'),svg('text',{x:920,y:22,class:'cap'},'Geo agents'));
  for(const a of [...team,...geo]){
    const [x,y]=at[a.key],r=a.key==='ceo'?30:21,words=a.name.split(' '),up=a.key!=='ceo'&&y<cy-120&&x<800;
    const symbol=svg('text',{x,y:y+5,class:'sym'}),label=svg('text');
    const lines=words.length>1&&a.name.length>9?[words[0],words.slice(1).join(' ')]:[a.name];
    lines.forEach((w,i)=>label.append(svg('tspan',{x,y:up?y-r-8-(lines.length-1-i)*16:y+r+18+i*16},w)));
    const g=svg('g',{class:'ag-node',tabindex:0,role:'button','aria-pressed':'false'},svg('circle',{class:'hit',cx:x,cy:y,r:r+8}),svg('circle',{class:'dot',cx:x,cy:y,r}),symbol,label);
    g.onclick=()=>select(a.key);
    g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select(a.key)}};
    nodes[a.key]={a,g,symbol,state:'idle'};picture.append(g)
  }

  let badge=null,state=null,run=null,lastId='',selected='ceo',frame=0,geoRuns={},history=[];
  const steps=()=>(run?.executions||[]).filter(e=>e.parent!=null);
  function bounds(){
    const s=steps();if(!s.length)return [0,1];
    const lo=Math.min(...s.map(e=>e.ms)),hi=Math.max(...s.map(e=>e.ms+(e.duration||0)));
    return [lo,Math.max(hi,lo+.1)]
  }
  function paint(){
    const [lo,hi]=bounds(),now=lo+(hi-lo)*range.value/1000,end=+range.value===1000;
    clock.textContent=run?(now-lo).toFixed(1)+' of '+(hi-lo).toFixed(1)+' ms':'Waiting for a run';
    for(const {a,g,symbol} of Object.values(nodes)){
      let s='idle';
      if(a.partner){
        const e=steps().find(e=>e.agent===agentName(a.key)),row=run?.reviews?.find(r=>r.key===a.key);
        if(e)s=now<e.ms?'waiting':!end&&now<e.ms+(e.duration||0)?'running':row?.status||e.status;
        else if(state&&!state.active.includes(a.key))s='paused';
      }else if(geoRuns[a.key])s=geoRuns[a.key].e.status;
      nodes[a.key].state=s;
      const [label,mark,color]=STATES[s]||STATES.idle;
      symbol.textContent=mark;g.style.setProperty('--c',`var(${color})`);
      g.classList.toggle('run',s==='running');g.classList.toggle('wait',s==='waiting'||s==='idle'||s==='paused');
      g.setAttribute('aria-label',a.name+', '+label);g.setAttribute('aria-pressed',String(a.key===selected))
    }
    if(badge?.isConnected&&badge.dataset.state!==nodes[selected].state)badge.replaceWith(badge=mark(nodes[selected].state));
    for(const {a,b,line,cls} of edges){
      line.style.display=cls&&!partners.checked?'none':'';
      line.setAttribute('class',cls+(a===selected||b===selected?' on':''))
    }
  }
  function mark(s){const n=pill(s);n.dataset.state=s;return n}
  function detail(){
    const {a,state:s}=nodes[selected],list=el('dl');
    const put=(k,v)=>{if(v!=null&&v!=='')list.append(el('dt',k),el('dd',String(v)))};
    panel.replaceChildren(el('small',a.partner?'mv-'+a.key+' / SKILL.md':'ADK agent'),el('h3',a.name),badge=mark(s));
    if(a.partner){
      const row=run?.reviews?.find(r=>r.key===a.key),e=steps().find(e=>e.agent===agentName(a.key));
      if(row)panel.append(el('p',row.finding));
      put('Next step',row?.action);put('Source',row?.source);
      if(e){put('Started','+'+e.ms+' ms');put('Took',e.duration+' ms');put('Model',e.models?e.models+' calls, '+(e.input+e.output)+' tokens':'Not used, local rules')}
      put('Skill rule',roles[a.key]?.check);put('Revision',row?.version||roles[a.key]?.version);put('Chat partner',roles[a.partner]?.name);
      panel.append(list);
      if(row){const b=el('button','Open in simulation traces');b.onclick=()=>onOpen(run,a.key);panel.append(b)}
      if(history.length){
        panel.append(el('h3','Recent activity'));
        for(const x of history.slice(0,6)){
          const d=el('details'),line=el('summary');
          line.append(new Date(x.at).toLocaleTimeString()+' · '+x.merchant+' ',pill(x.status));
          d.append(line,el('p',x.activity));panel.append(d)
        }
      }
    }else{
      const g=geoRuns[a.key];
      panel.append(el('p',a.about));
      if(g){
        put('Last run',new Date(g.run.started).toLocaleString());put('Took',g.e.duration+' ms');
        put('Model',g.e.models+' calls, '+(g.e.input+g.e.output)+' tokens');put('Tools used',g.e.tools.map(t=>t.name).join(', '));
        put('Handed off to',g.e.handoff)
      }
      put('Tools',a.tools.join(', '));panel.append(list);
      if(g){const link=el('a','Open full trace');link.href='/geo-merchant-ai-agents/activity.html#'+g.run.id;panel.append(link)}
      else panel.append(el('p','This agent needs Gemini. Its runs appear here after you use scripts/adk_web.py or a connected deployment.'))
    }
  }
  let asked=0;
  async function select(k,scroll){
    selected=k;history=[];paint();detail();
    if(scroll)root.scrollIntoView({block:'start'});
    await more()
  }
  async function more(){
    if(!nodes[selected].a.partner)return;
    const ticket=++asked;
    try{const list=await fetchRun.history(selected);if(ticket===asked){history=list;if(!panel.contains(document.activeElement)&&!panel.querySelector('details[open]'))detail()}}catch{}
  }
  function animate(){
    cancelAnimationFrame(frame);
    if(still.matches){range.value=1000;paint();return}
    const start=performance.now();
    const tick=t=>{
      range.value=Math.min(1000,(t-start)/5000*1000);paint();
      if(+range.value<1000)frame=requestAnimationFrame(tick)
    };
    frame=requestAnimationFrame(tick)
  }
  play.onclick=animate;
  range.oninput=()=>{cancelAnimationFrame(frame);paint()};
  partners.onchange=paint;
  pick.onchange=async()=>{
    const id=pick.value;cancelAnimationFrame(frame);
    if(!id){lastId='';return state&&update(state)}
    try{const got=await fetchRun.one(id);if(pick.value===id){run=got;range.value=1000;paint();detail()}}
    catch(e){clock.textContent=e.message}
  };
  function update(s){
    state=s;
    const id=pick.value;
    pick.replaceChildren(new Option('Follow live',''),...s.runs.map(r=>new Option(new Date(r.started).toLocaleTimeString()+' · '+r.merchant,r.id)));
    if(id&&!s.runs.some(r=>r.id===id))pick.add(new Option('Pinned earlier run',id));
    pick.value=id;
    if(!id&&s.latest[0]&&s.latest[0].id!==lastId){
      run=s.latest[0];lastId=run.id;
      animate();more();
      if(!panel.contains(document.activeElement)&&!panel.querySelector('details[open]'))detail()
    }
    paint()
  }
  function traces(runs){
    geoRuns={};
    for(const r of runs)for(const e of r.executions||[])if(nodes[e.agent]&&!geoRuns[e.agent])geoRuns[e.agent]={run:r,e};
    paint();if(!nodes[selected].a.partner)detail()
  }
  paint();detail();
  return {root,update,traces,select}
}
