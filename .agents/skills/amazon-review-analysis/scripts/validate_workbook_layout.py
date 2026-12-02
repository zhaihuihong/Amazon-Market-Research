"""核对完整评论报告的工作表命名与总结页固定结构。只读。"""
import re
import sys
from pathlib import Path

from openpyxl import load_workbook

if len(sys.argv) != 2:
    raise SystemExit('用法：python validate_workbook_layout.py <工作簿.xlsx>')
path = Path(sys.argv[1])
w = load_workbook(path, read_only=False, data_only=True)
errors = []
def check(condition, message):
    if not condition:
        errors.append(message)

core = ['评论分析总结', '评论分析合集', '评论分析']
check(w.sheetnames[:3] == core, f'前三张表应为 {core}，实际为 {w.sheetnames[:3]}')
has_entry = len(w.sheetnames) > 3 and w.sheetnames[3] == '可视化入口'
asin_names = w.sheetnames[4 if has_entry else 3:]
check(bool(asin_names), '缺少 ASIN 评论明细表')
check(all(re.fullmatch(r'[A-Z0-9]{10}', x) for x in asin_names), 'ASIN 表名应为完整 10 位 ASIN')
if errors:
    print('\n'.join(errors), file=sys.stderr)
    raise SystemExit(1)

summary = w['评论分析总结']
aggregate = w['评论分析合集']
comparison = w['评论分析']
sections = ['一、整体数据概览', '二、核心结论', '三、好评排行', '四、差评排行', '五、核心功能正反对照', '六、建议与验证优先级']
positions = []
for heading in sections:
    found = [r for r in range(1, summary.max_row+1) if str(summary.cell(r, 1).value or '').startswith(heading)]
    check(len(found) == 1, f'总结页区块缺失或重复：{heading}')
    if found:
        positions.append(found[0])
check(positions == sorted(positions), '总结页区块顺序不正确')

rank_headers = ['排名','主题 / 问题类型','主题提及次数','组内占比','涉及 ASIN','业务解读']
aggregate_headers = ['星级组','排名','主题 / 问题类型','主题提及次数','全部主题占比','组内占比','涉及 ASIN 数']
agg_header = next((r for r in range(1, aggregate.max_row+1) if aggregate.cell(r,1).value == '星级组'), None)
check(agg_header is not None, '合集页缺少主题表头')
if agg_header:
    actual=[aggregate.cell(agg_header,c).value for c in range(1,8)]
    check(actual == aggregate_headers, f'合集页表头不一致：{actual}')

agg = {'positive':{},'negative':{}}
for r in range((agg_header or 0)+1,aggregate.max_row+1):
    kind=aggregate.cell(r,1).value
    group='positive' if str(kind).startswith('好评') else 'negative' if str(kind).startswith('差评') else None
    name=aggregate.cell(r,3).value
    if group and isinstance(name,str):
        agg[group][name]=(aggregate.cell(r,4).value,aggregate.cell(r,7).value)

for heading,group in [('三、好评排行','positive'),('四、差评排行','negative')]:
    start=next((r for r in positions if str(summary.cell(r,1).value).startswith(heading)),None)
    if start is None:
        continue
    actual=[summary.cell(start+1,c).value for c in range(1,7)]
    check(actual == rank_headers, f'{heading}六列表头不一致：{actual}')
    check(summary.cell(start,1).fill.fgColor.rgb == 'FF17365D', f'{heading}区块标题缺少深蓝底色')
    check(summary.cell(start+1,1).fill.fgColor.rgb == 'FFEAF2FB', f'{heading}表头缺少浅蓝底色')
    row=start+2
    count=0
    while row<=summary.max_row and summary.cell(row,2).value is not None:
        rank,name,mentions,share,asin_count,note=[summary.cell(row,c).value for c in range(1,7)]
        check(isinstance(name,str) and bool(name), f'{heading} 第 {row} 行缺少主题名')
        check(isinstance(mentions,(int,float)), f'{heading} 第 {row} 行主题提及次数应为数值')
        check(isinstance(share,(int,float)) and 0<=share<=1, f'{heading} 第 {row} 行组内占比应为数值百分比')
        check(isinstance(asin_count,(int,float)), f'{heading} 第 {row} 行涉及 ASIN 应为数值')
        check(isinstance(note,str) and bool(note), f'{heading} 第 {row} 行缺少业务解读')
        if name == '其他或未明确具体类型':
            check(rank == '—', f'{heading} 的其他类不应占可归因排名')
        if name in agg[group]:
            check(mentions == agg[group][name][0], f'{heading} 的 {name} 次数与合集不符')
            check(asin_count == agg[group][name][1], f'{heading} 的 {name} 涉及 ASIN 数与合集不符')
        else:
            errors.append(f'{heading} 的 {name} 不在合集页')
        count+=1
        row+=1
    check(count == len(agg[group]), f'{heading} 类别数 {count} 与合集 {len(agg[group])} 不一致')

for col,width in {'A':17,'B':32,'C':16,'D':19,'E':16,'F':66}.items():
    actual=summary.column_dimensions[col].width
    check(actual is not None and abs(actual-width)<=1, f'总结页 {col} 列宽应约为 {width}，实际 {actual}')
check(comparison['A5'].value == '指标 / 排名', '评论分析页 A5 应为「指标 / 排名」')
check([comparison.cell(5,c).value for c in range(2,2+len(asin_names))] == asin_names, '评论分析页 ASIN 列头与明细页不一致')

detail_headers=['序号','评论星级','评论日期','评论标题（原文）','评论正文（原文）','评论中文翻译','评论人','已验证购买','变体规格','有用票数','图片数','图片链接','视频数','接口页码']
for asin in asin_names:
    actual=[w[asin].cell(7,c).value for c in range(1,15)]
    check(actual == detail_headers, f'{asin} 明细列名或顺序不一致')
if has_entry:
    check(bool(w['可视化入口']['B5'].hyperlink), '可视化入口 B5 缺少 HTML 链接')

if errors:
    print('工作簿结构校验失败：\n'+'\n'.join(errors[:40]),file=sys.stderr)
    raise SystemExit(1)
print(f'工作簿结构通过：{len(asin_names)} 个 ASIN，6 个总结区块，两组排行各 {len(agg["positive"])} / {len(agg["negative"])} 类。')
