#!/usr/bin/env python3
"""
Stage 2: Extract multi-channel personal finance statements into standardized
intermediate CSVs with strict page-total and balance-continuity (0-break) checks.

Built-in extractors:
  - Alipay CSV (auto-encoding gb18030/utf-8-sig)
  - WeChat Pay XLSX / CSV
  - ICBC Electronic PDF (PyMuPDF rotation-aware watermark removal + page & balance checks)
  - BOC Statement PDF (PyMuPDF find_tables + reverse-chrono handling + 冲正 sign-fix + checks)
  - Unsupported PDFs/tables -> flagged as NEEDS_CUSTOM_ADAPTER with geometric preview
"""
import argparse
import csv
import json
import os
import re
from pathlib import Path

import openpyxl
import pandas as pd

SUPPORTED_EXTS = {".pdf", ".xlsx", ".xls", ".csv"}
SKIP_PATTERNS = ("~$", "个人财务整理总账", "_finance_dashboard")


def detect_csv_text(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "gb18030", "gbk", "utf-8"):
        try:
            return enc, raw.decode(enc)
        except Exception:
            continue
    return "utf-8-replace", raw.decode("utf-8", errors="replace")


def parse_money(val):
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).replace("¥", "").replace("￥", "").replace(",", "").replace("+", "").strip()
    if not s or s in ("-", "--", "nan", "None"):
        return 0.0
    return float(s)


def find_password(filename, pwd_map):
    if not pwd_map:
        return None
    if filename in pwd_map:
        return str(pwd_map[filename])
    for k, v in pwd_map.items():
        if k and k in filename:
            return str(v)
    return None


