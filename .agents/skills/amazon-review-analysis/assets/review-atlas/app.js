(() => {
  const data=window.REVIEW_DATA;
  const totalReviews=data.reviews.length;
  const allThemeMentions=data.reviews.reduce((n,r)=>n+r.groups.positive.length+r.groups.negative.length,0);
  const scope=`${data.asins.length} 个 ASIN 的 ${totalReviews.toLocaleString('zh-CN')} 条文字评论`;
  document.title=`Amazon 评论洞察 · ${data.asins.length} 个 ASIN`;
  document.getElementById('topbarNote').textContent=`${data.marketplace||'Amazon'} · 本地离线报告`;
  document.getElementById('heroScope').textContent=`从 ${data.asins.length} 个 ASIN 的评论原文提取好评与差评主题、使用情境、地点、购买理由和人群线索。点击任何一行，即可查看命中的原评论与标红依据。`;
  document.getElementById('sourceChip').textContent=`数据源：${data.source||'当前评论工作簿'}`;
  document.getElementById('methodScope').textContent=`分析范围为 ${scope}。分类从评论标题和正文原文提取；一条评论可命中多个不同分类，同一分类在一条评论中只计一次。`;
  document.getElementById('methodDenominator').textContent=`好评分析只包含 4–5 星评论，差评分析只包含 1–3 星评论。两组主题的名称和主题提及次数应与工作簿「评论分析合集」一致；组内占比以对应星级组的主题提及总次数为分母。全部主题占比以 ${allThemeMentions.toLocaleString('zh-CN')} 次主题提及为分母。其他维度的占比以当前筛选评论条数为分母。`;
  const qs=new URLSearchParams(location.search);
  const groups=[
    {id:'experience',name:'产品体验',dimensions:['positive','negative']},
    {id:'usage',name:'使用情境',dimensions:['scene','place']},
    {id:'decision',name:'购买与需求',dimensions:['motivation','need']},
    {id:'persona',name:'用户画像',dimensions:['role','occupation','age','gender']}
  ];
  let dimension=data.dimensions[qs.get('dim')]?qs.get('dim'):'scene';
  const asinSelect=document.getElementById('asinFilter');
  const starSelect=document.getElementById('starFilter');
  const groupTabs=document.getElementById('groupTabs');
  const dimensionTabs=document.getElementById('dimensionTabs');
  const categoryList=document.getElementById('categoryList');
  const dialog=document.getElementById('methodDialog');
  const options=[['all','全部 ASIN'],...data.asins.map(x=>[x,x])];
  for(const [value,label] of options){const option=document.createElement('option');option.value=value;option.textContent=label;asinSelect.append(option)}
  asinSelect.value=options.some(x=>x[0]===qs.get('asin'))?qs.get('asin'):'all';
  starSelect.value=['all','high','low'].includes(qs.get('star'))?qs.get('star'):'all';
  let explorationStar=dimension==='positive'||dimension==='negative'?'all':starSelect.value;
  const recentDimension=Object.fromEntries(groups.map(g=>[g.id,g.dimensions[0]]));
  const initialGroup=groups.find(g=>g.dimensions.includes(dimension));
  if(initialGroup)recentDimension[initialGroup.id]=dimension;
  const percent=(n,d)=>d?`${(n/d*100).toFixed(1)}%`:'0.0%';
  const isTheme=()=>dimension==='positive'||dimension==='negative';
  const activeGroup=()=>groups.find(g=>g.dimensions.includes(dimension))||groups[0];
  function enforceStar(){if(isTheme()){starSelect.value=dimension==='positive'?'high':'low';starSelect.disabled=true}else starSelect.disabled=false}
  function selectDimension(id){
    const leavingTheme=isTheme();
    if(!leavingTheme)explorationStar=starSelect.value;
    dimension=id;
    recentDimension[activeGroup().id]=id;
    if(leavingTheme&&!isTheme())starSelect.value=explorationStar;
    enforceStar();syncUrl();render();
  }
  const filtered=()=>data.reviews.filter(r=>(asinSelect.value==='all'||r.asin===asinSelect.value)&&(starSelect.value==='all'||(starSelect.value==='high'?r.star>=4:r.star<=3)));
  function metric(label,value,sub){const div=document.createElement('div');div.className='metric';const l=document.createElement('div');l.className='label';l.textContent=label;const strong=document.createElement('strong');strong.textContent=value;const small=document.createElement('small');small.textContent=sub;div.append(l,strong,small);return div}
  function render(){
    enforceStar();
    const reviews=filtered(),base=reviews.length,meta=data.dimensions[dimension];
    const explicit=reviews.filter(r=>r.groups[dimension].some(h=>h.id!=='unknown'&&h.id!=='其他或未明确具体类型')).length;
    const mentionTotal=reviews.reduce((n,r)=>n+r.groups[dimension].length,0);
    const denominator=isTheme()?mentionTotal:base;
    const metrics=document.getElementById('metrics');metrics.replaceChildren(
      metric(isTheme()?'当前星级组评论':'当前评论样本',base.toLocaleString('zh-CN'),'来自当前报告的评论数据'),
      metric('当前 ASIN 范围',new Set(reviews.map(r=>r.asin)).size,'切换右侧筛选器查看单品'),
      metric(isTheme()?'主题提及总次数':'本维度有明确证据',(isTheme()?mentionTotal:explicit).toLocaleString('zh-CN'),isTheme()?'与合集表同一多标签口径':`${percent(explicit,base)} 的当前评论有可定位原文`),
      metric(isTheme()?'未命中具体主题':'本维度未说明',(base-explicit).toLocaleString('zh-CN'),isTheme()?'归入「其他或未明确具体类型」':'不依据姓名、被提及对象的年龄或产品类型猜测')
    );
    document.getElementById('dimensionSubtitle').textContent=meta.subtitle;
    const currentGroup=activeGroup();
    groupTabs.replaceChildren();
    for(const group of groups){const tab=document.createElement('button');tab.type='button';tab.className='group-tab'+(group.id===currentGroup.id?' active':'');tab.textContent=group.name;tab.setAttribute('aria-current',group.id===currentGroup.id?'true':'false');tab.addEventListener('click',()=>selectDimension(recentDimension[group.id]));groupTabs.append(tab)}
    dimensionTabs.replaceChildren();
    for(const id of currentGroup.dimensions){const tab=document.createElement('button');tab.type='button';tab.className='tab'+(id===dimension?' active':'');tab.textContent=data.dimensions[id].title;tab.setAttribute('aria-current',id===dimension?'true':'false');tab.addEventListener('click',()=>selectDimension(id));dimensionTabs.append(tab)}
    document.getElementById('coverage').replaceChildren();
    const cov=document.getElementById('coverage');const strong=document.createElement('strong');strong.textContent=isTheme()?`主题提及 ${mentionTotal.toLocaleString('zh-CN')} 次`:`证据覆盖 ${percent(explicit,base)}`;cov.append(strong,document.createTextNode(isTheme()?` · ${base} 条${dimension==='positive'?'好评':'差评'}中，${explicit} 条命中具体主题；一条评论可以命中多个主题。`:` · ${explicit} / ${base} 条评论可归到本维度明确分类；${base-explicit} 条未说明。`));
    const counts=new Map();for(const r of reviews)for(const h of r.groups[dimension])counts.set(h.id,(counts.get(h.id)||0)+1);
    const items=meta.items.filter(i=>counts.get(i.id)).map(i=>({...i,count:counts.get(i.id)}));
    if(!isTheme())items.sort((a,b)=>b.count-a.count);
    if(!isTheme()&&counts.get('unknown'))items.push({id:'unknown',name:'未说明 / 无明确证据',description:'评论没有直接写出这个维度的信息，不作推测。',count:counts.get('unknown')});
    document.getElementById('footnote').textContent=isTheme()?'组内占比 = 该主题命中评论数 ÷ 当前 ASIN 范围及星级组的主题提及总次数。各主题组内占比合计约 100%（小数四舍五入）；全部 ASIN 时，同名主题的数量与「评论分析合集」一致。':'占比 = 命中该分类的评论数 ÷ 当前筛选条件下的评论总数。一个评论可能命中多个分类，所以各分类占比相加不一定是 100%。未说明单列显示。';
    categoryList.replaceChildren();
    for(const item of items){
      const a=document.createElement('a');a.className='category-row'+(item.id==='unknown'||item.id==='其他或未明确具体类型'?' unknown':'');a.href=`detail.html?dim=${encodeURIComponent(dimension)}&cat=${encodeURIComponent(item.id)}&asin=${encodeURIComponent(asinSelect.value)}&star=${encodeURIComponent(starSelect.value)}`;
      const left=document.createElement('div');const name=document.createElement('div');name.className='cat-name';name.textContent=item.name;const desc=document.createElement('div');desc.className='cat-desc';desc.textContent=isTheme()&&asinSelect.value==='all'?`${item.description} 全部主题占比 ${percent(item.count,allThemeMentions)}。`:item.description;left.append(name,desc);
      const right=document.createElement('div');right.className='cat-value';const track=document.createElement('div');track.className='bar-track';const fill=document.createElement('div');fill.className='bar-fill';fill.style.width=`${denominator?Math.max(0.4,item.count/denominator*100):0}%`;track.append(fill);const cnt=document.createElement('span');cnt.className='cat-count';cnt.textContent=`${item.count} 条`;const pct=document.createElement('span');pct.className='pct';pct.textContent=percent(item.count,denominator);const arrow=document.createElement('span');arrow.className='chevron';arrow.textContent='›';right.append(track,cnt,pct,arrow);a.append(left,right);categoryList.append(a);
    }
  }
  function syncUrl(){const u=new URL(location.href);u.searchParams.set('dim',dimension);u.searchParams.set('asin',asinSelect.value);u.searchParams.set('star',starSelect.value);history.replaceState(null,'',u)}
  asinSelect.addEventListener('change',()=>{syncUrl();render()});starSelect.addEventListener('change',()=>{if(!isTheme())explorationStar=starSelect.value;syncUrl();render()});
  document.getElementById('methodBtn').addEventListener('click',()=>dialog.showModal());document.getElementById('closeMethod').addEventListener('click',()=>dialog.close());dialog.addEventListener('click',e=>{if(e.target===dialog)dialog.close()});
  render();
})();
