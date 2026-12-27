import {make as n,link,icon} from '/geo-merchant-ai-agents/shell.js';
import {config} from '/geo-merchant-ai-agents/session.js';
import {loadGoogleMaps} from '/geo-merchant-ai-agents/js/core/map.js';
const root=document.querySelector('.studio');
const page=root.dataset.view;
const add=(el,...items)=>{el.append(...items);return el};
const box=(cls,...items)=>add(n('div','',cls),...items);
const line=(...items)=>box('line',...items),panel=(...items)=>box('panel',...items);
const h=t=>n('h2',t),p=t=>n('p',t),sub=t=>n('small',t);
const btn=(label,job,kind='md-filled-button')=>{const b=n(kind,label);b.onclick=job;return b};
const textBtn=(label,job)=>{const b=btn(label,job,'button');b.className='text';return b};
const select=(label,options,job)=>{
 const s=n('select');s.setAttribute('aria-label',label);
 for(const [value,name] of options)s.add(new Option(name,value));
 s.onchange=()=>job(s.value);return s
};
const symbols=['M3 10l2-7h14l2 7q-2 4-6 0-3 4-6 0-3 4-6 0M5 13v8h14v-8','M4 12l5 5L20 5','M12 2 22 7v10l-10 5-10-5V7Z M2 7l10 5 10-5 M12 12v10','M2 12h5l3-8 4 16 3-8h5'];
const tiles=entries=>box('tiles',...entries.map(([label,value,note],i)=>panel(line(n('span',label),icon(symbols[i])),n('strong',value),sub(note))));
const pct=(a,b)=>b?Math.round(a*100/b)+'%':'—';
const stamp=iso=>new Date(iso).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
const table=(headers,rows)=>{
 const t=n('table');add(t.createTHead().insertRow(),...headers.map(label=>n('th',label)));
 const body=t.createTBody();
 for(const row of rows){const r=body.insertRow();for(const value of row)r.insertCell().append(value)}
 return box('tablebox',t)
};
let data={},runs=[],sites=[],ads=[],feedback=[],active=new URLSearchParams(location.search).get('site'),filter='',size=30,selected=new Set(),roleFilter='',region='',channel='';
const reviews=()=>runs.filter(r=>r.reviews?.length);
const latest=()=>reviews()[0];
const gap=s=>s.stock!==s.online;
function checks(s){
 return [[s.hours,'Add public opening hours.'],[s.website,'Add a secure website.'],[!gap(s),'Reconcile '+s.sku+' with the online listing.'],[s.stock>s.threshold,'Review replenishment for '+s.sku+'.']]
}
const issues=s=>checks(s).filter(([ok])=>!ok).map(([,label])=>label);
const score=s=>100-25*issues(s).length;
async function api(path,body){
 const token=await window.getIdToken();
 const res=await fetch('/v1/'+path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:body&&JSON.stringify(body),cache:'no-store'});
 const result=await res.json();
 if(!res.ok)throw Error(Array.isArray(result.detail)?result.detail.map(x=>x.loc.at(-1)+' '+x.msg).join(', '):result.detail||'Request failed');
 return result
}
async function save(item){
 data=await api('portfolio',{item,version:data.version||0});render()
}
function editor(type,record={}){
 const d=n('dialog','','editor'),form=n('form'),grid=box('duo'),error=p('');
 error.setAttribute('role','alert');
 d.setAttribute('aria-label',type==='site'?'Location record':'Campaign record');
 const fields=type==='site'?[
 ['name','Location name'],['region','Region'],['area','Service area'],['sku','Tracked SKU'],
 ['lat','Latitude','number',-90,90],['lng','Longitude','number',-180,180],
 ['stock','In store','number'],['online','Listed online','number'],['threshold','Reorder level','number'],
 ['hours','Opening hours (optional)'],['website','Website (optional)','url']
 ]:[['site','Location',sites.map(s=>[s.id,s.name])],['channel','Channel',['Local inventory ads','Performance Max','Maps ads'].map(v=>[v,v])],
 ['day','Reporting day','date'],['currency','Currency code'],['spend','Spend','number',0.01],['revenue','Attributed revenue','number'],['clicks','Clicks','number'],['visits','Store visits','number']];
 const controls={};
 for(const [key,title,kind,min=0,max=1e8] of fields){
  const input=Array.isArray(kind)?select(title,kind,()=>{}):n('input');
  if(input.tagName==='INPUT')input.type=kind||'text';
  input.required=!['hours','website'].includes(key);
  if(kind==='number'){input.min=min;input.max=max;input.step=['lat','lng'].includes(key)?'any':['spend','revenue'].includes(key)?'.01':'1'}
  if(key==='currency'){input.pattern='[A-Z]{3}';input.placeholder='USD'}
  if(key==='website')input.placeholder='https://';
  input.value=record[key]??input.value;controls[key]=input;
  grid.append(add(n('label',title),input))
 }
 const submit=n('md-filled-button','Save record');submit.type='submit';
 const cancel=textBtn('Cancel',()=>d.close());cancel.type='button';
 add(form,h(type==='site'?'Location & inventory':'Daily campaign results'),p(type==='site'?'Track one SKU here. Updates stay in this portfolio.':'Use one entry per location, channel and day. Saving the same combination replaces it.'),grid,error,line(cancel,submit));
 form.onsubmit=async e=>{
  e.preventDefault();submit.disabled=true;
  const item=Object.fromEntries(Object.entries(controls).map(([k,c])=>[k,c.type==='number'?c.valueAsNumber:c.value.trim()]));
  if(type==='site'){item.id=record.id||crypto.randomUUID().replaceAll('-','');active=item.id}
  try{await save(item);d.close()}catch(err){error.textContent=err.message}finally{submit.disabled=false}
 };
 add(d,form);document.body.append(d);d.onclose=()=>d.remove();d.showModal()
}
function portfolio(){
 const rows=latest()?.reviews||[],done=rows.filter(r=>r.status==='completed').length;
 root.append(tiles([
 ['Locations',sites.length,new Set(sites.map(s=>s.region)).size+(new Set(sites.map(s=>s.region)).size===1?' region':' regions')],
 ['Location health',pct(sites.reduce((a,s)=>a+score(s),0),sites.length*100),'Mean of four checks'],
 ['Stock gaps',sites.filter(gap).length,'Store vs online'],
 ['Agent checks',rows.length?done+' / '+rows.length:'—',rows.length?stamp(latest().started):'Run your first review']
 ]));
 const plus=()=>editor('site');
 if(!sites.length){
  const art=n('img','','landscape');art.src='/geo-merchant-ai-agents/district.svg';art.alt='';
  const first=rows.find(r=>r.status==='failed')||rows.find(r=>r.status==='needs_input')||rows.at(-1);
  const count=rows.filter(r=>r.status==='needs_input').length;
  root.append(box('split',box('panel atlas',art,box('copy',n('span','Merchant portfolio','eyebrow'),h('Put your stores on the map'),p('See local stock gaps, listing details and coverage across your regions.'),btn('＋  Add location',plus))),
    panel(line(h('Review queue'),n('span',count+' pending','pill')),p(first?first.agent+' · '+first.finding:'Start a team review to check your saved workspace.'),box('flow',first?.action||'Execute starts a read-only review by 20 agents.'),link('/geo-merchant-ai-agents/actions.html','Review recommendations →'))));
  return
 }
 const search=n('input');search.placeholder='Find store, area or SKU';search.setAttribute('aria-label',search.placeholder);search.value=filter;
 const dropdown=select('Region',[['','All regions'],...Array.from(new Set(sites.map(s=>s.region)),r=>[r,r])],v=>{region=v;size=30;draw()});dropdown.value=region;
 const output=box('');root.append(line(h('Location portfolio'),search,dropdown,btn('＋  Add location',plus)),output);
 search.oninput=()=>{filter=search.value;size=30;draw()};
 function draw(){
  const list=sites.filter(s=>(!region||s.region===region)&&[s.name,s.sku,s.area].join(' ').toLowerCase().includes(filter.toLowerCase()));
  const curr=list.find(s=>s.id===active)||list[0];
  output.replaceChildren();
  if(!curr){output.append(p('No matching locations. Change the region or search.'));return}
  const pins=box('mapboard');
  const scale=(v,key)=>{const values=list.map(s=>s[key]),low=Math.min(...values),high=Math.max(...values);return high===low?50:9+82*(v-low)/(high-low)};
  const focus=id=>{active=id;size=Math.max(size,list.findIndex(s=>s.id===id)+1);draw();output.querySelector('[data-focus] button')?.focus({preventScroll:true})};
  list.forEach((s,i)=>{
   const b=textBtn(i+1,()=>focus(s.id));b.classList.add('site-pin');b.title=s.name;b.setAttribute('aria-label',s.name);b.setAttribute('aria-pressed',s===curr);
   b.style.left=scale(s.lng,'lng')+'%';b.style.top=100-scale(s.lat,'lat')+'%';pins.append(b)
  });
  const maps=link('https://www.google.com/maps/search/?api=1&query='+curr.lat+','+curr.lng,'Google Maps ↗');maps.target='_blank';maps.rel='noopener noreferrer';
  const mapMode=sub('Relative coordinates / north up');
  config.then(c=>{
    if(!c.maps_key?.trim()||!pins.isConnected)return;
    mapMode.append(textBtn('Load Google Maps',async()=>{
      mapMode.textContent='Opening map...';
      try{
        const {maps}=await loadGoogleMaps(c.maps_key);
        if(!pins.isConnected)return;
        const center={lat:curr.lat,lng:curr.lng};
        pins.replaceChildren();
        const map=new maps.Map(pins,{center,zoom:14,mapTypeControl:false});
        const bounds=new maps.LatLngBounds();
        for(const s of list){
          const point=new maps.LatLng(s.lat,s.lng);
          bounds.extend(point);
          map.data.add({geometry:point,properties:{key:s.id}});
        }
        if(list.length>1)map.fitBounds(bounds);
        map.data.addListener('click',event=>focus(event.feature.getProperty('key')));
        mapMode.replaceChildren(textBtn('Relative coordinates',draw))
      }catch{mapMode.textContent='Map unavailable. Use the location link.'}
    }))
  }).catch(()=>{});
  const detail=panel(line(h(curr.name),n('span',score(curr)+'% health','badge')),p(curr.region+' · '+curr.area),p(curr.sku+' · '+curr.stock+' in store / '+curr.online+' online'),
    box('flow',issues(curr).join(' ')||'All four checks passed.'),p(curr.hours||'Hours missing'),sub('Updated '+stamp(curr.updated)),line(textBtn('Edit location',()=>editor('site',curr)),maps));
  const visible=list.slice(0,size);
  const records=table(['Select','Location','Region','SKU','Stock','Online','Health'],visible.map((s,i)=>{
    const c=n('input');c.type='checkbox';c.checked=selected.has(s.id);c.setAttribute('aria-label','Select '+s.name);
    c.onchange=()=>{c.checked?selected.add(s.id):selected.delete(s.id);bulk()};
    return [c,textBtn((i+1)+'  '+s.name,()=>focus(s.id)),s.region,s.sku,s.stock,s.online,score(s)+'%']
  }));
  const row=records.querySelector('tbody').rows[visible.indexOf(curr)];if(row)row.dataset.focus='';
  const findings=box('');
  function bulk(){
    const chosen=list.filter(s=>selected.has(s.id));
    findings.replaceChildren();
    if(chosen.length)findings.append(add(n('details'),n('summary','Listing & inventory checks · '+chosen.length+' selected'),...chosen.map(s=>p(s.name+' — '+(issues(s).join(' ')||'No issues found.')))))
  }
  bulk();
  output.append(box('split',panel(line(h('Coverage'),mapMode),pins),detail),
   panel(line(h(list.length+(list.length===1?' location':' locations')),textBtn('Select filtered',()=>{selected=new Set(list.map(s=>s.id));draw()}),textBtn('Clear',()=>{selected.clear();draw()})),findings,records,
   size<list.length?textBtn('Show 30 more',()=>{size+=30;draw()}):sub('Health checks cover hours, website, stock agreement and reorder level.')))
 }
 draw()
}
function campaigns(){
 const list=ads.filter(a=>!channel||a.channel===channel).sort((a,b)=>b.day.localeCompare(a.day));
 const picker=select('Channel',[['','All channels'],...Array.from(new Set(ads.map(s=>s.channel)),r=>[r,r])],v=>{channel=v;render()});picker.value=channel;
 root.append(line(h('Local advertising'),picker,sites.length?btn('＋  Record results',()=>editor('ad')):link('/geo-merchant-ai-agents/','Add a portfolio location →')));
 if(!list.length){root.append(panel(h('Measure the return on local ads'),p('Enter daily spend, attributed revenue, clicks and store visits. Results stay separate by currency and channel.'),link('/geo-merchant-ai-agents/twin.html','Model a budget change →')));return}
 for(const currency of new Set(list.map(a=>a.currency))){
  const group=list.filter(a=>a.currency===currency),sum=k=>group.reduce((a,b)=>a+b[k],0);
  const ratio=a=>(a.revenue/a.spend).toFixed(2)+'×';
  root.append(tiles([['Spend · '+currency,sum('spend').toFixed(2),'Reported total'],['Revenue',sum('revenue').toFixed(2),'Attributed · '+currency],['Ad return',ratio({revenue:sum('revenue'),spend:sum('spend')}),'Revenue / spend'],['Store visits',sum('visits'),sum('clicks')+' clicks']]));
  const weak=group.filter(x=>x.spend>x.revenue);
  root.append(panel(h(currency+' · Daily reports'),box('flow',weak.length?weak.length+' entries returned less revenue than ad spend. Verify attribution windows before shifting budget.':'Compare contribution after costs before raising budgets.'),
    table(['Date','Store','Channel','Spend','Revenue','Return','Visits'],group.map(a=>[textBtn(a.day,()=>editor('ad',a)),data.sites[a.site].name,a.channel,a.spend,a.revenue,ratio(a),a.visits]))))
 }
}
function actions(){
 const run=latest();
 if(!run){root.append(panel(h('Start with a workspace review'),p('Select Execute to generate your first recommendation queue.'),link('/geo-merchant-ai-agents/merchant.html','Check your listing →')));return}
 const choices=select('Filter results',[['','All findings'],['needs_input','Needs input'],['completed','Completed'],['failed','Failed']],v=>{roleFilter=v;render()});choices.value=roleFilter;
 root.append(line(h('Workspace review · '+stamp(run.started)),choices,link('/geo-merchant-ai-agents/activity.html#'+run.id,'Full trace →')),p('Feedback records your decision. Publishing, payments and price changes are disabled.'));
 const list=box('stack');root.append(list);
 for(const r of run.reviews.filter(r=>!roleFilter||r.status===roleFilter)){
  const note=data.feedback?.[run.id+'-'+r.key];
  const status=p(note?.choice||'Awaiting feedback');status.setAttribute('role','status');
  const buttons=line(status);
  for(const choice of ['Useful','Dismissed','Adopted'])buttons.append(textBtn(choice,async()=>{
    const scroll=window.scrollY;
    try{await save({run:run.id,role:r.key,choice});window.scrollTo(0,scroll)}catch(e){status.textContent=e.message}
  }));
  const why=add(n('details'),n('summary','Why this recommendation?'),p(r.source+' · '+r.finding),p(r.check||'Skill unavailable'),sub(r.skill+' / '+r.duration+' ms · Read-only'),line(link('/geo-merchant-ai-agents/activity.html?role='+r.key+'#'+run.id,'Inspect agent trace →'),link(r.link,'Open relevant tool →')));
  list.append(panel(line(h(r.agent),n('span',r.status.replace('_',' '),'badge')),p(r.action),why,buttons))
 }
 if(!list.childElementCount)list.append(p('No findings in this category.'))
}
function quality(){
 const list=reviews(),all=list.flatMap(r=>r.reviews);
 const votes=feedback.filter(f=>list.some(r=>r.id===f.run));
 root.append(tiles([['Team reviews',list.length,'Recent trace window'],['Completion',pct(all.filter(r=>r.status==='completed').length,all.length),'Completed checks / all'],['Positive feedback',pct(votes.filter(v=>v.choice!=='Dismissed').length,votes.length),votes.length+' responses'],['Adoption',pct(votes.filter(v=>v.choice==='Adopted').length,votes.length),'Self-reported / rated']]));
 if(!list.length){root.append(panel(h('No team reviews yet'),p('Select Execute to establish a baseline.')));return}
 const compare=box('duo');
 function report(r){
  const rows=r.reviews,ok=rows.filter(x=>x.status==='completed').length;
  const track=box('track',box(''));track.firstChild.style.width=pct(ok,rows.length);
  return panel(h(stamp(r.started)),sub(r.kind+' · '+r.duration+' ms'),track,p(ok+' completed · '+rows.filter(x=>x.status==='failed').length+' failed'),p(rows.filter(x=>x.source&&x.check).length+' checks with both a source and a skill rule.'),link('/geo-merchant-ai-agents/activity.html#'+r.id,'Inspect trace →'))
 }
 [0,1].forEach(i=>{
  const selectRun=select('Comparison '+(i+1),list.map(r=>[r.id,stamp(r.started)+' · '+r.id.slice(0,6)]),id=>card.replaceChildren(report(list.find(r=>r.id===id))));
  selectRun.selectedIndex=Math.min(i,list.length-1);
  const card=box('',report(list[selectRun.selectedIndex]));compare.append(box('stack',selectRun,card))
 });
 root.append(line(h('Compare saved runs'),link('/geo-merchant-ai-agents/actions.html','Rate recommendations →')),compare,p('Source coverage measures documentation. It does not establish accuracy or business impact.'),
  panel(h('Specialist outcomes'),table(['Agent','Checks','Complete','Missing input','Failures','Mean time'],Array.from(new Set(all.map(r=>r.agent)),agent=>{
   const rows=all.filter(r=>r.agent===agent);
   return [agent,rows.length,...['completed','needs_input','failed'].map(k=>rows.filter(r=>r.status===k).length),(rows.reduce((a,r)=>a+r.duration,0)/rows.length).toFixed(1)+' ms']
  }))))
}
function render(){
 root.replaceChildren();sites=Object.values(data.sites||{});window.merchantSites=sites;
 ads=Object.values(data.ads||{});feedback=Object.values(data.feedback||{});
 ({portfolio,campaigns,actions,quality})[page]()
}
async function load(){
 try{[data,runs]=await Promise.all([api('portfolio'),page==='campaigns'?[]:api('traces')]);render()}
 catch(e){root.replaceChildren(panel(h('Workspace unavailable'),p(e.message),line(link('/geo-merchant-ai-agents/merchant.html','Open workspace'),textBtn('Retry',load))))}
}
window.addEventListener('mv-finished',load);
load()