def extract_icbc_pdf(pdf_path, password=None):
    import fitz

    doc = fitz.open(pdf_path)
    if doc.needs_pass:
        ok_auth = doc.authenticate(password or "")
        if ok_auth <= 0:
            doc.close()
            raise PermissionError(f"Password required or invalid for {pdf_path.name}")

    header_names = [
        "交易日期", "账号", "储种", "序号", "币种", "钞汇",
        "摘要", "地区", "收入/支出金额", "余额", "对方户名", "对方账号", "渠道",
    ]

    p0_raw_text = doc[0].get_text("text")
    m_card = re.search(r"卡号\s*\d{6,}(\d{4})", p0_raw_text)
    card_tail = m_card.group(1) if m_card else "ICBC"
    m_holder = re.search(r"户名[：:]\s*(\S+)", p0_raw_text)
    holder_name = m_holder.group(1) if m_holder else ""

    all_recs = []
    page_checks = []

    for pno in range(len(doc)):
        page = doc[pno]
        d = page.get_text("dict")

        # Auto-detect normal text direction from the "交易日期" header line
        target_dir = None
        for b in d["blocks"]:
            if b["type"] != 0:
                continue
            for line in b["lines"]:
                ltxt = "".join(s["text"] for s in line["spans"]).strip()
                if ltxt == "交易日期":
                    target_dir = line["dir"]
                    break
            if target_dir is not None:
                break
        if target_dir is None:
            target_dir = (0.0, -1.0) if page.rotation in (90, 270) else (1.0, 0.0)

        tdx, tdy = target_dir
        is_rot90 = abs(tdx) < 0.1 and abs(tdy + 1.0) < 0.1

        # Filter lines matching normal table direction (eliminates diagonal watermarks!)
        lines = []
        for b in d["blocks"]:
            if b["type"] != 0:
                continue
            for line in b["lines"]:
                dx, dy = line["dir"]
                if abs(dx - tdx) > 0.05 or abs(dy - tdy) > 0.05:
                    continue
                ltxt = "".join(s["text"] for s in line["spans"]).strip()
                if not ltxt:
                    continue
                lines.append((line["bbox"], ltxt))

        page_text = "\n".join(x[1] for x in lines)
        m_cnt = re.search(r"本页交易笔数[：:]\s*(\d+)", page_text)
        m_out = re.search(r"本页支出算术合计[：:]\s*([\d,\.]+)", page_text)
        m_in = re.search(r"本页收入算术合计[：:]\s*([\d,\.]+)", page_text)
        exp_cnt = int(m_cnt.group(1)) if m_cnt else None
        exp_out = float(m_out.group(1).replace(",", "")) if m_out else None
        exp_in = float(m_in.group(1).replace(",", "")) if m_in else None

        # Unified coordinate transform so row_pos increases down rows and col_pos increases left->right
        def row_lo(bb):
            return bb[0] if is_rot90 else bb[1]

        def row_hi(bb):
            return bb[2] if is_rot90 else bb[3]

        def row_mid(bb):
            return (row_lo(bb) + row_hi(bb)) / 2.0

        def col_mid(bb):
            return -((bb[1] + bb[3]) / 2.0) if is_rot90 else ((bb[0] + bb[2]) / 2.0)

        header_col_centers = {}
        header_row_max = None
        for bbox, txt in lines:
            if txt in header_names:
                header_col_centers[txt] = col_mid(bbox)
                if txt == "交易日期":
                    header_row_max = row_hi(bbox)
        if len(header_col_centers) != 13:
            raise ValueError(f"ICBC page {pno + 1}: expected 13 headers, got {len(header_col_centers)}")

        footer_row_min = 99999.0
        for bbox, txt in lines:
            if any(k in txt for k in ("本页支出算术合计", "本页交易笔数", "本页收入算术合计", "下单时间", "第 ")):
                footer_row_min = min(footer_row_min, row_lo(bbox) - 2.0)

        centers = [header_col_centers[h] for h in header_names]
        for k in range(12):
            if not (centers[k] < centers[k + 1]):
                raise ValueError(f"ICBC page {pno + 1}: column centers out of order at {k}: {centers}")
        mids = [(centers[k] + centers[k + 1]) / 2.0 for k in range(12)]

        def get_col(cm):
            for k in range(12):
                if cm < mids[k]:
                    return k
            return 12

        body = []
        for bbox, txt in lines:
            rm = row_mid(bbox)
            cm = col_mid(bbox)
            if header_row_max + 1.0 < rm < footer_row_min:
                body.append((row_lo(bbox), row_hi(bbox), rm, cm, get_col(cm), txt))

        row_starts = sorted(
            [b for b in body if b[4] == 0 and re.match(r"^\d{4}-\d{2}-\d{2}$", b[5])],
            key=lambda z: z[0],
        )
        if exp_cnt is not None and len(row_starts) != exp_cnt:
            raise ValueError(f"ICBC page {pno + 1}: row_starts={len(row_starts)} != exp_cnt={exp_cnt}")

        row_bounds = []
        for i in range(len(row_starts)):
            r_lo = row_starts[i][0] - 2.5
            r_hi = (row_starts[i + 1][0] - 2.5) if i + 1 < len(row_starts) else footer_row_min
            row_bounds.append((r_lo, r_hi))

        page_recs = []
        for r_lo, r_hi in row_bounds:
            cell_items = [[] for _ in range(13)]
            for b_rlo, b_rhi, rm, cm, col_idx, txt in body:
                if r_lo <= rm < r_hi:
                    cell_items[col_idx].append((b_rlo, cm, txt))
            rec = {}
            for c_idx, h in enumerate(header_names):
                cell_items[c_idx].sort()
                if c_idx == 0:
                    rec[h] = " ".join(z[2] for z in cell_items[c_idx]).strip()
                else:
                    rec[h] = "".join(z[2] for z in cell_items[c_idx]).strip()
            amt = parse_money(rec["收入/支出金额"])
            bal = parse_money(rec["余额"])
            page_recs.append({
                "dt": rec["交易日期"],
                "date": rec["交易日期"][:10],
                "amount": amt,
                "balance": bal,
                "raw_type": rec["摘要"],
                "channel": rec["渠道"],
                "counterparty": rec["对方户名"],
                "desc": f"{rec['摘要']}-{rec['渠道']}".strip("-"),
                "currency": rec["币种"],
                "page": pno + 1,
            })

        got_in = sum(r["amount"] for r in page_recs if r["amount"] > 0)
        got_out = sum(abs(r["amount"]) for r in page_recs if r["amount"] < 0)
        ok = True
        if exp_cnt is not None and len(page_recs) != exp_cnt:
            ok = False
        if exp_in is not None and abs(got_in - exp_in) >= 0.02:
            ok = False
        if exp_out is not None and abs(got_out - exp_out) >= 0.02:
            ok = False
        page_checks.append({
            "page": pno + 1, "ok": ok, "rows": len(page_recs), "exp_rows": exp_cnt,
            "in": round(got_in, 2), "exp_in": exp_in, "out": round(got_out, 2), "exp_out": exp_out,
        })
        all_recs.extend(page_recs)

    doc.close()
    df = pd.DataFrame(all_recs)
    # Verify chronological order & balance continuity
    if len(df) >= 2 and str(df.iloc[0]["dt"]) > str(df.iloc[-1]["dt"]):
        df = df.iloc[::-1].reset_index(drop=True)

    breaks = []
    for i in range(1, len(df)):
        prev_b = float(df.loc[i - 1, "balance"])
        amt = float(df.loc[i, "amount"])
        cur_b = float(df.loc[i, "balance"])
        if abs((prev_b + amt) - cur_b) > 0.015:
            breaks.append({"row": i, "dt": df.loc[i, "dt"], "prev_bal": prev_b, "amt": amt, "bal": cur_b})

    meta = {
        "bank_code": "ICBC",
        "card_tail": card_tail,
        "account_id": f"ICBC_{card_tail}",
        "display_label": f"工行{card_tail}",
        "holder_name": holder_name,
        "rows": len(df),
        "bad_pages": [c for c in page_checks if not c["ok"]],
        "sign_fixes": [],
        "continuity_breaks": breaks,
        "date_min": str(df["dt"].min()) if len(df) else "",
        "date_max": str(df["dt"].max()) if len(df) else "",
    }
    return df, meta


