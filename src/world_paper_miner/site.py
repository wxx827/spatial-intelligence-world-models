from __future__ import annotations

import json
from pathlib import Path

from .config import Settings
from .db import Catalog
from .exports import select_supplemental_links
from .summarizer import TOPIC_ZH


INDEX_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>空间智能世界模型论文库</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <header class="hero">
    <div class="eyebrow">SPATIAL INTELLIGENCE REVIEW LIBRARY</div>
    <h1>空间智能世界模型<br>综述语料库</h1>
    <p>从三维重建到可交互世界，从空间推理到具身智能。论文、证据和综述线索集中检索。</p>
    <div class="stats" id="stats"></div>
  </header>
  <main>
    <section class="controls">
      <label class="search"><span>检索</span><input id="query" placeholder="标题、作者、方法、中文介绍…" autofocus></label>
      <label>主题<select id="topic"><option value="">全部主题</option></select></label>
      <label>年份<select id="year"><option value="">全部年份</option></select></label>
      <label>类型<select id="kind"><option value="">全部类型</option></select></label>
      <label>状态<select id="access"><option value="">全部</option><option value="pdf">本地 PDF</option><option value="oa">开放链接</option></select></label>
      <label>排序<select id="sort"><option value="newest">最新优先</option><option value="score">相关性</option><option value="citations">引用数</option></select></label>
    </section>
    <div class="result-head"><h2>论文</h2><span id="resultCount"></span></div>
    <section id="papers" class="grid"></section>
    <button id="more" class="more">加载更多</button>
    <section class="resources">
      <div class="result-head"><h2>近期重要论文链接</h2><span>2022–2026 · 未发现开放 PDF，仅提供合法来源链接</span></div>
      <div id="supplemental" class="grid"></div>
    </section>
    <section class="resources">
      <div class="result-head"><h2>项目与观点资料</h2><span>不计入论文数量</span></div>
      <div id="resources" class="resource-grid"></div>
    </section>
  </main>
  <dialog id="detail"><button class="close" aria-label="关闭">×</button><div id="detailBody"></div></dialog>
  <script src="app.js"></script>
