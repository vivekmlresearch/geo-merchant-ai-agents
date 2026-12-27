import '/geo-merchant-ai-agents/session.js';
import {el,svg} from './agentmap.js';
const root=document.querySelector('.hub'),status=document.querySelector('#hub-status');
const add=(n,...c)=>{n.append(...c);return n};
const STEP_MS=450; // Steps queue at this pace, so quick ones stay visible. Slow steps show as they arrive.
const SAMPLES={
  geo:['Where are restaurants densest in central London?','What are the worst bottlenecks near Westminster?','Find 5 utility poles in San Francisco.','Which areas can Shoreditch reach in 20 minutes by bike?'],
  team:['Should I lower the price of my coffee beans?','How much stock is left for the weekend?','How do I get customers to come back?']
};
let info=null,app='geo',graph=[],session=null,rows=[],shown=null,busy=false,view='Events',selected='',polling=0;

async function call(path='',body){
  const token=await window.getIdToken(),headers={'X-MV-Control':'local',...(token?{Authorization:'Bearer '+token}:{})};
  if(body!==undefined)headers['Content-Type']='application/json';
  const r=await fetch('/v1/flow'+path,{method:body===undefined?'GET':'POST',headers,cache:'no-store',body:body===undefined?undefined:JSON.stringify(body)});
  if(!r.ok){const e=(await r.json().catch(()=>({}))).detail;throw Error(typeof e==='string'?e:'Ask a question of 3 to 500 characters.')}
  return r
}
const button=(text,fn)=>{const b=el('button',text);b.type='button';b.onclick=fn;return b};
const toolNode=name=>info.skills.includes(name)?'skills':name;

const pick=el('select'),start=button('Start geo agents',launch),fresh=button('New session',()=>reset()),consoleLink=el('a','Open full ADK console ↗');
pick.setAttribute('aria-label','Agent team');pick.append(new Option('Geo agents (recorded replay)','geo'),new Option('Merchant team (local rules, no model)','team'));
consoleLink.target='_blank';consoleLink.rel='noopener';
const canvas=el('div','','fl-graph'),key=el('div','','fl-key'),about=el('p');
for(const [label,css] of [['Not used',''],['Active now','background:#125ac5;border-color:#125ac5'],['Used','background:#0f6b2f;border-color:#0f6b2f'],['Failed','background:#b3261e;border-color:#b3261e']]){
  const i=el('i');i.style.cssText=css;key.append(add(el('span'),i,label))
}
const tabs=el('div','','fl-tabs'),live=button('Back to live',()=>{shown=null;draw()}),list=el('div','','fl-list'),form=el('form'),input=el('input'),send=el('button','Ask'),chips=el('div','','fl-chips');
for(const t of ['Events','State'])tabs.append(button(t,()=>{view=t;draw()}));
tabs.append(live);
input.placeholder='Ask the agents a question';input.maxLength=500;input.setAttribute('aria-label',input.placeholder);send.type='submit';
list.tabIndex=0;list.setAttribute('role','log');list.setAttribute('aria-label','Agent events');
add(form,input,send);
root.append(add(el('div','','ag-bar'),pick,start,fresh,consoleLink),
  add(el('div','','fl'),add(el('section','','ag-card'),canvas,key,about),add(el('section','','ag-card'),tabs,list,form,chips)));

