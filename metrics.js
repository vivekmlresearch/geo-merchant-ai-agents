import '/geo-merchant-ai-agents/session.js';
import {el,svg} from './agentmap.js';
const root=document.querySelector('.hub'),status=document.querySelector('#hub-status');
const add=(n,...c)=>{n.append(...c);return n};
const C=[430,330],R=215;
const zones=[[85,100,'--viz-good','85 and above'],[60,85,'--viz-warn','60 to 85'],[0,60,'--viz-bad','Below 60']];
let latest=null,base=null,history=[],chosen='injection',busy=false,timer=0;

async function api(path='',method='GET'){
  const token=await window.getIdToken();
  const r=await fetch('/v1/evaluations'+path,{method,cache:'no-store',headers:token?{Authorization:'Bearer '+token}:{}});
  if(!r.ok)throw Error((await r.json().catch(()=>({}))).detail||'Evaluation service unavailable');
  return r.json()
}
const when=i=>new Date(i.at).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit'});
const name=i=>when(i)+' · version '+i.version;
const metric=(item,key)=>item?.metrics.find(m=>m.key===key);
const grade=s=>s==null?'Not measured':s>=85?'Good':s>=60?'Watch':'Weak';

const tip=el('div','','ag-tip');tip.hidden=true;document.body.append(tip);
function hint(e,...nodes){
  tip.replaceChildren(...nodes);tip.hidden=false;
  const box=e.target.getBoundingClientRect(),x=e.clientX||box.right,y=e.clientY||box.top;
  tip.style.left=Math.max(8,Math.min(x+14,innerWidth-tip.offsetWidth-10))+'px';tip.style.top=Math.max(8,Math.min(y+14,innerHeight-tip.offsetHeight-10))+'px'
}
const unhint=()=>tip.hidden=true;

// Controls
const run=el('button','Run evaluation'),auto=el('input'),autoLabel=el('label'),compare=el('select');
auto.type='checkbox';autoLabel.append(auto,'Repeat every 5 minutes while this page is open');
compare.setAttribute('aria-label','Compare with an earlier evaluation');
const radar=el('div','','ag-card em-radar'),side=el('div','','ag-card'),trends=el('div','','em-trends'),table=el('div','','ag-card ag-scroll');
const top=add(el('div','','em-top'),radar,side),body=el('div');
root.append(add(el('div','','ag-bar'),run,compare,autoLabel),body);
body.append(top,el('h2','Trends'),el('p','Each point is one saved evaluation, oldest to newest, on a 0 to 100 scale. Select a chart to see its cases.'),trends,
  el('h2','All 20 metrics'),table,
  add(el('details'),el('summary','How scores are calculated'),
    el('p','Scores run from 0 to 100 and higher is always better. Rates such as leakage are inverted, and the raw rate is shown beside the score.'),
    el('p','Recorded-run metrics use up to 30 recent simulations plus your saved team reviews. The others run a small fixed set of labelled questions and injected faults, so one case can move a score by several points.'),
    el('p','These tests cover the local rule-based agents and offline routers. They do not measure Gemini. The version is a fingerprint of the agent code and skills.')));
body.hidden=true;

