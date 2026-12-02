import fs from 'node:fs/promises';

const path=process.argv[2];
if(!path){console.error('用法：node validate_page_data.mjs <data.js>');process.exit(2)}
const source=await fs.readFile(path,'utf8');
const trimmed=source.trim();
const assignment=trimmed.match(/^window\.REVIEW_DATA\s*=\s*([\s\S]*);\s*$/);
if(!assignment)throw new Error('data.js 必须为 window.REVIEW_DATA = {...};');
const data=JSON.parse(assignment[1]);
const ids=['positive','negative','scene','place','motivation','need','role','occupation','age','gender'];
const errors=[];
const fail=(message)=>{if(errors.length<30)errors.push(message)};
if(!Array.isArray(data.asins)||!data.asins.length||new Set(data.asins).size!==data.asins.length)fail('asins 必须是非空、无重复的数组');
if(!Array.isArray(data.reviews))fail('reviews 必须是数组');
if(data.reviewCount!==data.reviews?.length)fail(`reviewCount 与 reviews.length 不一致：${data.reviewCount} / ${data.reviews?.length}`);
const known={};
for(const id of ids){
  const dim=data.dimensions?.[id];
  if(!dim||!Array.isArray(dim.items)){fail(`缺少维度 ${id} 或 items`);continue}
  const keys=dim.items.map(x=>x.id);
  if(new Set(keys).size!==keys.length)fail(`${id} 的类别 id 重复`);
  known[id]=new Set(keys);
}
if(data.dimensions?.role?.title!=='评论者角色')fail('role 的导航标题必须为「评论者角色」');
const reviewIds=new Set();
const counts=Object.fromEntries(ids.map(id=>[id,new Map()]));
for(const r of data.reviews||[]){
  if(!r.id||reviewIds.has(r.id))fail(`评论 id 缺失或重复：${r.id}`);
  reviewIds.add(r.id);
  if(!data.asins?.includes(r.asin))fail(`${r.id} 的 ASIN 不在 asins 中`);
  if(!Number.isInteger(r.star)||r.star<1||r.star>5)fail(`${r.id} 的 star 不是 1–5`);
  for(const field of ['title','body','translation','author','date'])if(typeof r[field]!=='string')fail(`${r.id} 的 ${field} 必须是字符串`);
  if(typeof r.verified!=='boolean')fail(`${r.id} 的 verified 必须是布尔值`);
  for(const id of ids){
    const hits=r.groups?.[id];
    if(!Array.isArray(hits)){fail(`${r.id}/${id} 缺少 groups 数组`);continue}
    const expectedTheme=id==='positive'&&r.star>=4||id==='negative'&&r.star<=3;
    const oppositeTheme=(id==='positive'||id==='negative')&&!expectedTheme;
    if(oppositeTheme&&hits.length)fail(`${r.id}/${id} 出现在错误星级组`);
    if(!oppositeTheme&&!hits.length)fail(`${r.id}/${id} 缺少类别或 unknown`);
    const seen=new Set();
    for(const hit of hits){
      if(seen.has(hit.id))fail(`${r.id}/${id}/${hit.id} 重复`);
      seen.add(hit.id);
      if(!known[id]?.has(hit.id)&&!(id!=='positive'&&id!=='negative'&&hit.id==='unknown'))fail(`${r.id}/${id}/${hit.id} 未在维度 items 定义`);
      if((hit.id==='unknown'||hit.id==='其他或未明确具体类型')&&hits.length!==1)fail(`${r.id}/${id} 的未分类标签与具体标签混用`);
      if(hit.field==null){
        if(hit.id!=='unknown'&&hit.id!=='其他或未明确具体类型')fail(`${r.id}/${id}/${hit.id} 缺少原文标红位置`);
      }else{
        const text=r[hit.field];
        if(!['title','body'].includes(hit.field)||typeof text!=='string'||!Number.isInteger(hit.start)||!Number.isInteger(hit.end)||hit.start<0||hit.end<=hit.start||text.slice(hit.start,hit.end)!==hit.evidence)fail(`${r.id}/${id}/${hit.id} 原文索引或 evidence 不一致`);
      }
      counts[id].set(hit.id,(counts[id].get(hit.id)||0)+1);
    }
  }
}
for(const id of ['positive','negative'])for(const item of data.dimensions?.[id]?.items||[])if(Number.isInteger(item.workbookCount)&&item.workbookCount!==counts[id].get(item.id))fail(`${id}/${item.id} 与 workbookCount 不一致`);
if(errors.length){console.error(`数据校验失败，显示前 ${errors.length} 项：\n${errors.join('\n')}`);process.exit(1)}
console.log(JSON.stringify({reviews:data.reviews.length,asins:data.asins.length,positiveMentions:[...counts.positive.values()].reduce((a,b)=>a+b,0),negativeMentions:[...counts.negative.values()].reduce((a,b)=>a+b,0),dimensions:ids.length}));
