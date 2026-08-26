#!/usr/bin/env python3
"""校验 Amazon 关键词关系树工作簿的结构、格式和真实父级规则。"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

from openpyxl import load_workbook

HEADERS = ["关键词", "中文翻译", "ABA排名", "月搜索量", "词根", "一级词", "二级词", "三级词", "四级词", "需求标签", "关系状态"]
DASHES = str.maketrans({"‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-", "−": "-", "﹘": "-", "﹣": "-", "－": "-"})


def norm(value):
    text = unicodedata.normalize("NFKC", str(value or "")).translate(DASHES)
    return re.sub(r"[\s\u00a0\u2000-\u200b\u202f\u205f\u3000]+", " ", text).strip().lower()


def is_red(cell):
    return cell.fill.fgColor.rgb in {"00FFC7CE", "FFFFC7CE"}


def main():
    parser = argparse.ArgumentParser(description="校验 Amazon 关键词关系树工作簿。")
    parser.add_argument("workbook", type=Path, help="待校验的 Excel 工作簿")
    parser.add_argument("--sheet", default="关键词库", help="主工作表名称")
    parser.add_argument("--roots", nargs="*", default=[], help="用户已确认的正式词根")
    parser.add_argument("--expected-count", type=int, help="预期关键词总数")
    parser.add_argument("--pre-root", action="store_true", help="按词根确认前工作簿规则校验")
    args = parser.parse_args()
    wb = load_workbook(args.workbook, read_only=False, data_only=False)
    if args.sheet not in wb.sheetnames:
        raise SystemExit(f"缺少工作表：{args.sheet}")
    ws = wb[args.sheet]
    issues = []
    if [ws.cell(1, c).value for c in range(1, 12)] != HEADERS:
        issues.append("主表表头名称或顺序不正确")
    rows = list(ws.iter_rows(min_row=2, max_col=11, values_only=True))
    keys = [norm(row[0]) for row in rows]
    key_set = set(keys)
    if args.expected_count is not None and len(rows) != args.expected_count:
        issues.append(f"关键词行数 {len(rows)} 不等于预期数量 {args.expected_count}")
    if len(keys) != len(key_set):
        issues.append("标准化后仍存在重复关键词")
    roots = {norm(x) for x in args.roots}
    related_keys = {
        norm(ws.cell(row_index, 1).value)
        for row_index in range(2, ws.max_row + 1)
        if not any(is_red(ws.cell(row_index, c)) for c in range(1, 12))
    }
    red_count = 0
    status_counts = {}
    for row_index in range(2, ws.max_row + 1):
        values = [ws.cell(row_index, c).value for c in range(1, 12)]
        fills = [is_red(ws.cell(row_index, c)) for c in range(1, 12)]
        if any(fills):
            red_count += 1
            if not all(fills): issues.append(f"第 {row_index} 行未整行标红")
            if tuple(values[4:]) != ("/", "/", "/", "/", "/", "/", "/"):
                issues.append(f"第 {row_index} 行为不相关词，但仍参与了后续分类")
            continue
        if args.pre_root:
            if tuple(values[4:]) != ("/", "/", "/", "/", "/", "/", "/"):
                issues.append(f"第 {row_index} 行在词根确认前已经填写分类字段")
            continue
        root = norm(values[4]) if values[4] != "/" else "/"
        if root != "/" and roots and root not in roots:
            issues.append(f"第 {row_index} 行使用了未确认词根：{values[4]}")
        for value in values[4:8]:
            if value != "/" and norm(value) not in key_set:
                issues.append(f"第 {row_index} 行出现第一列不存在的虚构父级：{value}")
            elif value != "/" and norm(value) not in related_keys:
                issues.append(f"第 {row_index} 行使用了不相关关键词作为父级：{value}")
        gap = False
        for value in values[5:9]:
            if value == "/": gap = True
            elif gap: issues.append(f"第 {row_index} 行存在层级断层")
        status_counts[str(values[10])] = status_counts.get(str(values[10]), 0) + 1
        if values[10] == "/": issues.append(f"第 {row_index} 行属于相关词，但缺少关系状态")
    table_filters = [table.autoFilter.ref for table in ws.tables.values() if table.autoFilter]
    if not ws.auto_filter.ref and not table_filters:
        issues.append("主表未启用筛选")
    if ws.freeze_panes != "A2":
        issues.append("未冻结第一行")
    for row in rows:
        if isinstance(row[2], str) and row[2] != "/": issues.append("存在以文本格式保存的 ABA排名")
        if isinstance(row[3], str) and row[3] != "/": issues.append("存在以文本格式保存的月搜索量")
    result = {"工作簿": str(args.workbook), "关键词行数": len(rows), "标准化唯一数": len(key_set), "标红行数": red_count, "关系状态统计": status_counts, "问题": issues, "是否通过": not issues}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if not issues else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