def extract_boc_pdf(pdf_path, password=None):
    import fitz

    doc = fitz.open(pdf_path)
    if doc.needs_pass:
        if doc.authenticate(password or "") <= 0:
            doc.close()
            raise PermissionError(f"Password required or invalid for {pdf_path.name}")

    p0_text = doc[0].get_text("text")
    m_card = re.search(r"(?:借记卡号|卡号)[：:\s]*\d{6,}(\d{4})", p0_text)
    card_tail = m_card.group(1) if m_card else "BOC"
    m_holder = re.search(r"客户姓名[：:]\s*(\S+)", p0_text)
    holder_name = m_holder.group(1) if m_holder else ""

    cols = [
        "记账日期", "记账时间", "币别", "金额", "余额", "交易名称",
        "渠道", "网点名称", "附言", "对方账户名", "对方卡号/账号", "对方开户行",
    ]
    all_recs = []
    page_checks = []

    for pno in range(len(doc)):
        page = doc[pno]
        txt = page.get_text("text")
        m_rows = re.search(r"行数[：:]\s*(\d+)", txt)
        m_deb = re.search(r"借方发生数[：:]\s*([\d,\.]+)", txt)
        m_cre = re.search(r"贷方发生数[：:]\s*([\d,\.]+)", txt)
        exp_rows = int(m_rows.group(1)) if m_rows else None
        exp_deb = float(m_deb.group(1).replace(",", "")) if m_deb else 0.0
        exp_cre = float(m_cre.group(1).replace(",", "")) if m_cre else 0.0

        tabs = page.find_tables()
        page_recs = []
        for tab in tabs:
            for row in tab.extract():
                if row and row[0] and re.match(r"^\d{4}-\d{2}-\d{2}$", str(row[0]).strip()):
                    cleaned = [str(c).replace("\n", "").strip() if c is not None else "" for c in row]
                    if len(cleaned) == 12:
                        rec = dict(zip(cols, cleaned))
                        page_recs.append({
                            "dt": f"{rec['记账日期']} {rec['记账时间']}".strip(),
                            "date": rec["记账日期"],
                            "amount_raw": parse_money(rec["金额"]),
                            "amount": parse_money(rec["金额"]),
                            "balance": parse_money(rec["余额"]),
                            "raw_type": rec["交易名称"],
                            "channel": rec["渠道"],
                            "counterparty": rec["对方账户名"],
                            "desc": rec["附言"],
                            "currency": rec["币别"],
                            "page": pno + 1,
                        })
        ok = (exp_rows is None) or (len(page_recs) == exp_rows)
        page_checks.append({
            "page": pno + 1, "ok": ok, "rows": len(page_recs), "exp_rows": exp_rows,
            "exp_deb": exp_deb, "exp_cre": exp_cre,
        })
        all_recs.extend(page_recs)
    doc.close()

    df = pd.DataFrame(all_recs)
    # Normalize to chronological order (oldest -> newest)
    if len(df) >= 2 and str(df.iloc[0]["dt"]) > str(df.iloc[-1]["dt"]):
        df = df.iloc[::-1].reset_index(drop=True)

    sign_fixes = []
    breaks = []
    for i in range(1, len(df)):
        prev_b = float(df.loc[i - 1, "balance"])
        cur_b = float(df.loc[i, "balance"])
        raw_amt = float(df.loc[i, "amount_raw"])
        diff = round(cur_b - prev_b, 2)
        if abs(diff - raw_amt) > 0.015:
            if abs(diff + raw_amt) <= 0.015:
                df.loc[i, "amount"] = diff
                sign_fixes.append({
                    "row": i, "dt": df.loc[i, "dt"], "raw_type": df.loc[i, "raw_type"],
                    "raw_amt": raw_amt, "fixed_amt": diff,
                })
            else:
                breaks.append({
                    "row": i, "dt": df.loc[i, "dt"], "raw_type": df.loc[i, "raw_type"],
                    "prev_bal": prev_b, "raw_amt": raw_amt, "bal": cur_b, "diff": diff,
                })

    exp_deb_sum = round(sum(c["exp_deb"] for c in page_checks), 2)
    exp_cre_sum = round(sum(c["exp_cre"] for c in page_checks), 2)
    got_deb_sum = round(abs(df.loc[df["amount"] < 0, "amount"].sum()), 2) if len(df) else 0.0
    got_cre_sum = round(df.loc[df["amount"] > 0, "amount"].sum(), 2) if len(df) else 0.0
    totals_ok = bool(abs(exp_deb_sum - got_deb_sum) < 0.05 and abs(exp_cre_sum - got_cre_sum) < 0.05)

    df = df.drop(columns=["amount_raw"], errors="ignore")
    meta = {
        "bank_code": "BOC",
        "card_tail": card_tail,
        "account_id": f"BOC_{card_tail}",
        "display_label": f"中行{card_tail}",
        "holder_name": holder_name,
        "rows": len(df),
        "bad_pages": [c for c in page_checks if not c["ok"]],
        "totals_ok": totals_ok,
        "exp_debit": exp_deb_sum,
        "got_debit": got_deb_sum,
        "exp_credit": exp_cre_sum,
        "got_credit": got_cre_sum,
        "sign_fixes": sign_fixes,
        "continuity_breaks": breaks,
        "date_min": str(df["dt"].min()) if len(df) else "",
        "date_max": str(df["dt"].max()) if len(df) else "",
    }
    return df, meta


