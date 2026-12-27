// Stands in for the server on the public website. Loaded before every page script.
// Answers come from demo-data.json, recorded from the real app by scripts/build_site.py.
// Edits stay in this browser tab.
(() => {
const BASE='/geo-merchant-ai-agents',real=window.fetch.bind(window),KEY='merchant-ai-demo',CYCLE=15000;
const data=real(BASE+'/demo-data.json').then(r=>{if(!r.ok)throw Error('Demo data unavailable');return r.json()});
const start=Math.floor(Date.now()/CYCLE);
const tab=Object.assign({start,off:{},traces:[],portfolio:null,merchant:null,target:null},JSON.parse(sessionStorage.getItem(KEY)||'{}'));
const save=()=>{try{sessionStorage.setItem(KEY,JSON.stringify(tab))}catch{}};save();
const copy=x=>structuredClone(x),wait=ms=>new Promise(d=>setTimeout(d,ms));
const json=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
const refuse=(detail,status=409)=>json({detail},status);
const APP='Run the app on your own computer to use this.';
const newId=()=>crypto.randomUUID().replaceAll('-','');
function stream(chunks,pace){
  const text=new TextEncoder();
  return new Response(new ReadableStream({async start(c){for(const x of chunks){c.enqueue(text.encode(x));await wait(pace)}c.close()}}))
}
const sse=x=>'data: '+JSON.stringify(x)+'\n\n';

// Same topic rules as select() in geo_agent/commerce.py.
function pick(d,question){
  const terms=new Set((question.toLowerCase().match(/[\p{L}\p{N}_-]+/gu)||[]).map(w=>d.aliases[w]||w));
  let keys=Object.entries(d.twin.roles).map(([key,r])=>[new Set(r.words.split(/\s+/).filter(w=>terms.has(w))).size+(terms.has(key)?3:0),key])
    .filter(x=>x[0]).sort((a,b)=>b[0]-a[0]||(a[1]<b[1]?1:-1)).slice(0,3).map(x=>x[1]);
  if(!keys.length)keys=['ceo'];
  if(keys.length===1)keys.push(d.twin.roles[keys[0]].partner);
  return keys
}

// Live operations: replays the recorded cycles, one every 15 seconds, with current times.
function cycleAt(d,n){
  const shift=n*CYCLE;
  return copy(d.cycles[n%d.cycles.length]).map(({run,actions})=>{
    const id=n.toString(16).padStart(8,'0')+run.id.slice(8),delta=shift-Date.parse(run.started);
    const on=key=>!(tab.off[key]<=n);
    run.started=new Date(shift).toISOString();
    run.reviews=run.reviews?.filter(r=>on(r.key));
    run.executions=run.executions?.filter(e=>e.parent===null||on(e.agent.replace(/_agent$/,'').replaceAll('_','-')));
    actions=actions.filter(a=>on(a.key)).map(a=>({...a,id:id+'-'+a.key,run:id,at:new Date(Date.parse(a.at)+delta).toISOString()}));
    return {run:{...run,id},actions}
  })
}
function simulation(d,q){
  const roles=d.order,active=roles.filter(k=>!(k in tab.off));
  const now=active.length?Math.floor(Date.now()/CYCLE):Math.max(...Object.values(tab.off))-1;
  const recent=[];for(let n=now;n>now-10;n--)recent.push(...cycleAt(d,n));
  if(q.get('run')){const hit=recent.find(x=>x.run.id===q.get('run'));return hit?json(hit.run):refuse('Run expired',404)}
  const count=now-tab.start+10;let sessions=0,checks=0;
  for(let n=now-count+1;n<=now;n++)for(const {run} of d.cycles[n%d.cycles.length]){sessions+=run.customers.length;checks+=run.reviews.length}
  const agent=q.get('agent'),state=q.get('status'),limit=Number(q.get('limit')||20);
  const actions=recent.flatMap(x=>x.actions).filter(a=>(!agent||a.key===agent)&&(!state||a.status===state)).sort((a,b)=>a.at<b.at?1:-1).slice(0,limit);
  const runs=recent.map(x=>x.run);
  return json({active,roles,cycle:count,busy:false,sessions,checks,errors:0,latest:runs.slice(0,3),actions,scheduled:false,scheduleStatus:'Off',
    runs:runs.map(({id,merchant,scenario,started,status,duration})=>({id,merchant,scenario,started,status,duration}))})
}
function control(d,q){
  const n=Math.floor(Date.now()/CYCLE)+1,keys=q.get('role')==='all'?d.order:[q.get('role')];
  for(const k of keys)if(q.get('action')==='stop')tab.off[k]??=n;else delete tab.off[k];
  save()
}

function execute(d){
  const run=copy(d.execute),id=newId();run.id=id;run.started=new Date().toISOString();run.kind='Full team review (replay)';
  tab.traces=[run,...tab.traces].slice(0,5);save();
  return stream([{type:'start',id,order:d.order},...run.reviews.map(row=>({type:'result',row})),{type:'finish',run}].map(x=>JSON.stringify(x)+'\n'),140)
}
function flow(d,{app,text}){
  if(app==='geo'){
    const rows=d.geo[text];
    return rows?stream([{type:'start',session:'demo'},...rows,{type:'finish'}].map(sse),500):refuse('This website replays four recorded geo questions. Pick one below, or run the app with your own Gemini project to ask anything.')
  }
  const keys=pick(d,text),names=keys.map(k=>k.replaceAll('-','_')+'_agent');
  return stream([{type:'start',session:null},{type:'route',agent:'merchantverse',names,text:'Topic match selected '+keys.join(', ')},
    ...keys.map((k,i)=>({type:'text',agent:names[i],text:d.notes[k]})),{type:'finish'}].map(sse),250)
}
function chat(d,body){
  const question=body.messages.findLast(m=>m.role==='user').content.trim(),id=newId();
  const answer=['Rules guidance. No live lookup.',...pick(d,question).map(k=>d.notes[k]),'Review the calculations and checks before approving a plan.'].join('\n');
  const events=JSON.parse(JSON.stringify(d.chat).replaceAll('RUN_ID',id).replaceAll('THREAD_ID',body.threadId));
  for(const e of events){
    if(e.type==='TEXT_MESSAGE_CONTENT')e.delta=answer;
    for(const op of e.content?.a2ui_operations||[])if(op.createSurface)op.createSurface.dataModel.answer=answer
  }
  return stream(events.map(sse),120)
}
function portfolio(d,change){
  const now=tab.portfolio||copy(d.portfolio),item=change.item;
  if(change.version!==(now.version||0))return refuse('Portfolio changed. Reload before saving.');
  const [group,key]=item.id?['sites',item.id]:item.channel?['ads',item.site+'-'+item.day+'-'+item.channel]:['feedback',item.run+'-'+item.role];
  (now[group]??={})[key]={...item,updated:new Date().toISOString()};now.version=change.version+1;
  tab.portfolio=now;save();return json(now)
}
function merchant(d,path,method,body){
  const now=tab.merchant||copy(d.merchant);
  if(path==='/ideas')return json(d.ideas);
  if(path==='/catalog-summary')return json(body);
  if(path==='/profile'){now.profile=body;now.check=['name','category','area','phone','website','hours'].filter(k=>!body[k])}
  else if(path==='/metrics')now.history=[body,...now.history.filter(x=>x.day!==body.day)].sort((a,b)=>a.day<b.day?1:-1).slice(0,30);
  else if(path)return refuse(APP);
  if(method!=='GET'){tab.merchant=now;save()}
  return json(path?body:now)
}
async function answer(url,options){
  const d=await data,path=url.pathname,q=url.searchParams,method=(options.method||'GET').toUpperCase();
  const body=typeof options.body==='string'?JSON.parse(options.body):undefined;
  if(path==='/config')return json(d.config);
  if(path==='/v1/specialists')return json(d.specialists);
  if(path==='/v1/agent-map')return json(d.map);
  if(path==='/v1/explain')return json(d.explain);
  if(path==='/v1/traces')return json([...tab.traces,...d.traces]);
  if(path==='/v1/execute')return execute(d);
  if(path==='/v1/agui')return chat(d,body);
  if(path==='/v1/simulation'){if(method==='POST')control(d,q);return simulation(d,q)}
  if(path==='/v1/portfolio')return method==='POST'?portfolio(d,body):json(tab.portfolio||d.portfolio);
  if(path==='/v1/evaluations')return method==='POST'?refuse('This website shows recorded evaluations. '+APP):json(d.evaluations);
  if(path==='/v1/flow')return json(d.flow);
  if(path==='/v1/flow/ask')return flow(d,body);
  if(path.startsWith('/v1/merchant'))return merchant(d,path.slice(12),method,body);
  if(path==='/v1/twin')return json({...d.twin,active:tab.target||d.twin.active});
  if(path==='/v1/twin/plan')throw new TypeError('Calculate in the browser');
  if(path.startsWith('/v1/twin/outcome/')){
    const t=copy(tab.target||d.twin.active);t.actual=body.actual;t.error=body.actual-t.stats.profit;tab.target=t;save();return json(t)
  }
  return refuse(APP,path.startsWith('/v1/schedule')?403:409)
}
window.fetch=(input,options={})=>{
  const url=new URL(input instanceof Request?input.url:input,location.href);
  return url.origin===location.origin&&(url.pathname==='/config'||url.pathname.startsWith('/v1/'))?answer(url,options):real(input,options)
};

document.addEventListener('DOMContentLoaded',()=>{
  const make=(tag,text='')=>{const n=document.createElement(tag);n.textContent=text;return n};
  const bar=make('div'),note=make('span'),code=make('a','Get the code'),open=make('button','Run it yourself');
  bar.className='demo-bar';note.append(make('b','Online demo. '),'Sample business, recorded results. No AI model or live data runs here.');
  code.href='https://github.com/vivekmlresearch/geo-merchant-ai-agents';open.type='button';
  const box=make('dialog');box.className='demo-run';box.setAttribute('aria-label','Run Merchant AI on your computer');
  const close=make('button','Close');close.onclick=()=>box.close();
  const guide=make('a','setup guide');guide.href=code.href+'#8-setup';
  const last=make('p');last.append('Then open http://127.0.0.1:8080. The merchant team works without a cloud account. The geo agents need a Google Cloud project with Gemini and may cost money. See the ',guide,'.');
  box.append(make('h2','Run Merchant AI on your computer'),make('p','You need Git and Python 3.12. These commands are for Windows PowerShell.'),
    make('pre','git clone https://github.com/vivekmlresearch/geo-merchant-ai-agents.git\ncd geo-merchant-ai-agents\npython -m venv .venv\n.\\.venv\\Scripts\\python.exe -m pip install -r requirements-local.txt\n.\\.venv\\Scripts\\python.exe scripts/local.py'),last,close);
  open.onclick=()=>box.showModal();
  bar.append(note,code,open);document.querySelector('main').prepend(bar);document.body.append(box)
});
})();