</body>
</html>
"""


STYLE_CSS = """
:root{--ink:#18221d;--muted:#647068;--paper:#f5f2e9;--card:#fffdf7;--line:#d9d6ca;--accent:#ca4f2e;--green:#1f6850}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"Segoe UI","Microsoft YaHei",sans-serif}
.hero{padding:72px max(6vw,24px) 54px;background:linear-gradient(130deg,#173c30,#10281f);color:#f7f2e6;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;width:430px;height:430px;border:1px solid #ffffff28;border-radius:50%;right:-80px;top:-190px;box-shadow:0 0 0 75px #ffffff08,0 0 0 150px #ffffff05}
.eyebrow{font:600 12px/1.2 Consolas,monospace;letter-spacing:.18em;color:#e99a76}.hero h1{font-family:Georgia,"STSong",serif;font-size:clamp(42px,7vw,84px);line-height:1.04;margin:16px 0 20px;letter-spacing:-.04em}
.hero p{max-width:720px;color:#d3ded7;font-size:18px;line-height:1.7}.stats{display:flex;gap:28px;margin-top:34px;flex-wrap:wrap}.stat strong{display:block;font:700 28px/1 Georgia,serif}.stat span{font-size:12px;color:#adc1b5}
main{width:min(1500px,92vw);margin:0 auto;padding:38px 0 80px}.controls{display:grid;grid-template-columns:minmax(260px,2fr) repeat(5,minmax(120px,1fr));gap:12px;padding:18px;background:#fff8;border:1px solid var(--line);position:sticky;top:0;z-index:4;backdrop-filter:blur(14px)}
label{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em}input,select{display:block;width:100%;margin-top:7px;padding:11px;border:1px solid var(--line);background:var(--card);color:var(--ink);font-size:14px}.result-head{display:flex;align-items:end;justify-content:space-between;margin:38px 0 15px;border-bottom:1px solid var(--line)}.result-head h2{font:600 28px Georgia,serif;margin:0 0 9px}.result-head span{color:var(--muted);font-size:13px;margin-bottom:10px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.paper{background:var(--card);border:1px solid var(--line);padding:22px;min-height:290px;display:flex;flex-direction:column;transition:.2s}.paper:hover{transform:translateY(-3px);box-shadow:0 12px 30px #18221d12;border-color:#b6b0a0}.tag{display:inline-flex;padding:4px 7px;background:#e6eee8;color:var(--green);font-size:11px;font-weight:700;margin:0 5px 5px 0}.tag.kind{background:#f2e5dd;color:#9b4028}.paper h3{font:600 20px/1.35 Georgia,"STSong",serif;margin:10px 0}.meta{color:var(--muted);font-size:12px}.intro{font-size:13px;line-height:1.7;color:#3f4a43;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}.actions{margin-top:auto;padding-top:15px;display:flex;gap:8px}.actions button,.actions a,.more{border:1px solid var(--ink);padding:8px 12px;background:transparent;color:var(--ink);text-decoration:none;cursor:pointer;font-size:12px}.actions .primary{background:var(--ink);color:white}.more{display:block;margin:28px auto;padding:12px 32px}.resources{margin-top:70px}.resource-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.resource{border-top:3px solid var(--accent);background:var(--card);padding:18px}.resource a{color:var(--ink)}dialog{width:min(860px,92vw);max-height:90vh;border:0;padding:0;background:var(--card);box-shadow:0 25px 90px #0006}dialog::backdrop{background:#08110dc9}.close{position:sticky;float:right;top:12px;margin:12px;border:0;background:var(--ink);color:white;border-radius:50%;width:36px;height:36px;font-size:22px;cursor:pointer}#detailBody{padding:48px}.detail-title{font:600 34px/1.25 Georgia,"STSong",serif}.detail-section{border-top:1px solid var(--line);padding-top:15px;margin-top:20px}.detail-section h4{color:var(--accent);margin:0 0 8px}.detail-section p{line-height:1.75;white-space:pre-wrap}.empty{grid-column:1/-1;padding:60px;text-align:center;color:var(--muted)}
@media(max-width:1050px){.controls{grid-template-columns:repeat(3,1fr)}.search{grid-column:span 3}.grid{grid-template-columns:repeat(2,1fr)}.resource-grid{grid-template-columns:repeat(2,1fr)}}@media(max-width:650px){.hero{padding-top:46px}.controls{position:static;grid-template-columns:1fr 1fr}.search{grid-column:span 2}.grid,.resource-grid{grid-template-columns:1fr}#detailBody{padding:28px}.paper{min-height:0}}
"""


APP_JS = """
const state={all:[],filtered:[],shown:0,page:60,resources:[],supplemental:[],topics:{}};
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function boot(){
  const data=await fetch('data/papers.json').then(r=>r.json());
  state.all=data.papers;state.resources=data.resources;state.supplemental=data.supplemental||[];state.topics=data.topic_labels;
  fill('topic',Object.entries(state.topics).map(([v,l])=>[v,l]));
  fill('year',[...new Set(state.all.map(p=>p.year).filter(Boolean))].sort((a,b)=>b-a).map(x=>[x,x]));
  fill('kind',[...new Set(state.all.map(p=>p.review?.paper_kind).filter(Boolean))].sort().map(x=>[x,x]));
  ['query','topic','year','kind','access','sort'].forEach(id=>$(id).addEventListener(id==='query'?'input':'change',apply));
  $('more').onclick=()=>{state.shown+=state.page;render()};
  $('detail').querySelector('.close').onclick=()=>$('detail').close();
  renderResources();renderSupplemental();apply();renderStats();
}
function fill(id,items){for(const [value,label] of items){const o=document.createElement('option');o.value=value;o.textContent=label;$(id).appendChild(o)}}
function apply(){
  const q=$('query').value.trim().toLowerCase(),topic=$('topic').value,year=$('year').value,kind=$('kind').value,access=$('access').value;
  state.filtered=state.all.filter(p=>{
    const hay=[p.title,p.authors?.join(' '),p.abstract,p.venue,p.review?.chinese_intro,p.review?.method,p.review?.contributions].join(' ').toLowerCase();
    return(!q||q.split(/\\s+/).every(t=>hay.includes(t)))&&(!topic||p.category===topic)&&(!year||String(p.year)===year)&&(!kind||p.review?.paper_kind===kind)&&(!access||(access==='pdf'?p.pdf_path:p.pdf_url));
  });
  const sort=$('sort').value;
  state.filtered.sort((a,b)=>sort==='citations'?(b.citation_count-a.citation_count):sort==='score'?(b.score-a.score):((b.year||0)-(a.year||0)||b.score-a.score));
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
  const r=p.review||{},topic=state.topics[p.category]||p.category;
  return `<article class="paper"><div><span class="tag">${esc(topic)}</span><span class="tag kind">${esc(r.paper_kind||p.publication_type||'paper')}</span></div><h3>${esc(p.title)}</h3><div class="meta">${esc(p.year||'年份未知')} · ${esc(p.venue||p.source)} · 引用 ${p.citation_count||0}</div><p class="intro">${esc(r.chinese_intro||p.abstract||'暂无介绍')}</p><div class="actions"><button class="primary" data-detail="${esc(p.stable_id)}">查看介绍</button>${p.pdf_path?`<a href="../${encodeURI(p.pdf_path)}" target="_blank">PDF</a>`:''}${p.url?`<a href="${esc(p.url)}" target="_blank">来源</a>`:''}</div></article>`;
}
function openDetail(p){
  const r=p.review||{},topic=state.topics[p.category]||p.category;
  const section=(title,text)=>`<section class="detail-section"><h4>${title}</h4><p>${esc(text||'摘要未说明')}</p></section>`;
  $('detailBody').innerHTML=`<div><span class="tag">${esc(topic)}</span><span class="tag kind">${esc(r.paper_kind||'paper')}</span></div><h2 class="detail-title">${esc(p.title)}</h2><p class="meta">${esc((p.authors||[]).join(', '))}<br>${esc(p.year||'')} · ${esc(p.venue||p.source)} · 引用 ${p.citation_count||0}</p>${section('中文定位',r.chinese_intro)}${section('研究问题',r.research_problem)}${section('核心方法',r.method)}${section('主要贡献',r.contributions)}${section('数据集与评测',r.datasets_metrics)}${section('局限与待核查项',r.limitations)}${section(`证据摘录（${r.evidence_level||'metadata'}）`,r.evidence_excerpt)}<div class="actions">${p.pdf_path?`<a class="primary" href="../${encodeURI(p.pdf_path)}" target="_blank">打开本地 PDF</a>`:''}${p.arxiv_id?`<a href="https://arxiv.org/abs/${esc(p.arxiv_id)}" target="_blank">arXiv</a>`:''}${p.doi?`<a href="https://doi.org/${esc(p.doi)}" target="_blank">DOI</a>`:''}${r.project_url?`<a href="${esc(r.project_url)}" target="_blank">项目页</a>`:''}${r.code_url?`<a href="${esc(r.code_url)}" target="_blank">代码</a>`:''}</div>`;
  $('detail').showModal();
}
function renderStats(){
  const pdf=state.all.filter(p=>p.pdf_path).length,latest=state.all.filter(p=>(p.year||0)>=2024).length;
  $('stats').innerHTML=[['论文',state.all.length],['本地 PDF',pdf],['2024–2026',latest],['主题',Object.keys(state.topics).length]].map(([l,v])=>`<div class="stat"><strong>${Number(v).toLocaleString()}</strong><span>${l}</span></div>`).join('');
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
"""


def build_site(catalog: Catalog, settings: Settings) -> Path:
    site_dir = settings.root / "site"
    data_dir = site_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    reviews = catalog.review_map()
    papers = []
    for paper in catalog.papers("status='accepted'"):
        item = paper.as_dict() | {"stable_id": paper.stable_id}
        if item.get("pdf_path"):
            item["pdf_path"] = item["pdf_path"].replace("\\", "/")
        review = reviews.get(paper.stable_id)
        item["review"] = review.as_dict() if review else None
        papers.append(item)
    payload = {
        "papers": papers,
        "supplemental": [
            paper.as_dict() | {"stable_id": paper.stable_id}
            for paper in select_supplemental_links(catalog.papers(), settings)
        ],
        "resources": catalog.resources(),
        "edges": catalog.edges(),
        "topic_labels": TOPIC_ZH,
    }
    (site_dir / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (site_dir / "style.css").write_text(STYLE_CSS, encoding="utf-8")
    (site_dir / "app.js").write_text(APP_JS, encoding="utf-8")
    (data_dir / "papers.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    return site_dir
