(() => {
  const data=window.REVIEW_DATA,qs=new URLSearchParams(location.search);
  const dimension=data.dimensions[qs.get('dim')]?qs.get('dim'):'scene';
  const meta=data.dimensions[dimension];
  const category=qs.get('cat')||'unknown';
  const item=meta.items.find(x=>x.id===category)||{id:'unknown',name:'未说明 / 无明确证据',description:'原评论没有直接写出这个维度的信息。'};
  const isTheme=dimension==='positive'||dimension==='negative';
  const asinSelect=document.getElementById('asinFilter'),starSelect=document.getElementById('starFilter');
  for(const [value,label] of [['all','全部 ASIN'],...data.asins.map(x=>[x,x])]){const option=document.createElement('option');option.value=value;option.textContent=label;asinSelect.append(option)}
  asinSelect.value=data.asins.includes(qs.get('asin'))?qs.get('asin'):'all';
  starSelect.value=['all','high','low'].includes(qs.get('star'))?qs.get('star'):'all';
  if(isTheme){starSelect.value=dimension==='positive'?'high':'low';starSelect.disabled=true}
  document.title=`${item.name} · 评论证据`;
  document.getElementById('detailDimension').textContent=meta.title.toUpperCase();
  document.getElementById('detailTitle').textContent=item.name;
  document.getElementById('detailDescription').textContent=item.description;
  document.getElementById('evidenceNote').textContent=category==='unknown'||category==='其他或未明确具体类型'?'本分类表示评论没有命中更具体的主题或维度，因此原文没有可标红的匹配词。':'红色标记是分类规则在标题或正文原文中命中的词句。它是可核查的依据，不代表整条评论的情绪或购买理由都与该词句相同。';
  let visible=20,current=[];
  const base=()=>data.reviews.filter(r=>(asinSelect.value==='all'||r.asin===asinSelect.value)&&(starSelect.value==='all'||(starSelect.value==='high'?r.star>=4:r.star<=3)));
  const matches=r=>r.groups[dimension].find(h=>h.id===category);
  function highlight(node,text,hit,field){
    if(!hit||hit.field!==field||hit.start==null){node.textContent=text||'（无正文）';return}
    node.append(document.createTextNode(text.slice(0,hit.start)));
    const mark=document.createElement('mark');mark.textContent=text.slice(hit.start,hit.end);node.append(mark,document.createTextNode(text.slice(hit.end)));
  }
  function card(r){
    const hit=matches(r),section=document.createElement('article');section.className='review-card';
    const metaLine=document.createElement('div');metaLine.className='review-meta';
    const avatar=document.createElement('span');avatar.className='avatar';avatar.textContent=(r.author||'?').trim().slice(0,1).toUpperCase();
    const author=document.createElement('span');author.className='author';author.textContent=r.author;
    metaLine.append(avatar,author);
    if(r.verified){const verified=document.createElement('span');verified.className='verified';verified.textContent='已验证购买';metaLine.append(verified)}
    const asin=document.createElement('span');asin.textContent=r.asin;const date=document.createElement('span');date.textContent=r.date;const star=document.createElement('span');star.className='star';star.textContent='★'.repeat(r.star)+'☆'.repeat(5-r.star);star.setAttribute('aria-label',`${r.star} 星`);metaLine.append(asin,date,star);
    const h=document.createElement('h3');highlight(h,r.title||'（无标题）',hit,'title');
    const original=document.createElement('p');original.className='original';highlight(original,r.body,hit,'body');
    const evidence=document.createElement('div');evidence.className='evidence-line';evidence.textContent=hit&&hit.evidence?`分类依据：${hit.evidence}`:'分类依据：未命中具体主题或未找到明确自述';
    const translation=document.createElement('div');translation.className='translation';const label=document.createElement('b');label.textContent='中文翻译';const txt=document.createElement('span');txt.textContent=r.translation||'未获取';translation.append(label,txt);
    section.append(metaLine,h,original,evidence,translation);return section;
  }
  function updateBack(){const href=`index.html?dim=${encodeURIComponent(dimension)}&asin=${encodeURIComponent(asinSelect.value)}&star=${encodeURIComponent(starSelect.value)}`;document.getElementById('backLink').href=href;document.getElementById('backTop').href=href}
  function render(reset=true){
    if(reset)visible=20;const all=base();current=all.filter(matches);
    document.getElementById('matchCount').textContent=`${current.length} 条评论`;
    const denominator=isTheme?all.reduce((n,r)=>n+r.groups[dimension].length,0):all.length;
    document.getElementById('matchShare').textContent=`${denominator?(current.length/denominator*100).toFixed(1):'0.0'}% ${isTheme?'组内主题占比':'提及占比'}`;
    document.getElementById('baseCount').textContent=isTheme?`分母：${denominator} 次当前星级组主题提及`:`分母：${all.length} 条当前筛选评论`;
    const list=document.getElementById('reviewList');list.replaceChildren();
    if(!current.length){const empty=document.createElement('div');empty.className='empty';empty.textContent='当前筛选条件下没有该分类的评论。';list.append(empty)}
    else for(const r of current.slice(0,visible))list.append(card(r));
    document.getElementById('loadMore').hidden=visible>=current.length;
    updateBack();
  }
  function change(){const u=new URL(location.href);u.searchParams.set('asin',asinSelect.value);u.searchParams.set('star',starSelect.value);history.replaceState(null,'',u);render()}
  asinSelect.addEventListener('change',change);starSelect.addEventListener('change',change);
  document.getElementById('loadMore').addEventListener('click',()=>{visible+=20;render(false)});
  render();
})();
