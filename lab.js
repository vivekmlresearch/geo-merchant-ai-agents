const $=id=>document.getElementById(id);
const el=(tag,s)=>{const x=document.createElement(tag);x.textContent=s;return x};
const money=n=>(n/100).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
const labels={price:'Current unit price',proposed:'Proposed price',cost:'Cost per unit',fixed:'Fixed expenses',demand:'Baseline units',expected:'Expected units',stock:'Available units',budget:'Spending limit',capacity:'Units per trip',rival:'Rival price (optional)',volatility:'Demand standard deviation in units (optional)'};
const counts=['demand','expected','stock','capacity','volatility'];
for(const [k,title] of Object.entries(labels)){
 const label=el('label',title),i=document.createElement('input');
 Object.assign(i,{type:'number',name:k,min:k==='capacity'?1:0,max:1000000,step:counts.includes(k)?1:0.01,required:!['rival','volatility'].includes(k)});
 label.append(i);$('fields').append(label);
}
let online=false,draft,active;
const api=async(path='',data)=>{
 const token=await window.getIdToken?.();
 const r=await fetch('/v1/twin'+path,{method:data?'POST':'GET',headers:{'content-type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:data?JSON.stringify(data):undefined});
 if(!r.ok){const detail=(await r.json()).detail;throw Error(typeof detail==='string'?detail:'Check the scenario inputs.')}
 const id=r.headers.get('x-trace-id');
 if(id){const link=document.createElement('a');link.href='/geo-merchant-ai-agents/activity.html#'+id;link.textContent='View agent trace';$('message').replaceChildren(link);}
 return r.json();
};
function showTarget(x){
 if(!x?.id)return;
 active=x.id;$('target').hidden=false;
 $('goal').textContent=x.day+' · '+x.stats.units+' units · target profit '+money(x.stats.profit)+(x.actual==null?'':' · actual '+money(x.actual)+' · variance '+money(x.error));
}
function local(s){
 const cap=Math.min(s.stock,s.cost?Math.floor(s.budget/s.cost):s.stock);
 const margin=s.proposed-s.cost,units=margin>0?Math.min(cap,s.expected):0;
 const baseline=Math.min(cap,s.demand)*(s.price-s.cost)-s.fixed,profit=units*margin-s.fixed;
 return {stats:{units,profit,baseline,delta:profit-baseline,downside:Math.min(units,Math.floor(s.expected*8/10))*margin-s.fixed,shortage:Math.max(0,s.expected-s.stock),trips:Math.ceil(units/s.capacity),engine:'Calculated in your browser'},notes:['Run the app on your own computer for specialist review and approval.'],model:'Browser'};
}
function display(r){
 const s=r.stats;$('change').textContent=(s.delta>=0?'+':'')+money(s.delta)+' vs baseline';
 $('chart').replaceChildren();$('metrics').replaceChildren();
 const peak=Math.max(1,...[s.baseline,s.profit,s.downside].map(Math.abs));
 for(const [label,v] of [['Baseline',s.baseline],['Proposal',s.profit],['20% demand drop',s.downside]]){
  const line=el('div',label+' · '+money(v)),bar=el('i','');
  bar.style.width=Math.abs(v)/peak*100+'%';bar.style.background=v<0?'#ffb49b':label==='Proposal'?'#9cf2bc':'#88bed6';
  line.append(bar);$('chart').append(line);
 }
 for(const [label,v] of [['Planned units',s.units],['Stock shortage',s.shortage],['Minimum trips',s.trips],['Proposed unit margin',money(s.margin??draft.proposed-draft.cost)]]){
  const x=el('div',label);x.append(el('strong',v));$('metrics').append(x)
 }
 $('source').textContent=s.engine+' · scenario only · bars show magnitude, losses in coral';
 if(draft.rival!==null)$('metrics').append(el('div','Price gap vs rival '+money(draft.proposed-draft.rival)));
 if(s.interval)$('source').textContent+=' / JAX simulated profit P10, median, P90: '+s.interval.map(money).join(' / ')+' (4,096 normal demand draws)';
 else if(draft.volatility!==null)$('source').textContent+=' / uncertainty needs the app on your own computer';
 $('model').textContent=r.model;$('review').replaceChildren(...r.notes.map(n=>el('p',n)));
 if(Number.isInteger(r.remaining))$('review').append(el('small',r.remaining+' SERVER PLANS LEFT TODAY'));
 if(r.summary)$('review').append(el('div',r.summary));
 $('approve').hidden=!r.id;$('approve').dataset.id=r.id||'';
}
function handle(id,event,job){
 $(id).addEventListener(event,async e=>{
  e.preventDefault();$('message').textContent='';const b=e.submitter||$(id);b.disabled=true;
  try{await job()}catch(error){$('message').textContent=error.message}finally{b.disabled=false}
 })
}
let revision=0;
$('plan').oninput=()=>{revision++;$('approve').hidden=true;$('source').textContent='Inputs changed. Run the comparison again.'};
handle('plan','submit',async()=>{
 const version=revision;
 const s=Object.fromEntries(new FormData($('plan')));
 for(const k of Object.keys(labels))s[k]=s[k]===''?null:Math.round(Number(s[k])*(counts.includes(k)?1:100));
 draft=s;$('approve').hidden=true;
 let r;
 try{r=online?await api('/plan',s):local(s)}
 catch(e){if(!(e instanceof TypeError))throw e;r=local(s)}
 if(version===revision)display(r)
});
handle('approve','click',async()=>{showTarget(await api('/approve/'+$('approve').dataset.id,{}));$('approve').hidden=true;$('message').prepend('Target saved. No external action taken. ')});
handle('actual','submit',async()=>showTarget(await api('/outcome/'+active,{actual:Math.round(100*Number($('actual').elements.actual.value))})));
if(false)navigator.serviceWorker.register('/sw.js');
try{
 const {config,session}=await import('/geo-merchant-ai-agents/session.js');const c=await config;await session;
 const state=await api();online=true;$('mode').textContent=c.offline?'Sample workspace':'Connected';
 showTarget(state.active);
 for(const [key,r] of Object.entries(state.roles)){
  $('roles').add(new Option(r.name,key));$('directory').append(el('p',r.name+' · '+r.words));
 }
 const focus=location.hash.slice(1);
 if(Object.hasOwn(state.roles,focus)){
  $('roles').value=focus;
  $('plan').elements.question.value='Review '+state.roles[focus].name.toLowerCase()+' and the proposed price change';
  if(focus==='competitor')$('plan').elements.rival.focus();
 }
 const f=state.forecast;if(f?.day)$('forecast').textContent=f.engine+' · through '+f.day+' · next 7 days '+f.values.join(', ')+' units'+(f.p10?' / P10 '+f.p10.join(', ')+' / P90 '+f.p90.join(', '):'');
}catch(e){$('mode').textContent='Browser only';$('message').textContent=e instanceof TypeError?'Offline calculations available.':e.message}
