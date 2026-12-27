import {connections} from './operations.js';
import {createMap,pill} from './agentmap.js';
const root=document.querySelector('.hub'), status=document.querySelector('#hub-status');
function node(tag,text='',cls=''){
  const n=document.createElement(tag); n.textContent=text; n.className=cls; return n;
}
function add(parent,...children){parent.append(...children);return parent}
function btn(label,fn){
  const n=node('button',label);n.onclick=fn;return n
}
async function get(url,method='GET'){
  const resp=await fetch(url,{cache:'no-store',method,headers:{'X-MV-Control':'local'}});
  if(!resp.ok)throw Error(resp.status===403?'Continuous scenarios are available only on the local server. Start scripts/local.py.':resp.status===404?'This run expired. Choose a more recent run.':'Service unavailable. Retrying on the next refresh.');
  return resp.json()
}
const grid=()=>node('div','','hub-grid');
const card=(heading,tag,body)=>add(node('article'),node('small',tag),node('h3',heading),node('p',body));
function about(roles,tech){
  status.textContent='How a review works • Local analysis is read-only. Technology entries describe capabilities. Open AI traceability to verify which tools a run actually used.';
  const search=node('input');search.type='search';search.placeholder='Search tools, use cases or agents';search.setAttribute('aria-label',search.placeholder);
  const results=node('div');
  add(root,add(grid(),
    card('Evidence','01 / Inputs','FastAPI validates requests. SQLite stores local merchant records. Cloud deployments can use Firestore and Firebase identity to separate workspaces.'),
    card('Parallel checks','02 / Decisions','ADK dispatches independent checks on one snapshot. Python rules and numerical tools compute results. The CEO reviews gaps and picks a priority. Chat uses topic matching and partners.'),
    card('Accountability','03 / Results','Each result records its source, skill, finding and action. Missing facts need input. Exceptions count as failures. Simulations use separate, temporary history.')),
    node('h2','Service and agent directory'),search,results);
  function filter(){
    results.replaceChildren();
    function group(name,cards){
      const matches=cards.filter(c=>c.textContent.toLowerCase().includes(search.value.trim().toLowerCase()));
      if(matches.length)add(results,node('h2',name+' · '+matches.length),add(grid(),...matches))
    }
    group('Specialists',Object.entries(roles).map(([key,r])=>card(r.name,'mv-'+key+' / SKILL.md',r.check+' Chat partner • '+roles[r.partner].name)));
    group('Portal services',[
      card('FastAPI & Uvicorn','Web server','Serve portal requests, stream Execute results and schedule the local scenario loop while the server runs.'),
      card('SQLite & Firestore','Storage','Keep saved daily records and trace history across requests. Local mode uses SQLite. Firestore requires a configured database.'),
      card('Google Maps & Earth','External links','Inspect a city and its surroundings in a browser. Opening a link sends the location to Google.'),
      card('Google Places','Optional online lookup','Find comparable businesses for two areas. Requires a separate server key. Counts represent search matches.'),
      card('Firebase Authentication','Connected deployments','Verify identity before loading merchant-specific records. Local mode is a single trusted workspace.'),
      card('Weekday average','Local forecasting','Estimate the next week from at least 14 consecutive sales days. The local simulator always uses this baseline.')]);
    for(const cat of new Set(tech.map(t=>t.category)))group(cat,tech.filter(t=>t.category===cat).map(t=>card(t.name,connections[t.id]?'Implementation notes':'Reference only',t.use+'. '+(connections[t.id]||'No connector is enabled in this portal.'))));
    if(!results.childElementCount)results.textContent='No matches. Try “demand” or “trace”.'
  }
  search.oninput=filter;filter()
}
function live(roles,agents){
  const metrics=grid(),stores=grid(),team=grid(),detail=node('article'),history=node('select'),message=node('p');
  history.setAttribute('aria-label','Simulation history');
  const controls={},api='/v1/simulation';
  let latest=[],lock=false,selected=null,merchant='',timer;
  const map=createMap(agents,{roles,
    fetchRun:{one:id=>get(api+'?run='+id),history:async key=>(await get(api+'?limit=6&agent='+key)).actions},
    onOpen:(run,key)=>{selected=key;merchant=run.merchant;if([...history.options].some(o=>o.value===run.id))history.value=run.id;show(run);(detail.querySelector('details[open]')||history).scrollIntoView({block:'center'})}});
  const logBar=node('div','','ag-bar'),logBox=node('div','','ag-card ag-scroll ag-log'),logTable=node('table','','ag-table'),logBody=node('tbody');
  const who=node('select'),what=node('select'),hold=btn('Pause display',()=>{held=!held;hold.textContent=held?'Resume display':'Pause display';if(!held)refresh()});
  let held=false,known=null;
  who.append(new Option('All agents',''),...agents.team.map(a=>new Option(a.name,a.key)));who.setAttribute('aria-label','Filter by agent');
  what.append(new Option('All statuses',''),new Option('Completed','completed'),new Option('Needs input','needs_input'),new Option('Failed','failed'),new Option('Interrupted','interrupted'));what.setAttribute('aria-label','Filter by status');
  const filters=()=>'agent='+who.value+'&status='+what.value;
  who.onchange=what.onchange=async()=>{known=null;try{drawLog((await get(api+'?'+filters())).actions)}catch(e){status.textContent=e.message}};
  logBar.append(who,what,hold,btn('Export log',async()=>{
    try{
      const {actions}=await get(api+'?limit=600&'+filters()),a=node('a');
      a.href=URL.createObjectURL(new Blob([JSON.stringify(actions,null,2)],{type:'application/json'}));
      a.download='agent-actions.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
    }catch(e){status.textContent=e.message}
  }));
  logTable.append(add(node('thead'),add(node('tr'),...['Time','Agent','Activity','Status','Took','Scenario'].map(t=>node('th',t)))),logBody);
  logBox.append(logTable);logBox.tabIndex=0;logBox.setAttribute('role','region');logBox.setAttribute('aria-label','Recent agent actions');
  function drawLog(actions){
    logBody.replaceChildren();
    for(const x of actions){
      const name=btn(x.agent,()=>map.select(x.key,true));name.className='ag-link';name.title='Show on the map';
      const text=add(node('td',x.activity),node('small',[x.next&&'Next: '+x.next,x.source&&'Source: '+x.source].filter(Boolean).join(' · ')));
      const row=add(node('tr','',known&&!known.has(x.id)?'new':''),node('td',new Date(x.at).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',second:'2-digit',fractionalSecondDigits:3}),'nowrap'),
        add(node('td'),name),text,add(node('td'),pill(x.status)),node('td',x.duration+' ms','num'),node('td',x.merchant+' / '+x.scenario));
      logBody.append(row)
    }
    if(!actions.length){const cell=node('td','No matching actions yet. New ones arrive about every 15 seconds.');cell.colSpan=6;logBody.append(add(node('tr'),cell))}
    known=new Set(actions.map(x=>x.id))
  }
  async function traces(){
    try{const token=await window.getIdToken();const r=await fetch('/v1/traces',{cache:'no-store',headers:token?{Authorization:'Bearer '+token}:{}});if(r.ok)map.traces(await r.json())}catch{}
    setTimeout(traces,30000)
  }
  add(root,node('p','Simulated customers and merchants only. New scenarios every 15 seconds while the local server runs. Controls apply to future cycles until restart. Execute always reviews your saved workspace.'),
    metrics,node('h2','Merchant scenarios'),stores,
    node('h2','Agent map'),node('p','Follow live replays each new cycle in slow motion. Select an agent to see what it did. Drag the slider to step through a run.'),map.root,
    node('h2','Recent agent actions'),node('p','The 20 latest actions across all simulated merchants, newest first. Pausing the display does not stop the agents.'),logBar,logBox,
    node('h2','Agent controls'),add(node('div','','hub-actions'),btn('Start all',()=>refresh('all','start')),btn('Stop all',()=>refresh('all','stop'))),team,
    node('h2','Simulation traces'),node('p','Follow a merchant or inspect one of the last 30 runs. All amounts use scenario currency units.'),history,message,detail);
  const scheduleStatus=node('p'),schedule=btn('Start hourly reviews',async()=>{
    schedule.disabled=true;
    try{
      await get('/v1/schedule/'+schedule.dataset.action,'POST');
      await refresh()
    }catch(e){scheduleStatus.textContent=e.message}
    finally{schedule.disabled=false}
  });
  const schedulePanel=add(node('article'),node('small','SAVED WORKSPACE'),node('h3','Hourly team review'),
    node('p','Runs all 20 agents now and every hour until stopped or the server restarts. Uses one daily plan per review. See AI traceability for results. Simulation controls only affect the scenarios below.'),
    scheduleStatus,schedule);
  schedulePanel.hidden=true;
  metrics.before(schedulePanel,node('h2','Simulation activity'));
  function show(run){
    if(!run)return;
    detail.replaceChildren(node('small',run.id+' · '+new Date(run.started).toLocaleString()+' · '+run.duration+' ms'),
      node('h2',run.merchant+' / '+run.scenario+' · '+run.status));
    const customers=add(node('details'),node('summary','Customer sessions · '+run.customers.length));
    for(const c of run.customers)customers.append(node('div',c.id+' · '+c.intent));
    detail.append(customers);
    for(const r of run.reviews||[]){
      const d=add(node('details'),node('summary',r.agent+' · '+r.status.replace('_',' ')+' · '+r.duration+' ms'),
        node('small',r.source+' / '+r.skill),node('p',r.finding),node('b','Next step'),node('p',r.action),node('p',r.check||'Skill unavailable'));
      d.open=!!selected && selected===r.key;detail.append(d)
    }
    const steps=add(node('details'),node('summary','Execution timeline'));
    for(const s of run.steps)steps.append(node('div',s.ms+' ms · '+s.type+' · '+s.label));
    detail.append(steps)
  }
  history.onchange=async()=>{
    const id=history.value;message.textContent='';selected=null;
    try{const run=id?await get(api+'?run='+id):latest.find(r=>r.merchant===merchant)||latest[0];if(history.value===id)show(run)}
    catch(e){message.textContent=e.message}
  };
  function render(s){
    schedulePanel.hidden=false;
    schedule.dataset.action=s.scheduled?'stop':'start';
    schedule.textContent=s.scheduled?'Stop hourly reviews':'Start hourly reviews';
    scheduleStatus.textContent=s.scheduleStatus;
    status.textContent=(s.busy?'Running':s.active.length?'Monitoring':'Paused')+' · Cycle '+s.cycle+' · '+s.active.length+' agents enabled · '+s.errors+' interrupted runs';
    metrics.replaceChildren(...[['Customer sessions',s.sessions],['Agent results',s.checks],['Failed checks in latest runs',s.latest.flatMap(r=>r.reviews||[]).filter(r=>r.status==='failed').length]].map(([label,n])=>card(n.toLocaleString(),label,'')));
    latest=s.latest;map.update(s);if(!held)drawLog(s.actions);
    const id=history.value;
    history.replaceChildren(new Option('Follow latest '+merchant,'') ,...s.runs.map(r=>new Option(new Date(r.started).toLocaleTimeString()+' · '+r.merchant+' · '+r.status,r.id)));
    if(id&&!s.runs.some(r=>r.id===id))history.add(new Option('Pinned run outside recent history',id));
    history.value=id;
    stores.replaceChildren();
    for(const run of latest){
      const m=run.metrics;
      const c=card(run.merchant,run.scenario,run.reviews?m.views+' views · '+m.calls+' calls · '+m.visits+' visits · '+m.units+' sold':'Run interrupted');
      stores.append(add(c,btn('Follow traces',()=>{merchant=run.merchant;history.value='';history.options[0].text='Follow latest '+merchant;selected=null;show(run);history.scrollIntoView()})))
    }
    if(!id&&!detail.querySelector('details[open]'))show(latest.find(r=>r.merchant===merchant)||latest[0]);
    for(const key of s.roles){
      if(!controls[key]){
        const control=btn('',()=>refresh(key,control.dataset.action)),state=node('p');
        const inspect=btn('Inspect',()=>{
          const run=latest.find(r=>(!merchant||r.merchant===merchant)&&r.reviews?.some(row=>row.key===key));
          if(!run){message.textContent='No result in the latest cycle. Select an earlier run.'}
          else{message.textContent='';selected=key;history.value=run.id;show(run)}
          (detail.querySelector('details[open]')||history).scrollIntoView({block:'center'})
        });
        controls[key]={control,state};
        team.append(add(node('article'),node('b',roles[key].name),state,add(node('div','','hub-actions'),control,inspect)))
      }
      const {control,state}=controls[key],enabled=s.active.includes(key);
      control.dataset.action=enabled?'stop':'start';control.textContent=enabled?'Stop':'Start';
      control.setAttribute('aria-label',control.textContent+' '+roles[key].name);
      const rows=latest.flatMap(r=>r.reviews||[]).filter(r=>r.key===key);
      state.textContent=enabled?(rows.length?rows.filter(r=>r.status==='completed').length+' of '+rows.length+' completed':'Waiting for cycle'):'Paused';
      state.className=enabled?'enabled':''
    }
  }
  async function refresh(role,action){
    if(lock){if(role)setTimeout(()=>refresh(role,action),300);return}
    lock=true;clearTimeout(timer);
    try{render(await get(api+'?'+filters()+(role?'&role='+role+'&action='+action:''),role?'POST':'GET'))}
    catch(e){status.textContent=e.message}
    finally{lock=false;timer=setTimeout(()=>refresh(),4000)}
  }
  refresh();traces()
}
try{
  const roles=await get('/v1/specialists');
  if(root.id==='about')about(roles,await get('/technologies.json'));
  else live(roles,await get('/v1/agent-map'))
}catch(e){status.textContent=e.message}
