import {session} from '/geo-merchant-ai-agents/session.js';

const $ = id => document.getElementById(id);
const el = (tag, text='', cls='') => {
  const node=document.createElement(tag); node.className=cls; node.textContent=text; return node;
};
const add=(node,...items)=>{node.append(...items);return node};
function button(label,job,cls=''){
  const b=el('button',label,cls);b.type='button';b.onclick=job;return b;
}
const time = r => new Date(r.started).toLocaleString();
const techIds = r => new Set((r?.steps||[]).flatMap(s=>s.tech||[]));
const title = s => ({'needs_input':'Needs input',completed:'Completed',failed:'Failed',running:'Running',interrupted:'Interrupted'}[s]||s);
export const connections={
  1:'ADK runs the local specialist team.',2:'Execute invokes 20 specialists. Normal questions use selected specialists.',
  3:'Each specialist loads an individual SKILL.md.',6:'Managed sessions require Agent Engine configuration.',
  7:'Optional user message memory requires explicit configuration.',8:'Agent-to-agent requests are traced on the separate A2A endpoint.',
  15:'Gemini summaries require a configured connected model.',17:'Voice needs the connected service.',
  19:'Tool dispatch exists in the connected ADK agent.',20:'Structured responses are used for supported image tasks.',
  22:'Optional local Ollama model.',23:'Set demand deviation in the decision lab.',24:'CPU research module only.',
  27:'JIT compilation in the JAX uncertainty calculation.',28:'Research kernel only.',30:'Optional daily forecast with local checkpoint.',
  31:'Budget and inventory solver for saved scenarios.',32:'ADK evaluation configuration is separate from live runs.',
  34:'Full team order and coverage check.',36:'Regression tests run outside the portal.',
  39:'Simulation tests three demand levels against saved assumptions.',42:'Full team checks outputs and failure status.',
  46:'Optional screening in the connected agent.',47:'Optional trace export in the connected deployment.',
  48:'Optional logging export in the connected deployment.'
};
const onPage=!!$('mv-page');
const shell=onPage?$('mv-page'):el('dialog','','mv-modal');
if(!onPage)document.body.append(shell);
const tabs=['Team','Agents','Timeline','Skills','Technology','Performance','History'];
let requestVersion=0;
let active='Team',catalog=[],runs=[],selected=null,chosen='',busy=false,filter='',category='',mode='',roles={};
const launch=$('mv-execute');
launch.parentElement.onclick=e=>{if(e.target!==launch)launch.click()};
const main=el('div','','mv-panel');
const body=el('div','','mv-body');
const status=el('p','','mv-msg');status.setAttribute('role','status');
const heading=el('div','','mv-heading');
const intro=add(el('div'),el('h1','AI traceability'),el('p','Execute runs 20 local checks on saved workspace data and the latest comparison. Each run uses one daily plan. No publishing or payments.'));
heading.append(intro);
if(!onPage)heading.append(button('Close',()=>shell.close()));
const bar=el('div','','mv-tabs');
for(const tab of tabs)bar.append(button(tab,()=>switchTo(tab)));
const meta=el('div','','mv-meta');
main.append(heading,meta,status,bar,body);
shell.append(main);
const panelLink=el('a','Open full trace ↗');panelLink.href='/geo-merchant-ai-agents/activity.html';
if(!onPage)heading.insertBefore(panelLink,heading.lastChild);
shell.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
function switchTo(tab){
  active=tab;filter='';category='';mode='';
  render();
}
function render(){
  for(const b of bar.children)b.setAttribute('aria-pressed',String(active===b.textContent));
  meta.replaceChildren();
  if(selected){
    const r=selected;
    const id=el('code','Run '+r.id);
    meta.append(el('span',title(r.status),'mv-pill '+r.status),id,el('span',time(r)),el('span',r.duration+' ms'));
    if(!busy){
      meta.append(button('Export JSON',()=>download(r)));
      panelLink.href='/geo-merchant-ai-agents/activity.html#'+r.id;panelLink.hidden=false;
    }
  }
  body.replaceChildren();
  if(active==='Skills'){
    const filter=el('input'),graph=el('div','','skill-graph');
    filter.placeholder='Find an agent or skill';
    filter.setAttribute('aria-label',filter.placeholder);
    function draw(){
      graph.replaceChildren();
      for(const [key,r] of Object.entries(roles)){
        if(!(key+' '+r.check+' '+r.partner).toLowerCase().includes(filter.value.trim().toLowerCase()))continue;
        const row=selected?.reviews?.find(x=>x.key===key);
        const card=el('section');
        card.append(el('small','mv-'+key+'/SKILL.md'),el('h2',r.name+' \u2192 '+roles[r.partner]?.name),el('p',r.check),el('code','Current revision '+r.version));
        if(row)card.append(el('p','Run revision '+(row.version||'unrecorded')+' / '+row.duration+' ms'),button('Inspect result',()=>{chosen=key;switchTo('Team')}));
        graph.append(card);
      }
      if(!graph.childElementCount)graph.textContent=Object.keys(roles).length?'No matching skills.':'Skill directory unavailable.';
    }
    body.append(el('p','Arrows show configured chat partners. Execute runs independent checks and hands the results to the CEO. All local checks are read-only.'),filter,graph);
    filter.oninput=draw;draw();return;
  }
  if(active==='Technology')return technology();
  if(active==='History')return historyTable();
  if(active==='Performance')return performanceView();
  if(!selected){body.append(el('p',busy?'Preparing 20 specialist checks...':'No saved runs yet. Select Execute to start a team review.'));return}
  if(active==='Agents')return agentsView();
  if(active==='Timeline')return timeline();
  team();
}
function download(r){
  const a=el('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
  a.download='merchant-ai-'+r.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500);
}
const emblems = {
  governance:'M12 2 21 6v5q0 7-9 11-9-4-9-11V6Z M8 12l3 3 5-6',
  storefront:'M4 11v10h16V11 M2 9l2-6h16l2 6q-2 5-5 1-2 4-5 0-3 4-5 0-3 4-5-1 M9 21v-6h6v6',
  location:'M12 22S4 14 4 9a8 8 0 1 1 16 0c0 5-8 13-8 13Z M15 9a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  'digital-commerce':'M4 8h16l1 13H3Z M8 10V6a4 4 0 1 1 8 0v4 M9 15l2 2 4-4',
  demand:'M3 21v-6m6 6V12m6 9v-5m6 5V9 M2 10l7-6 5 5 7-7m-5 0h5v5',
  inventory:'M12 2 22 7v10l-10 5-10-5V7Z M2 7l10 5 10-5 M12 12v10 M7 4.5l10 5v4',
  logistics:'M2 17V5h12v12H8m6-9h4l4 5v4h-2m-6 0h2 M8 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M20 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  'supply-chain':'M9 2h6v6H9Z M2 16h6v6H2Z M16 16h6v6h-6Z M12 8v4M5 16v-4h14v4',
  competitor:'M21 11a9 9 0 1 1-8-8 M17 12a5 5 0 1 1-5-5 M12 12l7-7m-2 2V4l3-2v3h3l-3 2Z',
  pricing:'M3 3h9l10 10-9 9L3 12Z M9 8a1 1 0 1 1-2 0 1 1 0 1 1 2 0 M11 15l4-4',
  negotiation:'M2 4h15v11H8l-5 4v-4H2Z M7 8h6M7 11h4 M20 9h2v10h-2v3l-4-3h-5',
  cfo:'M2 8l10-6 10 6H2Z M5 11v6m5-6v6m4-6v6m5-6v6 M3 20h18',
  simulation:'M8 2h8 M10 2v7L3 20q0 2 2 2h14q2 0 2-2L14 9V2 M7 15q3-2 5 0t5 0 M10 18h.1',
  risk:'M12 3 1.5 21h21Z M12 9v5m0 3v.4',
  optimization:'M3 6h5m4 0h9M3 12h11m4 0h3M3 18h3m4 0h11 M8 4h4v4H8Z M14 10h4v4h-4Z M6 16h4v4H6Z',
  customer:'M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M2 21v-2a7 5 0 0 1 14 0v2 M17 4q5 3 0 7m1 4q4 1 4 6',
  marketing:'M3 9h5l12-6v16L8 14H3Z M8 9v5l2 7H6l-2-7 M22 10v3',
  research:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l7 7 M7 11l2-2 2 2 2-3',
  evaluation:'M8 4H4v18h16V4h-4 M8 2h8v5H8Z M8 13l3 3 5-6',
  ceo:'M2 6l5 5 5-8 5 8 5-5-3 11H5Z M6 21h12'
};
function avatar(key){
  const ns='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  svg.dataset.role=key;
  const hue=[247,173,214,327,262,206,165,253,336,156,29,219,272,14,182,324,26,198,154,246][Object.keys(emblems).indexOf(key)]??245;
  svg.style.setProperty('--hue',hue);
  path.setAttribute('d',emblems[key]||emblems.ceo);
  svg.append(path);
  return svg;
}
function metrics(items){
  const row=el('div','','mv-numbers');
  for(const [label,value] of items)row.append(add(el('div'),el('small',label),el('strong',value)));
  body.append(row);
}
function team(){
  const r=selected, rows=r.reviews||[];
  if(!rows.length&&!busy){
    body.append(el('h2',r.kind),el('p',r.agents.join(' · ')||'System task'),button('Inspect timeline',()=>switchTo('Timeline')));
    return;
  }
  const order=r.order||rows.map(x=>x.key);
  const count=state=>rows.filter(x=>x.status===state).length;
  metrics([['Executed',rows.length+' / 20'],['Completed',count('completed')],['Needs input',count('needs_input')],['Failed',count('failed')]]);
  if(count('needs_input'))body.append(el('p','These agents ran and identified missing evidence. Select a card to see what to add before running again.'));
  const layout=el('div','','mv-layout'),grid=el('div','','mv-grid'),detail=el('section','','mv-detail');
  for(const [i,key] of order.entries()){
    const row=rows.find(x=>x.key===key);
    const b=button('',()=>{chosen=key;render();if(innerWidth<720)body.querySelector('.mv-detail').scrollIntoView({block:'nearest'})},'mv-person');
    b.disabled=!row||busy;b.setAttribute('aria-pressed',String(chosen===key));
    b.append(avatar(key),el('b',row?.agent||roles[key]?.name||key),el('small',row?title(row.status):key==='ceo'?'Waiting for team':'Working',row?.status||''));
    grid.append(b);
  }
  const x=rows.find(x=>x.key===chosen)||rows.at(-1);
  if(x){
    detail.append(el('small',x.skill+'/SKILL.md'),el('h2',x.agent+' Agent'),el('span',title(x.status)+' · '+x.duration+' ms','mv-pill '+x.status));
    for(const [k,v] of [['Evidence',x.source],['Finding',x.finding],['Next step',x.action],['Skill check',x.check]]){
      if(v)detail.append(el('h3',k),el('p',v));
    }
    const link=el('a','Open relevant tool →');link.href=x.link;detail.append(link);
    const policy=el('details');
    policy.append(el('summary','Decision path & safeguards'),el('p','Workspace snapshot \u2192 '+x.skill+' \u2192 '+x.status.replace('_',' ')),el('p','ADK local rules. No model confidence score. Read-only access excludes publication and payments.'));
    if(roles[x.key])policy.append(el('p','Chat partner / '+roles[x.key].partner));
    detail.append(policy);
  } else detail.append(el('p','Waiting for the first specialist…'));
  body.append(add(layout,grid,detail));
}
const home=r=>r.reviews?.length?'Team':r.executions?.length?'Agents':'Timeline';
const agentName=name=>name.replace(/_agent$/,'').replaceAll('_',' ');
function agentsView(){
  const rows=selected.executions||[];
  if(!rows.length){
    body.append(el('p',busy?'Agent records appear when the run finishes.':'No agent records in this run. It used no ADK agent, or it was saved before agent tracking was added.'));
  }else{
    const total=Math.max(selected.duration,1),sum=(list,key)=>list.reduce((t,r)=>t+r[key],0);
    metrics([['Agent runs',rows.length],['Model calls',sum(rows,'models')],['Tokens in / out',sum(rows,'input')+' / '+sum(rows,'output')],['Tool calls',rows.reduce((t,r)=>t+r.tools.length,0)]]);
    const list=el('div','','mv-list');
    const draw=(parent,depth)=>{
      for(const r of rows.filter(x=>x.parent===parent)){
        const row=el('div','','mv-agent'),who=el('div'),what=el('div'),track=el('div','','mv-track'),fill=el('i');
        who.style.paddingLeft=Math.min(depth,4)*18+'px';
        who.append(el('strong',(depth?'\u21b3 ':'')+agentName(r.agent)),el('small','+'+r.ms+' ms \u00b7 '+r.duration+' ms'));
        const left=Math.min(r.ms/total*100,99);
        fill.style.left=left+'%';fill.style.width=Math.min(Math.max(r.duration/total*100,1),100-left)+'%';
        track.setAttribute('aria-hidden','true');track.append(fill);
        what.append(track,el('small',[r.models?r.models+(r.models===1?' model call, ':' model calls, ')+r.input+' / '+r.output+' tokens':'No model call',
          ...r.tools.map(t=>t.name+' '+t.ms+' ms'+(t.status==='failed'?' (failed)':'')),
          r.handoff?'Handed off to '+agentName(r.handoff):'',r.error||''].filter(Boolean).join(' \u00b7 ')));
        row.append(who,what,el('span',title(r.status),'mv-pill '+r.status));
        list.append(row);draw(r.id,depth+1);
      }
    };
    draw(null,0);body.append(list);
  }
  const groups=new Map();
  for(const r of runs.flatMap(r=>r.executions||[]))groups.set(r.agent,[...(groups.get(r.agent)||[]),r]);
  if(!groups.size)return;
  body.append(el('h2','Across recent runs'));
  const all=el('div','','mv-list');
  for(const [name,g] of [...groups].sort((a,b)=>b[1].length-a[1].length)){
    const bad=g.filter(r=>r.status!=='completed').length,tokens=g.reduce((t,r)=>t+r.input+r.output,0);
    all.append(add(el('div','','mv-event'),el('strong',agentName(name)),el('span',g.length+(g.length===1?' run':' runs')),
      el('span',(g.reduce((t,r)=>t+r.duration,0)/g.length).toFixed(1)+' ms avg \u00b7 '+bad+' failed or interrupted \u00b7 '+tokens+' tokens')));
  }
  body.append(all);
}
function timeline(){
  const r=selected;body.append(el('h2',r.kind));
  if(r.proposal)body.append(button('Related decisions · '+r.proposal.slice(0,8),()=>{active='History';filter=r.proposal;render()}));
  const list=el('div','','mv-list');
  for(const s of r.steps){
    const row=el('div','','mv-event');
    row.append(el('code','+'+s.ms+' ms'),el('strong',s.type),el('span',s.label+(s.skill?' · '+s.skill+'/SKILL.md':'')+
      (s.elapsed!=null?' · '+s.elapsed+' ms':'')+(s.input!=null?' · '+s.input+' input / '+s.output+' output tokens':'')+
      (s.tech?.length?' · '+s.tech.map(id=>catalog.find(t=>t.id===id)?.name||'#'+id).join(', '):'')));
    list.append(row);
  }
  body.append(list);
  if(r.truncated)body.append(el('p','Only the first 100 events were recorded.'));
}
function controls(placeholder,groups,states,draw){
  const fields=el('div','','mv-filters'),search=el('input');
  search.placeholder=placeholder;search.value=filter;search.setAttribute('aria-label',placeholder);
  search.oninput=()=>{filter=search.value;draw()};fields.append(search);
  for(const [label,items,value,fn] of [['All categories',groups,category,x=>category=x],['All statuses',states,mode,x=>mode=x]]){
    if(!items.length)continue;
    const select=el('select');select.setAttribute('aria-label',label);select.add(new Option(label,''));
    for(const item of items)select.add(new Option(item,item));
    select.value=value;select.onchange=()=>{fn(select.value);draw()};fields.append(select);
  }
  body.append(fields);
}
function technology(){
  const used=techIds(selected);
  const seen=new Set(runs.flatMap(r=>[...techIds(r)]));
  const table=el('div','','mv-list');
  const groups=[...new Set(catalog.map(t=>t.category))];
  metrics([['Listed',catalog.length],['Categories',groups.length],['In this run',used.size],['Seen in history',seen.size]]);
  body.append(el('p','Source markers from your file: ✓ listed as implemented, ◐ partial, ○ unmarked. Runtime labels require recorded execution. “Unobserved” includes services without instrumentation.'));
  function draw(){
    table.replaceChildren();
    for(const t of catalog){
      const observed=used.has(t.id)?'This run':seen.has(t.id)?'Other runs':'Unobserved';
      if(category&&category!==t.category||mode&&mode!==observed||!JSON.stringify(t).toLowerCase().includes(filter.toLowerCase()))continue;
      const item=el('details'),summary=el('summary');
      summary.append(el('span',t.id+'. '+t.name+'  '+t.original),el('small',observed,'mv-pill '+(used.has(t.id)?'completed':'')));
      item.append(summary,el('small',t.category),el('p',t.use),
        el('p',connections[t.id]||'Catalog entry only. This portal has no active connector for this service.'));
      const evidence=(selected?.steps||[]).filter(s=>s.tech?.includes(t.id));
      if(evidence.length)item.append(el('p','Recorded steps ? '+evidence.map(s=>s.label).join(', ')));
      const matches=runs.filter(r=>techIds(r).has(t.id));
      if(matches.length)item.append(button('See last recorded use',()=>selectRun(matches[0],'Timeline')));
      table.append(item)
    }
    if(!table.childElementCount)table.textContent='No matching technology.';
  }
  controls('Search 58 technologies',groups,['This run','Other runs','Unobserved'],draw);body.append(table);draw();
}
function selectRun(r,tab){
  selected=r;chosen=r.reviews?.at(-1)?.key||'';
  if(onPage)history.replaceState(null,'','#'+r.id);
  status.textContent='';switchTo(tab||home(r));
}
function historyTable(){
  const list=el('div','','mv-list');
  function draw(){
    list.replaceChildren();
    for(const r of runs){
      if(mode&&title(r.status)!==mode||!JSON.stringify(r).toLowerCase().includes(filter.toLowerCase()))continue;
      const b=button('',()=>selectRun(r),'mv-history');
      b.append(add(el('div'),el('strong',r.kind),el('small',time(r)+' · '+r.id)),el('span',r.agents.length+' agents · '+r.duration+' ms'),el('span',title(r.status),'mv-pill '+r.status));
      list.append(b);
    }
    if(!list.childElementCount)list.textContent='No matching runs.';
  }
  controls('Search by run, skill, agent or target',[],['Completed','Failed'],draw);
  body.append(button('Refresh history',()=>load().catch(failure)),el('span',' / '),button('Export filtered runs',()=>download({id:'history',runs:runs.filter(r=>(!mode||title(r.status)===mode)&&JSON.stringify(r).toLowerCase().includes(filter.toLowerCase()))})),list);draw()
}
function performanceView(){
  const durations=runs.map(r=>r.duration).sort((a,b)=>a-b);
  const p95=durations[Math.ceil(.95*durations.length)-1];
  const failures=runs.filter(r=>r.status==='failed');
  metrics([['Recorded runs',runs.length],['Failed runs',failures.length],['P95 latency',p95==null?'—':p95+' ms'],['Agents seen',new Set(runs.flatMap(r=>r.agents)).size]]);
  body.append(el('p','Latest 50 runs. Per-agent timings below cover full-team reviews only. Missing inputs are counted separately from errors.'));
  const all=runs.flatMap(r=>r.reviews||[]);
  if(runs.length){
    const slowest=[...runs].sort((a,b)=>b.duration-a.duration)[0];
    const n=runs.filter(r=>r.duration<=2000&&r.status==='completed').length;
    const banner=el('div','','mv-list');
    banner.append(el('p',n+' of '+runs.length+' recorded runs completed within 2 seconds. This is a local target.'),
      button('Inspect slowest run ? '+slowest.kind+' ? '+slowest.duration+' ms',()=>selectRun(slowest,'Timeline')));
    if(failures.length)banner.append(el('br'),button('Open latest failure',()=>selectRun(failures[0],'Timeline')));
    body.append(banner)
  }
  const list=el('div','','mv-list');
  for(const name of [...new Set(all.map(x=>x.agent))].sort()){
    const group=all.filter(x=>x.agent===name),avg=group.reduce((t,x)=>t+x.duration,0)/group.length;
    list.append(add(el('div','','mv-event'),el('strong',name),el('span',group.length+' runs'),el('span',avg.toFixed(2)+' ms avg · '+group.filter(x=>x.status==='needs_input').length+' missing inputs · '+group.filter(x=>x.status==='failed').length+' errors')))
  }
  body.append(list);
}
async function api(path,method='GET'){
  const token=await window.getIdToken();
  const res=await fetch('/v1/'+path,{method,cache:'no-store',headers:token?{Authorization:'Bearer '+token}:{}});
  if(!res.ok)throw Error((await res.json()).detail||'Request failed');return res;
}
async function load(){
  const version=++requestVersion;
  if(!catalog.length)catalog=await fetch('/geo-merchant-ai-agents/technologies.json').then(r=>r.json());
  const list=await api('traces').then(r=>r.json());
  if(version!==requestVersion||busy)return;
  runs=list;
  const requested=location.hash.slice(1);
  selected=runs.find(r=>r.id===requested)||runs[0]||null;
  if(/^[a-f0-9]{32}$/.test(requested)&&selected?.id!==requested){
    selected=null;active='History';status.textContent='Requested run unavailable in the latest 50. Showing recent history.';
  }
  chosen=new URLSearchParams(location.search).get('role')||selected?.reviews?.at(-1)?.key||'';
  if(location.hash==='#technology')active='Technology';
  else if(location.hash==='#history')active='History';
  else if(selected&&active==='Team')active=home(selected);
  render();
}
function failure(e){status.textContent=e.message||'Unable to load the review.';if(catalog.length)render()}
async function execute(){
  if(busy)return;
  requestVersion++;
  busy=true;bar.querySelectorAll("button").forEach(b=>b.disabled=true);launch.disabled=true;launch.textContent='Running…';
  if(!onPage){shell.showModal();shell.scrollTop=0;panelLink.hidden=true;}
  heading.querySelectorAll('button').forEach(b=>b.disabled=true);
  status.textContent='Reading saved workspace…';selected=null;chosen='';switchTo('Team');
  try{
    if(!catalog.length)catalog=await fetch('/geo-merchant-ai-agents/technologies.json').then(r=>r.json());
    if(!onPage)runs=await api('traces').then(r=>r.json());
    const res=await api('execute','POST');
    const stream=res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer='',finished=false;
    while(true){
      const {value,done}=await stream.read();if(done)break;
      buffer+=value;
      const lines=buffer.split('\n');buffer=lines.pop();
      for(const line of lines){
        if(!line.trim())continue;
        const event=JSON.parse(line);
        if(event.type==='start')selected={id:event.id,started:new Date().toISOString(),status:'running',reviews:[],order:event.order,steps:[],agents:[],duration:0};
        if(event.type==='result'){
          selected.reviews.push(event.row);
          status.textContent=selected.reviews.length+' of 20 · '+event.row.agent+' finished';
        }
        if(event.type==='finish'){
          selected=event.run;finished=true;chosen=selected.reviews?.at(-1)?.key||'';
          if(onPage)history.replaceState(null,'','#'+selected.id);
          runs=[selected,...runs.filter(x=>x.id!==selected.id)].slice(0,50);
          status.textContent=selected.status==='failed'?'Review incomplete. Inspect the timeline.':'Review complete. Select any specialist to inspect its work.';
        }
      }
      if(selected)render();
    }
    if(!finished)throw Error('Run interrupted. Check recorded activity.');
    window.dispatchEvent(new Event('mv-finished'));
  }catch(e){if(selected?.status==='running')selected.status='failed';failure(e)}
  finally{
    busy=false;bar.querySelectorAll("button").forEach(b=>b.disabled=false);launch.disabled=false;launch.textContent='Execute';
    heading.querySelectorAll('button').forEach(b=>b.disabled=false);
    render()
  }
}
launch.onclick=execute;
{
  fetch('/v1/specialists').then(r=>r.json()).then(data=>{roles=data;if(active==="Skills")render()}).catch(()=>{});
  if(onPage)load().catch(failure);
}