def extract_wechat(path):
    p = Path(path)
    if p.suffix.lower() == ".csv":
        _, text = detect_csv_text(p)
        lines = text.splitlines()
        hdr_idx = next(i for i, l in enumerate(lines) if l.startswith("交易时间"))
        raw_rows = list(csv.DictReader(lines[hdr_idx:]))
        data = [{k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in r.items() if k and k.strip()} for r in raw_rows if r.get("交易时间")]
    else:
        wb = openpyxl.load_workbook(p, data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        wb.close()
        hdr_idx = next(i for i, r in enumerate(all_rows) if r and str(r[0]).strip() == "交易时间")
        headers = [str(x).strip() if x is not None else "" for x in all_rows[hdr_idx]]
        data = []
        for r in all_rows[hdr_idx + 1:]:
            if r and r[0] is not None and str(r[0]).strip():
                data.append(dict(zip(headers, r)))

    norm = []
    for r in data:
        dt_str = pd.to_datetime(r["交易时间"]).strftime("%Y-%m-%d %H:%M:%S")
        amt_col = next((k for k in r.keys() if "金额" in k), "金额(元)")
        norm.append({
            "dt": dt_str,
            "date": dt_str[:10],
            "raw_type": str(r.get("交易类型", "")).strip(),
            "counterparty": str(r.get("交易对方", "")).strip(),
            "desc": str(r.get("商品", "")).strip(),
            "direction": str(r.get("收/支", "")).strip(),
            "amount": parse_money(r.get(amt_col, 0)),
            "pay_method": str(r.get("支付方式", "")).strip(),
            "status": str(r.get("当前状态", "")).strip(),
            "remark": str(r.get("备注", "")).strip(),
        })
    df = pd.DataFrame(norm)
    meta = {
        "account_id": "WECHAT",
        "display_label": "微信",
        "rows": len(df),
        "date_min": str(df["dt"].min()) if len(df) else "",
        "date_max": str(df["dt"].max()) if len(df) else "",
    }
    return df, meta


def extract_alipay(path):
    enc, text = detect_csv_text(path)
    lines = text.splitlines()
    head_text = "\n".join(lines[:25])
    m_holder = re.search(r"姓名[：:]\s*(\S+)", head_text)
    holder_name = m_holder.group(1) if m_holder else ""

    hdr_idx = next(i for i, l in enumerate(lines) if l.startswith("交易时间,"))
    reader = csv.DictReader(lines[hdr_idx:])
    norm = []
    for r in reader:
        clean = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in r.items() if k and k.strip()}
        if not clean.get("交易时间"):
            continue
        dt_str = pd.to_datetime(clean["交易时间"]).strftime("%Y-%m-%d %H:%M:%S")
        norm.append({
            "dt": dt_str,
            "date": dt_str[:10],
            "raw_type": str(clean.get("交易分类", "")).strip(),
            "counterparty": str(clean.get("交易对方", "")).strip(),
            "desc": str(clean.get("商品说明", "")).strip(),
            "direction": str(clean.get("收/支", "")).strip(),
            "amount": parse_money(clean.get("金额", 0)),
            "pay_method": str(clean.get("收/付款方式", "")).strip(),
            "status": str(clean.get("交易状态", "")).strip(),
            "remark": str(clean.get("备注", "")).strip(),
        })
    df = pd.DataFrame(norm)
    meta = {
        "account_id": "ALIPAY",
        "display_label": "支付宝",
        "encoding": enc,
        "holder_name": holder_name,
        "rows": len(df),
        "date_min": str(df["dt"].min()) if len(df) else "",
        "date_max": str(df["dt"].max()) if len(df) else "",
    }
    return df, meta


