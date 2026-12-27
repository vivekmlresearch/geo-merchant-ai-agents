import '/geo-merchant-ai-agents/material.js';
const root=document.documentElement;
const nav=document.querySelector('.mv-links'), bar=document.querySelector('.mv-wrap');
const pages=[
 ['/geo-merchant-ai-agents/', 'Control tower','M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z'],
 ['/geo-merchant-ai-agents/merchant.html','Workspace','M3 10l2-7h14l2 7q-2 4-6 0-3 4-6 0-3 4-6 0M5 13v8h14v-8M10 21v-5h4v5'],
 ['/geo-merchant-ai-agents/cities.html','Maps & Earth','M3 5l6-3 6 3 6-3v17l-6 3-6-3-6 3zM9 2v17m6-14v17'],
 ['/geo-merchant-ai-agents/campaigns.html','Campaigns','M3 9h5l12-6v16L8 14H3Z M8 9v5l2 7H6l-2-7'],
 ['/geo-merchant-ai-agents/flow.html','Agent flow','M9 3h6v5H9zM2 16h6v5H2zM16 16h6v5h-6zM12 8v4M5 16v-4h14v4','New'],
 ['/geo-merchant-ai-agents/actions.html','Recommendations','M12 2Q13 11 22 12Q13 13 12 22Q11 13 2 12Q11 11 12 2Z'],
 ['/geo-merchant-ai-agents/twin.html','Decision lab','M8 2h8M10 2v7L3 21h18L14 9V2M7 15h10'],
 ['/geo-merchant-ai-agents/chat.html','Ask agents','M3 4h18v14H9l-6 4zM8 9h8M8 13h5'],
 ['/geo-merchant-ai-agents/live.html','Live operations','M2 12h5l3-8 4 16 3-8h5'],
 ['/geo-merchant-ai-agents/activity.html','AI traceability','M5 7a2 2 0 1 1 .1 0M5 7v11h10M19 7a2 2 0 1 1 .1 0M19 7v4H5M19 20a2 2 0 1 1 .1 0'],
 ['/geo-merchant-ai-agents/quality.html','Evaluation','M3 3v18h18M7 16l4-6 4 3 6-9'],
 ['/geo-merchant-ai-agents/metrics.html','Agent metrics','M12 2l9 7-3 11H6L3 9zM12 7l4 3-1 5H9l-1-5z'],
 ['/geo-merchant-ai-agents/about.html','About tech stack','M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5']
];
export function make(tag,text='',cls=''){
 const el=document.createElement(tag);el.className=cls;el.textContent=text;return el
}
export function link(href,label){const a=make('a',label);a.href=href;return a}
export function icon(d){
 const ns='http://www.w3.org/2000/svg',s=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');
 s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');s.classList.add('glyph');p.setAttribute('d',d);s.append(p);return s
}
const mode=nav.querySelector('#mode'),logout=nav.querySelector('#logout');
nav.replaceChildren();nav.setAttribute('role','navigation');nav.setAttribute('aria-label','Main');
const here=location.pathname.replace('/geo-merchant-ai-agents/index.html','/geo-merchant-ai-agents/');
pages.forEach(([href,label,d,tag],i)=>{
 if([0,4,9].includes(i))nav.append(make('small',({0:'Business',4:'Intelligence',9:'Oversight'})[i]));
 const a=link(href,label);a.prepend(icon(d));if(tag)a.append(make('b',tag,'nav-tag'));if(href===here)a.setAttribute('aria-current','page');nav.append(a)
});
for(const kept of [mode,logout])if(kept)nav.append(kept);
const command=make('button','Search or ask Merchant AI…','command');
command.prepend(icon('M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l7 7'));command.append(make('kbd','Ctrl K'));
command.setAttribute('aria-label','Search or ask Merchant AI');
const menu=make('md-icon-button','','menu-toggle'),theme=make('md-icon-button');
menu.append(icon('M3 6h18M3 12h18M3 18h18'));menu.setAttribute('aria-label','Navigation');
function drawer(open){
 root.classList.toggle('nav-open',open);menu.setAttribute('aria-expanded',String(open));
}
drawer(false);
menu.onclick=()=>{drawer(!root.classList.contains('nav-open'));if(root.classList.contains('nav-open'))nav.querySelector('a')?.focus()};
function apply(){
 const dark=localStorage.getItem('ma-theme')==='dark';
 root.dataset.theme=dark?'dark':'light';
 theme.setAttribute('aria-label',dark?'Use light theme':'Use dark theme');
 theme.replaceChildren(icon(dark?'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1':'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z'));
 root.classList.toggle('dense',localStorage.getItem('ma-density')==='compact');
}
theme.onclick=()=>{localStorage.setItem('ma-theme',root.dataset.theme==='dark'?'light':'dark');apply()};apply();
bar.prepend(menu);bar.insertBefore(command,nav);bar.insertBefore(theme,nav);
const palette=make('dialog','','palette'),field=make('input'),results=make('div');
field.placeholder='Find a page, location, SKU or ask a question';field.setAttribute('aria-label',field.placeholder);
palette.setAttribute('aria-label','Command palette');palette.append(field,results);document.body.append(palette);
function search(){
 const query=field.value.trim(),q=query.toLowerCase();
 results.replaceChildren();
 if(query)results.append(link('/geo-merchant-ai-agents/chat.html#ask='+encodeURIComponent(query),'Ask agents · '+query));
 for(const [href,label] of pages)if(label.toLowerCase().includes(q))results.append(link(href,label));
 for(const site of window.merchantSites||[])if([site.name,site.area,site.sku,site.region].join(' ').toLowerCase().includes(q)){
  const a=link('/geo-merchant-ai-agents/?site='+site.id,site.name+' · '+site.sku);results.append(a)
 }
 const density=make('button',root.classList.contains('dense')?'Use comfortable spacing':'Use compact spacing');
 density.onclick=()=>{localStorage.setItem('ma-density',root.classList.contains('dense')?'normal':'compact');apply();palette.close()};
 results.append(density)
}
field.oninput=search;field.onkeydown=e=>{if(e.key==='Enter')results.firstChild?.click()};
command.onclick=()=>{search();palette.showModal();field.focus()};
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&root.classList.contains('nav-open')){drawer(false);menu.focus()}
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!document.querySelector('dialog[open]')){e.preventDefault();command.click()}
});
document.addEventListener('click',e=>{if(!bar.contains(e.target))drawer(false)});
const main=document.querySelector('main');
if(main){main.id||='merchant-content';main.tabIndex=-1;const skip=link('#'+main.id,'Skip to content');skip.className='skip';document.body.prepend(skip)}
