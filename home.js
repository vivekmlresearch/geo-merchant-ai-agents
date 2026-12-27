import {config,session} from '/geo-merchant-ai-agents/session.js';
const $=id=>document.getElementById(id);
const make=(tag,value)=>{const e=document.createElement(tag);e.textContent=value;return e};
const tell=err=>{$('alert').textContent=err.message};
let runs=[],ideas=[],index=0;
async function request(path,method='GET'){
 const token=await window.getIdToken();
 const response=await fetch('/v1/'+path,{method,cache:'no-store',headers:token?{Authorization:'Bearer '+token}:{}});
 const data=await response.json();
 if(!response.ok)throw Error(data.detail||'Could not load this workspace.');
 return {data,id:response.headers.get('x-trace-id')};
}
function stats(data){
 if(data?.profile.name)$('title').textContent=data.profile.name;
 const day=data?.history[0];
 $('stats').replaceChildren();
 for(const [k,name] of [['views','Profile views'],['calls','Calls'],['visits','Visits'],['units','Units sold']]){
  const group=make('div',name);group.append(make('b',day?.[k]?.toLocaleString()??'—'));$('stats').append(group);
 }
 if(day)$('day').textContent='Last entry · '+day.day;
}
function showIdea(){
 const idea=ideas[index];
 const check=make('p','');check.append(make('strong','Measure  '),idea.measure);
 $('proposal').replaceChildren(make('h2',idea.title),make('p',idea.basis),make('p',idea.action),check);
 $('action').href=idea.link;$('action').textContent=idea.button+' →';
 $('count').textContent=(index+1)+' / '+ideas.length;
 $('next').textContent=index+1===ideas.length?'Refresh ideas ↻':'Next idea →';
}
$('next').onclick=async()=>{
 if(index+1<ideas.length){index++;showIdea();return}
 $('next').disabled=true;
 try{
  const {data,id}=await request('merchant/ideas','POST');
  ideas=data.ideas;index=0;showIdea();$('alert').textContent='';
  const link=make('button','View this run ↗');link.onclick=()=>location.assign('/geo-merchant-ai-agents/activity.html#'+id);
  $('count').after(link);$('count').parentElement.querySelectorAll('button:not(:last-child)').forEach(b=>b.remove());
  await refresh();
 }catch(e){$('proposal').replaceChildren(make('p',e.message));$('next').textContent='Retry'}
 finally{$('next').disabled=false}
};
const when=r=>new Date(r.started).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit'});
function recent(){
 const box=$('recent');box.replaceChildren();
 if(!runs.length)box.textContent='Ask a question or get customer ideas to see your first run.';
 for(const run of runs.slice(0,4)){
  const b=make('button','');b.className='entry';
  const dot=make('span',run.status==='failed'?'!':'✓');dot.className='dot '+run.status;
  const label=make('span',run.kind);label.append(make('small',when(run)+' · '+run.duration+' ms'));
  b.append(dot,label,make('span','›'));b.onclick=()=>location.assign('/geo-merchant-ai-agents/activity.html#'+run.id);box.append(b)
 }
}
async function refresh(){
 const res=await request('traces');runs=res.data;recent();
}
document.querySelectorAll('[data-traces]').forEach(b=>b.onclick=()=>location.assign('/geo-merchant-ai-agents/activity.html#history'));
if(location.hash.startsWith('#trace'))location.replace('/geo-merchant-ai-agents/activity.html#'+(location.hash.split('=')[1]||'history'));
stats();
if(false)navigator.serviceWorker.register('/sw.js').catch(tell);
try{
 const c=await config,s=await session;
 if(s&&!s.auth.currentUser)throw Error('Sign in from Workspace to see your activity.');
 $('mode').textContent=c.local?'Sample workspace':c.live?'Connected':'Preview';$('mode').className='ready';
 if(c.offline)document.querySelector('#grid a[href*="market"]').href='/geo-merchant-ai-agents/twin.html#competitor';
 window.addEventListener('mv-finished',()=>refresh().catch(tell));
 await Promise.all([request('merchant').then(r=>stats(r.data)),refresh()]);
}catch(e){$('mode').textContent='Limited access';$('recent').textContent=e.message;$('day').textContent='Workspace data unavailable.'}