def collect_files(input_dir, files_arg):
    found = []
    if input_dir:
        p = Path(input_dir)
        for child in sorted(p.rglob("*")):
            if child.is_file() and child.suffix.lower() in SUPPORTED_EXTS:
                if not any(s in child.name for s in SKIP_PATTERNS):
                    found.append(child)
    if files_arg:
        for f in files_arg:
            found.append(Path(f))
    seen, uniq = set(), []
    for f in found:
        rp = str(f.resolve())
        if rp not in seen:
            seen.add(rp)
            uniq.append(f)
    return uniq


def detect_file_type(path, password=None):
    ext = path.suffix.lower()
    if ext == ".csv":
        _, text = detect_csv_text(path)
        head = "\n".join(text.splitlines()[:30])
        if "支付宝" in head or "交易时间,交易分类" in head:
            return "alipay"
        if "微信支付" in head or "交易时间,交易类型" in head:
            return "wechat"
        return "generic_csv"
    if ext in (".xlsx", ".xls"):
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        head_lines = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i >= 22:
                break
            head_lines.append(" ".join(str(x) for x in row if x is not None))
        wb.close()
        head = "\n".join(head_lines)
        if "微信支付" in head or ("交易时间" in head and "交易类型" in head):
            return "wechat"
        return "generic_xlsx"
    if ext == ".pdf":
        import fitz
        doc = fitz.open(path)
        if doc.needs_pass:
            if doc.authenticate(password or "") <= 0:
                doc.close()
                return "encrypted_pdf"
        t0 = doc[0].get_text("text") if len(doc) else ""
        doc.close()
        if "中国工商银行" in t0 or "工商银行" in t0:
            return "icbc_pdf"
        if "中国银行交易流水明细" in t0 or "中国银行" in t0:
            return "boc_pdf"
        return "unknown_pdf"
    return "unknown"


