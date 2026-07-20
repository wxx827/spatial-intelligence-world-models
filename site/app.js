
const state={all:[],filtered:[],shown:0,page:60,resources:[],supplemental:[],topics:{}};
const $=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const rv=p=>(p&&p.review)?p.review:{};
async function boot(){
  const papersEl=$('papers');
  if(papersEl)papersEl.innerHTML='<div class="empty">正在加载论文数据（约 6 MB），请稍候…</div>';
  let data;
  try{
    const resp=await fetch('data/papers.json',{cache:'no-cache'});
    if(!resp.ok)throw new Error('HTTP '+resp.status);
    data=await resp.json();
  }catch(err){
    if(papersEl)papersEl.innerHTML='<div class="empty">数据加载失败：'+esc(err&&err.message)+'<br>请检查网络后刷新页面。</div>';
    return;
  }
  try{
    state.all=data.papers||[];
    state.resources=data.resources||[];
    state.supplemental=data.supplemental||[];
    state.topics=data.topic_labels||{};
    fill('topic',Object.keys(state.topics).map(v=>[v,state.topics[v]]));
    fill('year',[...new Set(state.all.map(p=>p.year).filter(Boolean))].sort((a,b)=>b-a).map(x=>[x,x]));
    fill('kind',[...new Set(state.all.map(p=>rv(p).paper_kind).filter(Boolean))].sort().map(x=>[x,x]));
    ['query','topic','year','kind','access','sort'].forEach(id=>{const el=$(id);if(el)el.addEventListener(id==='query'?'input':'change',apply)});
    const more=$('more');if(more)more.onclick=()=>{state.shown+=state.page;render()};
    const dlg=$('detail');if(dlg){const c=dlg.querySelector('.close');if(c)c.onclick=()=>dlg.close()}
    renderResources();renderSupplemental();apply();renderStats();
  }catch(err){
    if(papersEl)papersEl.innerHTML='<div class="empty">页面渲染出错：'+esc(err&&err.message)+'</div>';
  }
}
function fill(id,items){const el=$(id);if(!el)return;for(const pair of items){const o=document.createElement('option');o.value=pair[0];o.textContent=pair[1];el.appendChild(o)}}
function apply(){
  const q=$('query').value.trim().toLowerCase(),topic=$('topic').value,year=$('year').value,kind=$('kind').value,access=$('access').value;
  state.filtered=state.all.filter(p=>{
    const r=rv(p);
    const hay=[p.title,(p.authors||[]).join(' '),p.abstract,p.venue,r.chinese_intro,r.method,r.contributions].join(' ').toLowerCase();
    return(!q||q.split(/\s+/).every(t=>hay.includes(t)))&&(!topic||p.category===topic)&&(!year||String(p.year)===year)&&(!kind||r.paper_kind===kind)&&(!access||(p.arxiv_id||p.doi||p.pdf_url||p.url));
  });
  const sort=$('sort').value;
  state.filtered.sort((a,b)=>sort==='citations'?((b.citation_count||0)-(a.citation_count||0)):sort==='score'?((b.score||0)-(a.score||0)):((b.year||0)-(a.year||0)||(b.score||0)-(a.score||0)));
  state.shown=state.page;render();
}
function render(){
  $('resultCount').textContent=`${state.filtered.length.toLocaleString()} 条结果`;
  const rows=state.filtered.slice(0,state.shown);
  $('papers').innerHTML=rows.length?rows.map(card).join(''):'<div class="empty">没有匹配结果，请调整检索条件。</div>';
  document.querySelectorAll('[data-detail]').forEach(b=>b.onclick=()=>openDetail(state.all.find(p=>p.stable_id===b.dataset.detail)));
  $('more').style.display=state.shown<state.filtered.length?'block':'none';
}
function card(p){
  const r=rv(p),topic=state.topics[p.category]||p.category;
  const link=p.arxiv_id?`https://arxiv.org/abs/${esc(p.arxiv_id)}`:p.doi?`https://doi.org/${esc(p.doi)}`:p.url;
  return `<article class="paper"><div><span class="tag">${esc(topic)}</span><span class="tag kind">${esc(r.paper_kind||p.publication_type||'paper')}</span></div><h3>${esc(p.title)}</h3><div class="meta">${esc(p.year||'年份未知')} · ${esc(p.venue||p.source)} · 引用 ${p.citation_count||0}</div><p class="intro">${esc(r.chinese_intro||p.abstract||'暂无介绍')}</p><div class="actions"><button class="primary" data-detail="${esc(p.stable_id)}">查看介绍</button>${link?`<a href="${esc(link)}" target="_blank">来源</a>`:''}</div></article>`;
}
function openDetail(p){
  if(!p)return;
  const r=rv(p),topic=state.topics[p.category]||p.category;
  const section=(title,text)=>`<section class="detail-section"><h4>${title}</h4><p>${esc(text||'摘要未说明')}</p></section>`;
  $('detailBody').innerHTML=`<div><span class="tag">${esc(topic)}</span><span class="tag kind">${esc(r.paper_kind||'paper')}</span></div><h2 class="detail-title">${esc(p.title)}</h2><p class="meta">${esc((p.authors||[]).join(', '))}<br>${esc(p.year||'')} · ${esc(p.venue||p.source)} · 引用 ${p.citation_count||0}</p>${section('中文定位',r.chinese_intro)}${section('研究问题',r.research_problem)}${section('核心方法',r.method)}${section('主要贡献',r.contributions)}${section('数据集与评测',r.datasets_metrics)}${section('局限与待核查项',r.limitations)}${section(`证据摘录（${r.evidence_level||'metadata'}）`,r.evidence_excerpt)}<div class="actions">${p.arxiv_id?`<a class="primary" href="https://arxiv.org/abs/${esc(p.arxiv_id)}" target="_blank">arXiv</a>`:''}${p.doi?`<a href="https://doi.org/${esc(p.doi)}" target="_blank">DOI</a>`:''}${r.project_url?`<a href="${esc(r.project_url)}" target="_blank">项目页</a>`:''}${r.code_url?`<a href="${esc(r.code_url)}" target="_blank">代码</a>`:''}</div>`;
  const dlg=$('detail');
  if(dlg.showModal)dlg.showModal();else dlg.setAttribute('open','');
}
function renderStats(){
  const links=state.all.filter(p=>p.arxiv_id||p.doi||p.pdf_url||p.url).length,latest=state.all.filter(p=>(p.year||0)>=2024).length;
  $('stats').innerHTML=[['论文',state.all.length],['可访问来源',links],['2024–2026',latest],['主题',Object.keys(state.topics).length]].map(pair=>`<div class="stat"><strong>${Number(pair[1]).toLocaleString()}</strong><span>${pair[0]}</span></div>`).join('');
}
function renderResources(){
  $('resources').innerHTML=state.resources.map(r=>`<article class="resource"><span class="tag kind">${esc(r.kind)}</span><h3><a href="${esc(r.url)}" target="_blank">${esc(r.title)}</a></h3><p class="meta">${esc(r.organization)} · ${r.year}</p><p>${esc(r.description||'用于综述背景与产业脉络，不计入论文数量。')}</p></article>`).join('');
}
function renderSupplemental(){
  $('supplemental').innerHTML=state.supplemental.map(p=>{
    const topic=state.topics[p.category]||p.category,link=p.doi?`https://doi.org/${p.doi}`:p.url;
    return `<article class="paper"><div><span class="tag">${esc(topic)}</span><span class="tag kind">未发现开放PDF</span></div><h3>${esc(p.title)}</h3><div class="meta">${esc(p.year||'')} · ${esc(p.venue||p.source)} · 引用 ${p.citation_count||0}</div><p class="intro">${esc(p.abstract||'当前仅收录题录信息，请通过出版页查看摘要和访问方式。')}</p><div class="actions"><a class="primary" href="${esc(link)}" target="_blank">出版页 / DOI</a></div></article>`;
  }).join('');
}
boot();