// State after the first `count` steps of the conversation. Colours restart with each question.
function reduce(count){
  const nodes={},edges={},state={};let last=null,open={};
  const parent=name=>graph.find(a=>a.name===name)?.parent;
  const link=(a,b,s)=>edges[a+'>'+b]=s;
  const settle=()=>{for(const m of [nodes,edges])for(const k in m)if(m[k]==='active')m[k]='done'};
  const focus=name=>{if(nodes[name]!=='active'){settle();nodes[name]='active'}last=name};
  for(const r of rows.slice(0,count)){
    if(r.type==='user'){
      for(const k in nodes)delete nodes[k];for(const k in edges)delete edges[k];open={};
      // ADK sends a follow-up straight to the agent that answered last.
      last=app==='geo'&&last||graph[0].name;nodes[last]='active'
    }else if(r.type==='route'){
      nodes[r.agent]='done';for(const n of r.names){nodes[n]='active';link(r.agent,n,'active')}
    }else if(r.type==='call'){
      if(r.tool==='transfer_to_agent'){focus(r.agent);continue}
      if(nodes[r.agent]!=='active')focus(r.agent);
      const t=toolNode(r.tool);open[t]=(open[t]||0)+1;nodes[t]='active';link(r.agent,t,'active')
    }else if(r.type==='result'){
      if(r.to){
        settle();nodes[r.agent]='done';nodes[r.to]='active';last=r.to;
        link(parent(r.to)===r.agent?r.agent:r.to,parent(r.to)===r.agent?r.to:r.agent,'active');continue
      }
      const t=toolNode(r.tool);
      if(r.tool==='transfer_to_agent')continue;
      open[t]=Math.max(0,(open[t]||1)-1);
      if(!open[t]){nodes[t]=r.ok?'done':'failed';link(r.agent,t,'done')}
      nodes[r.agent]='active';last=r.agent
    }else if(r.type==='text'){
      nodes[r.agent]='done';if(edges[graph[0].name+'>'+r.agent])link(graph[0].name,r.agent,'done');last=r.agent
    }else if(r.type==='state')Object.assign(state,r.state);
    else if(r.type==='error'){settle();nodes[r.agent&&r.agent in nodes?r.agent:last||graph[0].name]='failed'}
    else if(r.type==='finish')settle()
  }
  return {nodes,edges,state,last}
}

