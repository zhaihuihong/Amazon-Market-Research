#!/usr/bin/env python3
"""识别 ABA、SIF、卖家精灵工作簿，并生成标准化关键词并集 JSON。

用法：
  python prepare_keyword_sources.py --input-dir ./data --output ./output/keywords.json
  python prepare_keyword_sources.py --aba ABA.xlsx --sif SIF.xlsx --seller seller.xlsx --output keywords.json
"""

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import OrderedDict
from pathlib import Path

from openpyxl import load_workbook

DASHES = str.maketrans({"‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-", "−": "-", "﹘": "-", "﹣": "-", "－": "-"})


def norm(value):
    text = unicodedata.normalize("NFKC", str(value or "")).translate(DASHES)
    return re.sub(r"[\s\u00a0\u2000-\u200b\u202f\u205f\u3000]+", " ", text).strip().lower()


def number(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def workbook_rows(path):
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield path.stem, list(csv.reader(stream))
        return
    wb = load_workbook(path, read_only=True, data_only=True)
    for ws in wb.worksheets:
        if ws.calculate_dimension() == "A1:A1":
            ws.reset_dimensions()
        yield ws.title, [list(row) for row in ws.iter_rows(values_only=True)]


def locate_header(rows, required_groups):
    for row_index, row in enumerate(rows[:50]):
        labels = {str(value).strip(): index for index, value in enumerate(row) if value is not None}
        if all(any(any(term.lower() in label.lower() for term in group) for label in labels) for group in required_groups):
            return row_index, labels
    return None, None


def find_col(labels, candidates):
    for candidate in candidates:
        for label, index in labels.items():
            if label.lower() == candidate.lower() or candidate.lower() in label.lower():
                return index
    return None


SCHEMAS = {
    "aba": {
        "required": [["搜索词", "search term", "keyword"], ["搜索频率排名", "search frequency rank"]],
        "keyword": ["搜索词", "search term", "关键词", "keyword"],
        "value": ["搜索频率排名", "search frequency rank"],
    },
    "sif": {
        "required": [["关键词", "keyword"], ["周搜索量", "weekly search volume"]],
        "keyword": ["关键词", "keyword"],
        "value": ["周搜索量", "weekly search volume"],
    },
    "seller": {
        "required": [["关键词", "keyword"], ["月搜索量", "monthly search volume"]],
        "keyword": ["关键词", "keyword"],
        "value": ["月搜索量", "monthly search volume"],
    },
}


def identify(path):
    matches = []
    for title, rows in workbook_rows(path):
        for source, schema in SCHEMAS.items():
            header_row, labels = locate_header(rows, schema["required"])
            if labels:
                matches.append((source, title, header_row, labels, rows))
    return matches


def extract(path, source):
    candidates = [item for item in identify(path) if item[0] == source]
    if not candidates:
        raise ValueError(f"{path}：未找到符合 {source} 数据特征的关键词工作表")
    if len(candidates) > 1:
        candidates.sort(key=lambda item: len(item[4]), reverse=True)
    _, title, header_row, labels, rows = candidates[0]
    schema = SCHEMAS[source]
    keyword_col = find_col(labels, schema["keyword"])
    value_col = find_col(labels, schema["value"])
    translation_col = find_col(labels, ["关键词翻译", "翻译", "translation"])
    data = OrderedDict()
    for row in rows[header_row + 1:]:
        if keyword_col >= len(row) or not row[keyword_col]:
            continue
        display = str(row[keyword_col]).strip()
        key = norm(display)
        data.setdefault(key, {
            "display": display,
            "value": number(row[value_col]) if value_col is not None and value_col < len(row) else None,
            "translation": str(row[translation_col]).strip() if translation_col is not None and translation_col < len(row) and row[translation_col] else None,
        })
    return data, {"文件": path.name, "工作表": title, "表头行": header_row + 1, "关键词数": len(data)}


def discover(input_dir, explicit):
    found = dict(explicit)
    for path in sorted(input_dir.glob("*.xlsx")):
        for source, *_ in identify(path):
            if source in found:
                continue
            found[source] = path
    missing = [name for name in SCHEMAS if name not in found]
    if missing:
        raise ValueError(f"缺少数据源：{', '.join(missing)}")
    return found


def main():
    parser = argparse.ArgumentParser(description="识别三类 Amazon 关键词数据源并生成标准化关键词并集。")
    parser.add_argument("--input-dir", type=Path, default=Path.cwd(), help="自动查找 Excel 文件的目录")
    parser.add_argument("--aba", type=Path, help="明确指定 ABA 工作簿")
    parser.add_argument("--sif", type=Path, help="明确指定 SIF 工作簿")
    parser.add_argument("--seller", type=Path, help="明确指定卖家精灵工作簿")
    parser.add_argument("--output", type=Path, required=True, help="输出 JSON 文件路径")
    args = parser.parse_args()
    explicit = {k: v for k, v in {"aba": args.aba, "sif": args.sif, "seller": args.seller}.items() if v}
    paths = discover(args.input_dir, explicit)
    extracted, meta = {}, {}
    for source, path in paths.items():
        extracted[source], meta[source] = extract(path, source)
    union = OrderedDict()
    for source in ("aba", "sif", "seller"):
        for key, item in extracted[source].items():
            union.setdefault(key, item["display"])
    records = []
    for key, display in union.items():
        weekly = extracted["sif"].get(key, {}).get("value")
        seller_monthly = extracted["seller"].get(key, {}).get("value")
        monthly = weekly * 4 if weekly is not None else seller_monthly
        rank = extracted["aba"].get(key, {}).get("value")
        if isinstance(rank, float) and rank.is_integer(): rank = int(rank)
        if isinstance(monthly, float) and monthly.is_integer(): monthly = int(monthly)
        records.append({
            "关键词": display, "标准化关键词": key, "ABA排名": rank, "月搜索量": monthly,
            "SIF周搜索量": weekly, "卖家精灵月搜索量": seller_monthly,
            "来源翻译": extracted["sif"].get(key, {}).get("translation") or extracted["seller"].get(key, {}).get("translation"),
            "数据来源": [name for name in ("aba", "sif", "seller") if key in extracted[name]],
        })
    payload = {"数据源信息": meta, "关键词并集数量": len(records), "关键词记录": records}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"输出文件": str(args.output), "关键词并集数量": len(records), "数据源信息": meta}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