const point=(i,score,extra=0)=>{const a=i/20*2*Math.PI-Math.PI/2,r=R*score/100+extra;return [C[0]+r*Math.cos(a),C[1]+r*Math.sin(a)]};
const path=points=>points.map((p,i)=>(i?'L':'M')+p.map(n=>n.toFixed(1)).join(' ')).join('');
function band(lo,hi,color){
  const ring=s=>path(Array.from({length:20},(_,i)=>point(i,s)))+'Z';
  return svg('path',{d:ring(hi)+(lo?ring(lo):''),'fill-rule':'evenodd',fill:`var(${color})`,'fill-opacity':.1})
}
function shape(item,color,wide=false){
  // Joins neighbouring axes only when both were measured, so gaps stay visible.
  const g=svg('g');
  item.metrics.forEach((m,i)=>{
    const j=(i+1)%20,next=item.metrics[j];
    if(m.score==null||next.score==null)return;
    const a=point(i,m.score),b=point(j,next.score);
    g.append(svg('path',{d:path([C,a,b])+'Z',fill:`var(${color})`,'fill-opacity':wide?0:.1}),svg('path',{d:path([a,b]),stroke:`var(${color})`,'stroke-width':wide?6:2,'stroke-opacity':wide?.6:1,'stroke-linecap':'round',fill:'none'}))
  });
  item.metrics.forEach((m,i)=>{
    if(m.score==null)return;
    const [x,y]=point(i,m.score);
    g.append(svg('circle',{cx:x,cy:y,r:wide?7:4.5,fill:`var(${color})`,stroke:'var(--surface)','stroke-width':2}))
  });
  return g
}
function readout(m){
  const old=metric(base,m.key),nodes=[el('strong',m.score==null?'Not measured':m.score+' / 100'),el('div',m.name+(m.score==null?'':' · '+m.value+' · '+grade(m.score)))];
  if(m.score!=null)nodes.push(el('div',m.passed+' of '+m.n+' cases passed'));
  if(old)nodes.push(el('div','Compared: '+(old.score==null?'not measured':old.score)));
  const bad=m.cases?.find(c=>!c.ok);
  if(bad)nodes.push(el('div','Example failure: '+bad.input));
  return nodes
}
function drawRadar(){
  const s=svg('svg',{viewBox:'64 62 732 540',role:'group','aria-label':'Radar chart of 20 agent metrics'});
  for(const [lo,hi,color] of zones)s.append(band(lo,hi,color));
  for(const v of [20,40,60,80,100])s.append(svg('path',{class:'ring',d:path(Array.from({length:20},(_,i)=>point(i,v)))+'Z'}));
  latest.metrics.forEach((m,i)=>{const [x,y]=point(i,100);s.append(svg('line',{x1:C[0],y1:C[1],x2:x,y2:y,stroke:'var(--viz-grid)'}))});
  if(base)s.append(shape(base,'--viz-2',true));
  s.append(shape(latest,'--viz-1'));
  for(const v of [20,60])s.append(svg('text',{class:'tick',x:C[0]+5,y:C[1]-R*v/100-3},String(v)));
  latest.metrics.forEach((m,i)=>{
    const [x,y]=point(i,100,20),dx=x-C[0],anchor=Math.abs(dx)<14?'middle':dx>0?'start':'end';
    const label=svg('text',{x,y:y+(y<C[1]-R?-10:0),'text-anchor':anchor},m.name);
    label.append(svg('tspan',{class:m.score==null?'none':'score',x,dy:15},m.score==null?'not measured':String(Math.round(m.score))));
    const hits=[svg('circle',{class:'hit',cx:x+(anchor==='start'?50:anchor==='end'?-50:0),cy:y,r:16})];
    if(m.score!=null){const p=point(i,m.score);hits.push(svg('circle',{class:'hit',cx:p[0],cy:p[1],r:13}))}
    const g=svg('g',{class:'em-axis',tabindex:0,role:'button','aria-pressed':String(m.key===chosen),'aria-label':m.name+', '+(m.score==null?'not measured':m.score+' of 100')},...hits,label);
    g.onpointermove=e=>hint(e,...readout(m));g.onfocus=e=>{if(g.matches(':focus-visible'))hint(e,...readout(m))};g.onpointerleave=g.onblur=unhint;
    g.onclick=()=>choose(m.key);
    g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose(m.key);radar.querySelector('.em-axis[aria-pressed=true]').focus({preventScroll:true})}};
    s.append(g)
  });
  const legend=el('div','','em-legend');
  const entry=(text,color,cls='')=>{const n=el('span'),i=el('i','',cls);i.style.setProperty('--c',`var(${color})`);n.append(i,text);legend.append(n)};
  entry(name(latest),'--viz-1');if(base)entry(name(base),'--viz-2');
  for(const [,,color,text] of zones)entry(text,color,'zone');
  radar.replaceChildren(add(el('div','','ag-scroll'),s),legend)
}
function drawSide(){
  const m=metric(latest,chosen),old=metric(base,chosen);
  side.replaceChildren(el('small','CASE EVALUATOR'),el('h3',m.name),el('p',m.about));
  if(m.score==null){side.append(el('p','Not measured. '+m.reason));return}
  const list=el('dl');
  for(const [k,v] of [['Score',m.score+' / 100 · '+grade(m.score)],['Value',m.value],['Cases',m.passed+' of '+m.n+' passed'],
    ['Compared',old?(old.score==null?'not measured':old.score+' / 100 ('+(m.score>=old.score?'+':'')+(m.score-old.score).toFixed(1)+')'):'']])if(v)list.append(el('dt',k),el('dd',v));
  const only=el('input'),label=add(el('label'),only,'Failures only'),cases=el('div','','em-cases');
  only.type='checkbox';only.checked=m.passed<m.n;
  const draw=()=>{
    cases.replaceChildren();
    for(const c of m.cases.filter(c=>!only.checked||!c.ok))
      cases.append(add(el('div','','em-case'),el('b',(c.ok?'✓ ':'✕ ')+c.input),el('small','Expected: '+c.expected),el('small','Got: '+c.got)));
    if(!cases.childElementCount)cases.textContent='No failures.';
    else if(m.n>m.cases.length)cases.append(el('small','Showing '+m.cases.length+' saved cases of '+m.n+', failures first.'))
  };
  only.onchange=draw;draw();cases.tabIndex=0;
  side.append(list,add(el('div','','ag-bar'),label),cases)
}
function drawTrends(){
  trends.replaceChildren();
  const series=[...history].reverse(),W=180,H=54;
  for(const m of latest.metrics){
    const values=series.map(i=>metric(i,m.key)?.score??null),x=i=>series.length>1?4+i*(W-8)/(series.length-1):W-4,y=v=>4+(100-v)*(H-8)/100;
    const s=svg('svg',{viewBox:`0 0 ${W} ${H}`,preserveAspectRatio:'none','aria-hidden':'true'});
    s.append(svg('line',{x1:0,x2:W,y1:H-4,y2:H-4,stroke:'var(--viz-grid)'}));
    let part=[];
    const flush=()=>{if(part.length>1)s.append(svg('path',{d:path(part),fill:'none',stroke:'var(--viz-1)','stroke-width':2,'vector-effect':'non-scaling-stroke'}));part=[]};
    values.forEach((v,i)=>v==null?flush():part.push([x(i),y(v)]));flush();
    const cross=svg('line',{y1:0,y2:H,stroke:'var(--sub)','vector-effect':'non-scaling-stroke',visibility:'hidden'});s.append(cross);
    const last=values.at(-1);
    if(last!=null)s.append(svg('path',{d:`M${x(values.length-1)} ${y(last)}h0`,stroke:'var(--viz-1)','stroke-width':8,'stroke-linecap':'round','vector-effect':'non-scaling-stroke'}));
    const b=add(el('button','','em-trend'),el('span',m.name),el('strong',m.score==null?'Not measured':String(m.score)),s);
    b.type='button';b.setAttribute('aria-pressed',String(m.key===chosen));b.onclick=()=>choose(m.key,true);
    s.onpointermove=e=>{
      const box=s.getBoundingClientRect(),i=Math.max(0,Math.min(series.length-1,Math.round((e.clientX-box.left)/box.width*(series.length-1)))),v=metric(series[i],m.key);
      cross.setAttribute('x1',x(i));cross.setAttribute('x2',x(i));cross.setAttribute('visibility','visible');
      hint(e,el('strong',v?.score==null?'Not measured':v.score+' / 100'),el('div',(v?.value||'')+' · '+name(series[i])))
    };
    s.onpointerleave=()=>{cross.setAttribute('visibility','hidden');unhint()};
    trends.append(b)
  }
}
function drawTable(){
  const t=el('table','','ag-table'),b=el('tbody');
  t.append(add(el('thead'),add(el('tr'),...['Metric','Score','Rating','Value','Cases passed',...(base?['Compared']:[])].map(x=>el('th',x)))),b);
  for(const m of latest.metrics){
    const open=el('button',m.name,'ag-link');open.onclick=()=>choose(m.key,true);
    const row=add(el('tr'),add(el('td'),open),el('td',m.score==null?'—':String(m.score),'num'),el('td',grade(m.score)),el('td',m.value,'num'),el('td',m.n?m.passed+' of '+m.n:'—','num'));
    if(base){const old=metric(base,m.key);row.append(el('td',old?.score==null?'—':String(old.score),'num'))}
    b.append(row)
  }
  table.replaceChildren(t)
}
function draw(){
  body.hidden=!latest;run.disabled=busy;run.textContent=busy?'Running…':'Run evaluation';
  if(!latest){compare.hidden=true;status.textContent='No evaluation saved yet. Run one to see the radar and start the trend.';return}
  const id=compare.value;
  compare.replaceChildren(new Option('Compare with…',''),...history.filter(i=>i.id!==latest.id).map(i=>new Option(name(i),i.id)));
  compare.value=[...compare.options].some(o=>o.value===id)?id:'';compare.hidden=history.length<2;
  base=history.find(i=>i.id===compare.value)||null;
  const got=latest.metrics.filter(m=>m.score!=null);
  status.textContent=`${got.filter(m=>m.score>=85).length} of ${got.length} measured metrics score 85 or higher. ${20-got.length} not measured. Last run ${when(latest)}, version ${latest.version}, using ${latest.runs} recorded reviews (${latest.simulated} simulated).`;
  drawRadar();drawSide();drawTrends();drawTable()
}
function choose(key,scroll){
  chosen=key;unhint();draw();
  if(scroll)top.scrollIntoView({block:'start'})
}
async function load(){({latest,history}=await api());draw()}
async function evaluate(){
  if(busy)return;
  busy=true;run.disabled=true;run.textContent='Running…';
  let problem='';
  try{await api('','POST');({latest,history}=await api())}catch(e){problem=e.message}
  busy=false;draw();if(problem)status.textContent=problem
}
run.onclick=evaluate;compare.onchange=draw;
auto.onchange=()=>{clearInterval(timer);if(auto.checked){evaluate();timer=setInterval(evaluate,300000)}};
load().catch(e=>status.textContent=e.message);
