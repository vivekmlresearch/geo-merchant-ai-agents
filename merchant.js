import {auditCatalog,fetchCatalog} from './catalog.js';
import {config,session} from './session.js';
const $=id=>document.getElementById(id);
const notice=(msg,error=false)=>{$('notice').className=error?'error':'';$('notice').textContent=msg};
const fields=id=>Object.fromEntries(new FormData($(id)));
function node(tag,text){const n=document.createElement(tag);n.textContent=text;return n}
async function api(path='',body,method='POST'){
 const token=await window.getIdToken();
 const res=await fetch('/v1/merchant'+path,{method:body===undefined?'GET':method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:JSON.stringify(body)});
 const id=res.headers.get('x-trace-id');
 if(id){const a=$('latest');a.hidden=false;a.href='/geo-merchant-ai-agents/activity.html#'+id;a.textContent='View latest workspace trace';}
 const data=await res.json();
 if(!res.ok) throw Error(Array.isArray(data.detail)?data.detail.map(d=>d.loc.slice(1).join('.')+' '+d.msg).join(', '):data.detail||'Request failed');
 return data;
}
function on(id,fn){
 const target=$(id);
 target.addEventListener(target.tagName==='FORM'?'submit':'click',async e=>{
  e.preventDefault();const b=e.submitter||target; b.disabled=true;
  try{notice('Working…');await fn(e);if($('notice').textContent==='Working…') notice('')}
  catch(err){notice(err.message,true)}finally{b.disabled=false}
 });
}
async function refresh(){
 const d=await api();$('desk').hidden=false;
 if(location.hash)document.getElementById(location.hash.slice(1))?.scrollIntoView();
 $('title').textContent=d.profile.name||'Your business';
 for(const [k,v] of Object.entries(d.profile)) $('profile').elements.namedItem(k).value=v;
 $('compare').elements.category.value=d.profile.category||'';
 $('compare').elements.first.value=d.profile.area||'';
 $('missing').textContent=d.check.length?'Check missing fields: '+d.check.join(', '):'All six workspace fields supplied.';
 $('plan').textContent='Subscription · '+d.subscription;
 $('status').textContent=$('checkout').disabled?'Billing disabled in this workspace.':'Subscription status: '+d.subscription;
 $('checkout').hidden=['active','trialing','past_due'].includes(d.subscription);
 $('kpis').replaceChildren();$('trend').replaceChildren();$('history').replaceChildren();
 for(const k of ['views','calls','visits']){
  const box=node('div',k[0].toUpperCase()+k.slice(1));
  box.append(node('b',d.history.length?d.history.reduce((s,x)=>s+x[k],0).toLocaleString():'—'));$('kpis').append(box);
 }
 const peak=Math.max(1,...d.history.map(x=>x.views));
 if(!d.history.length){
   $('trend').textContent='Record your first day to see trends.';
   $('metrics').closest('details').open=true;
 }
 else $('trend').append(node('small','VIEWS'));
 for(const x of d.history){
  const tr=node('tr','');for(const k of ['day','views','calls','visits','units'])tr.append(node('td',x[k]??'-'));$('history').append(tr);
 }
 for(const x of [...d.history].reverse()){
  const bar=node('span','');bar.style.height=(1+70*x.views/peak)+'px';bar.title=x.day+' · '+x.views+' views';$('trend').append(bar);
 }
}
on('auth',async e=>{
 const {sdk,auth}=await session;const {email,password}=fields('auth');
 if(e.submitter.value==='reset'){await sdk.sendPasswordResetEmail(auth,email);notice('Check your email for reset instructions.');return}
 const register=e.submitter.value==='register';
 const login=register?sdk.createUserWithEmailAndPassword:sdk.signInWithEmailAndPassword;
 const {user}=await login(auth,email,password);
 if(!user.emailVerified){
  try{await sdk.sendEmailVerification(user)}finally{await sdk.signOut(auth)}
  notice('Verify your email, then sign in again.');return
 }
 location.reload();
});
on('logout',async()=>{const s=await session;await s.sdk.signOut(s.auth);location.replace('/geo-merchant-ai-agents/merchant.html')});
on('profile',async()=>{await api('/profile',fields('profile'),'PUT');await refresh();notice('Workspace saved. Google listing unchanged.')});
on('metrics',async()=>{const v=fields('metrics');if(v.units==='')delete v.units;else v.units=Number(v.units);for(const k of ['views','calls','visits']) v[k]=Number(v[k]);await api('/metrics',v,'PUT');await refresh();notice('Daily entry saved.')});
on('compare',async()=>{
 $('places').replaceChildren();
 for(const x of await api('/compare',fields('compare'))){
  $('places').append(node('h3',x.area+' · '+x.matches.length+' Google Maps matches'));
  const list=node('ol','');
  for(const {properties:p,geometry:g} of x.matches){
   const row=node('li',''),a=node('a',p.label);
   a.href='https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(g.coordinates.slice().reverse().join(','))+'&query_place_id='+encodeURIComponent(p.place_id);
   a.target='_blank';a.rel='noopener noreferrer';row.append(a,node('div',p.address),node('small',p.credits.join(', ')));list.append(row)
  }
  $('places').append(list)
 }
});
const feedback=()=>$('comments').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
function themes(d){return d.review_count+' reviews checked\n'+Object.entries(d.themes).map(([k,v])=>k+' · '+v).join('\n')}
let lastAudit;
on('saveCounts',async()=>{
 await api('/catalog-summary',lastAudit);
 $('saveCounts').hidden=true;
 notice('Audit totals saved for the Digital Commerce Agent.');
});
function renderCatalog(data){
 const a=auditCatalog(data);
 lastAudit=a;$('saveCounts').hidden=false;
 $('catalogResult').textContent='Products checked '+a.checked+' / missing title '+a.title+' / check price '+a.price+' / missing availability '+a.availability+' / flagged products '+a.issues+(data.nextPageToken?' / additional pages exist':'');
}
on('catalogFile',async()=>{
 $('saveCounts').hidden=true;
 const file=$('catalogFile').elements.file.files[0];
 if(file.size>10000000)throw Error('Choose a JSON export below 10 MB.');
 $('catalogResult').textContent='';
 let data;
 try{data=JSON.parse(await file.text())}catch{throw Error('Invalid JSON export.')}
 renderCatalog(data);
});
on('catalogApi',async()=>{
 $('saveCounts').hidden=true;
 $('catalogResult').textContent='';
 renderCatalog(await fetchCatalog((await config).oauthClient,fields('catalogApi').account));
});
on('analyze',async()=>{$('themes').textContent=themes(await api('/reviews',{comments:feedback()}))});
on('ai',async()=>{$('actions').textContent='';$('actions').textContent=(await api('/recommend',feedback().length?{comments:feedback()}:null)).actions});
on('google',async()=>{
 const c=await config;
 if(!c.oauthClient)throw Error('Configure the Business Profile OAuth client first.');
 if(!window.google?.accounts?.oauth2)throw Error('Google authorization is still loading. Retry.');
 const token=await new Promise((ok,fail)=>google.accounts.oauth2.initTokenClient({client_id:c.oauthClient,scope:'https://www.googleapis.com/auth/business.manage',callback:r=>r.access_token?ok(r.access_token):fail(Error('Google permission declined')),error_callback:()=>fail(Error('Authorization cancelled'))}).requestAccessToken());
 const d=await api('/google',{...fields('google'),token});
 $('audit').textContent=d.name+'\nCheck: '+(d.check.join(', ')||'all fields present')+'\nUnanswered: '+d.unanswered+'\n'+themes(d);
});
for(const action of ['checkout','portal'])on(action,async()=>{location.assign((await api('/billing/'+action,{})).url)});
try{
 const c=await config,s=await session;
 if(c.offline){
  $('ai').previousElementSibling.textContent='Local rules check incomplete fields and review keywords. No model charges.';
  $('compare').querySelector('button').disabled=true;
  $('google').querySelector('button').disabled=true;
  $('compare').querySelector('button').textContent='Online Places access required';
  $('google').querySelector('button').textContent='Online OAuth access required';
  $('account').title='Cloud services disabled';
 }
 if(c.oauthClient){$('catalogApi').hidden=false;const script=document.createElement('script');script.src='https://accounts.google.com/gsi/client';document.head.append(script)}
 if(s&&!s.auth.currentUser){$('auth').hidden=false;notice('')}
 else{
  $('logout').hidden=!s;$('portal').disabled=!s||c.offline;$('checkout').disabled=!s||c.offline;$('account').textContent=s?s.auth.currentUser.email:'Sample workspace · edits stay in this tab · billing disabled';
  $('metrics').elements.day.value=new Date().toISOString().slice(0,10);
  await refresh();notice(location.search?'Payment status updates after Stripe confirmation. Refresh to check.':'');
 }
}catch(e){notice(e.message,true)}