def main():
    parser = argparse.ArgumentParser(description="Extract multi-channel statements with 0-break verification.")
    parser.add_argument("--input-dir", help="Directory containing statement files.")
    parser.add_argument("--files", nargs="*", help="Explicit list of statement files.")
    parser.add_argument("--out-dir", required=True, help="Output directory for standardized intermediate CSVs.")
    parser.add_argument("--passwords-json", help="JSON file mapping filename (or substring) to password.")
    parser.add_argument("--password", action="append", default=[], help="Inline password in 'substr=pwd' format.")
    args = parser.parse_args()

    pwd_map = {}
    if args.passwords_json:
        pwd_map.update(json.loads(Path(args.passwords_json).read_text(encoding="utf-8-sig")))
    for item in args.password:
        if "=" in item:
            k, v = item.split("=", 1)
            pwd_map[k] = v

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = collect_files(args.input_dir, args.files)
    if not files:
        raise SystemExit("No supported statement files found.")

    manifest = {"sources": [], "pending_passwords": [], "needs_custom_adapter": []}
    wx_parts, wx_files = [], []
    ali_parts, ali_files, ali_holder, ali_enc = [], [], "", ""

    for f in files:
        pwd = find_password(f.name, pwd_map)
        ftype = detect_file_type(f, pwd)
        if ftype == "encrypted_pdf":
            print(f"[SKIP - PASSWORD REQUIRED] {f.name}")
            manifest["pending_passwords"].append(str(f))
            continue

        if ftype == "icbc_pdf":
            df, meta = extract_icbc_pdf(f, pwd)
            csv_name = f"raw_bank_{meta['account_id']}.csv"
            df.to_csv(out_dir / csv_name, index=False, encoding="utf-8-sig")
            meta.update({"kind": "bank", "source_file": str(f), "csv_file": csv_name, "status": "OK"})
            manifest["sources"].append(meta)
            print(f"[OK] ICBC {meta['account_id']}: {meta['rows']} rows | bad_pages={len(meta['bad_pages'])} | breaks={len(meta['continuity_breaks'])}")

        elif ftype == "boc_pdf":
            df, meta = extract_boc_pdf(f, pwd)
            csv_name = f"raw_bank_{meta['account_id']}.csv"
            df.to_csv(out_dir / csv_name, index=False, encoding="utf-8-sig")
            meta.update({"kind": "bank", "source_file": str(f), "csv_file": csv_name, "status": "OK"})
            manifest["sources"].append(meta)
            print(f"[OK] BOC  {meta['account_id']}: {meta['rows']} rows | bad_pages={len(meta['bad_pages'])} | sign_fixes={len(meta['sign_fixes'])} | breaks={len(meta['continuity_breaks'])} | totals_ok={meta['totals_ok']}")

        elif ftype == "wechat":
            df, meta = extract_wechat(f)
            wx_parts.append(df)
            wx_files.append(str(f))

        elif ftype == "alipay":
            df, meta = extract_alipay(f)
            ali_parts.append(df)
            ali_files.append(str(f))
            if meta.get("holder_name"):
                ali_holder = meta["holder_name"]
            ali_enc = meta.get("encoding", "")

        else:
            print(f"[NEEDS_CUSTOM_ADAPTER] {f.name} (detected={ftype})")
            sample = ""
            if f.suffix.lower() == ".pdf":
                import fitz
                doc = fitz.open(f)
                if doc.needs_pass and pwd:
                    doc.authenticate(pwd)
                sample = doc[0].get_text("text")[:1200] if len(doc) else ""
                doc.close()
            manifest["needs_custom_adapter"].append({
                "source_file": str(f), "detected": ftype, "preview": sample,
            })

    if wx_parts:
        df_wx = pd.concat(wx_parts, ignore_index=True).drop_duplicates().reset_index(drop=True)
        df_wx.to_csv(out_dir / "raw_wechat.csv", index=False, encoding="utf-8-sig")
        meta = {
            "account_id": "WECHAT", "display_label": "微信", "kind": "wechat",
            "source_file": wx_files[0] if len(wx_files) == 1 else wx_files,
            "csv_file": "raw_wechat.csv", "status": "OK", "rows": len(df_wx),
            "date_min": str(df_wx["dt"].min()) if len(df_wx) else "",
            "date_max": str(df_wx["dt"].max()) if len(df_wx) else "",
        }
        manifest["sources"].append(meta)
        print(f"[OK] WECHAT: {meta['rows']} rows ({meta['date_min']} -> {meta['date_max']})")

    if ali_parts:
        df_ali = pd.concat(ali_parts, ignore_index=True).drop_duplicates().reset_index(drop=True)
        df_ali.to_csv(out_dir / "raw_alipay.csv", index=False, encoding="utf-8-sig")
        meta = {
            "account_id": "ALIPAY", "display_label": "支付宝", "kind": "alipay",
            "encoding": ali_enc, "holder_name": ali_holder,
            "source_file": ali_files[0] if len(ali_files) == 1 else ali_files,
            "csv_file": "raw_alipay.csv", "status": "OK", "rows": len(df_ali),
            "date_min": str(df_ali["dt"].min()) if len(df_ali) else "",
            "date_max": str(df_ali["dt"].max()) if len(df_ali) else "",
        }
        manifest["sources"].append(meta)
        print(f"[OK] ALIPAY: {meta['rows']} rows ({meta['date_min']} -> {meta['date_max']})")

    # Verify zero continuity breaks on all extracted banks
    failed_banks = [
        s["account_id"] for s in manifest["sources"]
        if s["kind"] == "bank" and (len(s.get("continuity_breaks", [])) > 0 or len(s.get("bad_pages", [])) > 0)
    ]
    manifest["all_banks_verified"] = len(failed_banks) == 0
    manifest_path = out_dir / "extract_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")
    print(f"\nManifest saved to: {manifest_path}")
    if failed_banks:
        raise SystemExit(f"ERROR: Bank verification failed for: {failed_banks}")


if __name__ == "__main__":
    main()