function known(){
  // A tool the graph did not list, such as one from an MCP server, is added when an agent calls it.
  for(const r of rows)if(r.type==='call'&&r.tool!=='transfer_to_agent'){
    const a=graph.find(a=>a.name===r.agent),t=toolNode(r.tool);if(a&&!a.tools.includes(t))a.tools.push(t)
  }
}
function layout(){
  const place={},paths=[],top=graph[0],kids=graph.filter(a=>a.parent);
  const uses={};for(const a of graph)for(const t of a.tools)uses[t]=(uses[t]||0)+1;
  const shared=Object.keys(uses).filter(t=>uses[t]>1);
  let W,H;
  if(kids.length>8){
    // Many agents and no tools: a grid under the coordinator.
    const cols=4,w=200,rowsN=Math.ceil(kids.length/cols);W=cols*w;H=130+rowsN*84;
    place[top.name]={x:W/2,y:34,w:170};
    kids.forEach((a,i)=>{
      const x=(i%cols)*w+w/2,y=130+Math.floor(i/cols)*84,g=x-w/2;
      place[a.name]={x,y,w:172};
      paths.push([top.name,a.name,`M${W/2} 51V80H${g+4}V${y}H${x-86}`])
    })
  }else{
    const w=214,deep=Math.max(...kids.map(a=>a.tools.filter(t=>uses[t]===1).length)),bottom=210+deep*48+40;W=kids.length*w;H=bottom+(shared.length?40:0);
    place[top.name]={x:W/2,y:34,w:130};
    kids.forEach((a,i)=>{
      const x=i*w+w/2,left=x-96,gutter=i*w+w-3;
      place[a.name]={x,y:132,w:150};
      paths.push([top.name,a.name,`M${W/2} 51V82H${x}V115`]);
      a.tools.filter(t=>uses[t]===1).forEach((t,j)=>{
        const y=200+j*48;place[t]={x:x+4,y,w:180,tool:true};paths.push([a.name,t,`M${x-75} 132H${left-6}V${y}H${x-86}`])
      });
      a.tools.filter(t=>uses[t]>1).forEach(t=>paths.push([a.name,t,()=>`M${x+75} 132H${gutter}V${bottom-44-shared.indexOf(t)*9}H${place[t].x+(i-kids.length/2)*9}V${bottom-17}`]))
    });
    shared.forEach((t,j)=>place[t]={x:W*(j+1)/(shared.length+1),y:bottom,w:150,tool:true})
  }
  return {place,paths:paths.map(([a,b,d])=>[a,b,typeof d==='function'?d():d]),W,H}
}
const label=name=>name.length>25?name.slice(0,24)+'…':name;
const words={active:'active now',done:'used',failed:'failed'};
function drawGraph(s){
  const {place,paths,W,H}=layout(),pic=svg('svg',{viewBox:`0 0 ${W} ${H}`,role:'group','aria-label':'Agent graph'});
  const rank=x=>({done:1,active:2})[x]||0;
  for(const [a,b,d] of [...paths].sort((x,y)=>rank(s.edges[x[0]+'>'+x[1]])-rank(s.edges[y[0]+'>'+y[1]])))
    pic.append(svg('path',{d,class:'fl-edge '+(s.edges[a+'>'+b]||''),'stroke-linejoin':'round'}));
  for(const [name,p] of Object.entries(place)){
    const st=s.nodes[name]||'idle',g=svg('g',{class:`fl-node ${st}${p.tool?' tool':''}`,tabindex:0,role:'button','aria-pressed':String(name===selected),'aria-label':`${name}, ${words[st]||'not used'}`},
      svg('title',{},name),svg('rect',{x:p.x-p.w/2,y:p.y-17,width:p.w,height:34,rx:p.tool?7:17}),svg('text',{x:p.x,y:p.y+4.5,'text-anchor':'middle'},label(name)));
    g.dataset.name=name;
    g.onclick=()=>{selected=selected===name?'':name;draw()};
    g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();g.onclick();canvas.querySelector(`[data-name="${CSS.escape(name)}"]`)?.focus()}};
    pic.append(g)
  }
  canvas.replaceChildren(pic);
  const a=graph.find(a=>a.name===selected);
  about.textContent=selected?selected+': '+(a?a.about:'Tool used by '+graph.filter(x=>x.tools.includes(selected)).map(x=>x.name).join(', ')+'.')+' Events are filtered to it. Select it again to clear.':'Select an agent or tool to filter its events. Select an event to see the graph at that moment.'
}
const kinds={call:['⚡','--viz-1'],result:['✓','--viz-good'],text:['≡','--viz-good'],state:['{ }','--viz-idle'],route:['→','--viz-1'],error:['✕','--viz-bad']};
function eventRow(r,i,n){
  const [mark,color]=r.type==='result'&&!r.ok?['✕','--viz-bad']:kinds[r.type],b=el('button','','fl-event'),dot=el('span',mark,'fl-dot'),main=el('span');
  dot.style.setProperty('--c',`var(${color})`);
  if(r.type==='call')main.append(el('code',r.tool+'('+(r.detail==='{}'?'':r.detail.replace(/\s+/g,' ').slice(0,70))+')'));
  else if(r.type==='result')main.append(el('code',r.to?r.agent+' → '+r.to:r.tool+(r.ok?' returned':' failed')));
  else if(r.type==='state')main.append(el('code','State: '+Object.keys(r.state).join(', ')));
  else main.append(el('span',r.text,'fl-answer'));
  main.append(el('small',[r.agent,'+'+(r.after/1000).toFixed(1)+' s',r.tokens&&r.tokens[0]+' in / '+r.tokens[1]+' out tokens'].filter(Boolean).join(' · ')));
  b.type='button';b.append(el('small','#'+n),dot,main);
  if(shown===i+1)b.setAttribute('aria-current','true');
  b.onclick=()=>{shown=shown===i+1?null:i+1;draw()};
  list.append(b);
  if(r.type==='result'&&r.detail)list.append(add(el('details'),el('summary','Result'),el('pre',r.detail)))
}
function draw(){
  known();
  const s=reduce(shown??rows.length);
  drawGraph(s);
  for(const b of tabs.children)if(b!==live)b.setAttribute('aria-pressed',String(b.textContent===view));
  live.hidden=shown===null;
  const keep=list.scrollTop,opened=[...list.querySelectorAll('details')].map(d=>d.open);
  list.replaceChildren();
  if(view==='State'){
    const entries=Object.entries(s.state);
    list.append(el('p',entries.length?'Session state'+(shown===null?' now':' at the selected event')+'.':'No session state yet. Agents write here when they load a skill or store map results.'));
    for(const [k,v] of entries)list.append(add(el('div','','fl-state'),el('b',k),el('pre',v)))
  }else{
    let n=0;
    rows.forEach((r,i)=>{
      if(r.type==='finish')return;
      if(r.type==='user'){list.append(el('div',r.text,'fl-you'));return}
      n++;
      if(!selected||r.agent===selected||r.to===selected||r.names?.includes(selected)||r.tool&&toolNode(r.tool)===selected)eventRow(r,i,n)
    });
    if(!rows.length)list.append(el('p','Ask a question to watch it move through the agents.'));
    if(busy)list.append(el('p',(s.last||graph[0].name)+' is working…'))
  }
  list.querySelectorAll('details').forEach((d,i)=>d.open=!!opened[i]);
  list.scrollTop=shown===null&&busy?list.scrollHeight:keep;
  controls()
}
function controls(){
  const off=app==='geo'&&!info.ready;
  start.hidden=!off;start.disabled=info.starting;start.textContent=info.starting?'Starting…':'Start geo agents';
  consoleLink.hidden=true;consoleLink.href=info.console;
  input.disabled=send.disabled=busy||off;fresh.disabled=busy||!rows.length;pick.disabled=busy;
  chips.replaceChildren(...SAMPLES[app].map(t=>{const b=button(t,()=>ask(t));b.disabled=busy||off;return b}));
  if(busy)return;
  status.textContent=app==='team'?'Merchant team answers any business question with its written rules. No model is called.':
    info.ready?'Pick a question below to replay it. The tools ran on synthetic data. Model choices are scripted.':
    info.starting?'Starting the ADK runtime. This can take up to a minute.':
    info.failed?'The ADK runtime stopped. See outputs/adk_console.log, then try again.':
    'Geo agents are off. Starting them runs the ADK console on this computer. It costs nothing until you ask a question.'
}
function reset(){session=null;rows=[];shown=null;selected='';draw()}
async function refresh(){
  const graphs=info?.graphs;info=await(await call()).json();if(graphs)info.graphs=graphs;
  graph=info.graphs[app];
  clearTimeout(polling);
  if(info.starting)polling=setTimeout(()=>refresh().then(controls).catch(fail),1500)
}
const fail=e=>status.textContent=e.message;
async function launch(){
  start.disabled=true;
  try{await call('/start',{});info.starting=true;controls();polling=setTimeout(()=>refresh().then(controls).catch(fail),1500)}
  catch(e){start.disabled=false;fail(e)}
}
async function ask(text){
  text=text.trim();
  if(busy||!text)return;
  busy=true;shown=null;selected='';view='Events';input.value='';
  rows.push({type:'user',text});status.textContent='Agents are working on your question.';draw();
  const began=performance.now();let problem='',tail=Promise.resolve(),ended=false;
  const show=r=>tail=tail.then(async()=>{rows.push(r);draw();if(r.type!=='finish')await new Promise(d=>setTimeout(d,STEP_MS))});
  try{
    const reader=(await call('/ask',{app,text,session})).body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer='';
    while(true){
      const {value,done}=await reader.read();if(done)break;
      buffer+=value;const parts=buffer.split('\n\n');buffer=parts.pop();
      for(const p of parts){
        const r=JSON.parse(p.slice(5));
        if(r.type==='start'){session=r.session;continue}
        if(r.type==='finish')ended=true;
        r.after=performance.now()-began;show(r)
      }
    }
    if(!ended)throw Error('The run stopped early.')
  }catch(e){problem=e.message;show({type:'error',agent:null,text:e.message,after:performance.now()-began})}
  await tail;busy=false;
  if(app==='geo')await refresh().catch(()=>{});
  draw();if(problem)status.textContent=problem;input.focus()
}
form.onsubmit=e=>{e.preventDefault();ask(input.value)};
pick.onchange=()=>{app=pick.value;graph=info.graphs[app];reset()};
refresh().then(draw).catch(fail);
