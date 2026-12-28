#!/usr/bin/env python3
"""
Stage 1: Inspect personal finance statement directory, detect file formats,
encodings, PDF encryption, date ranges, and Python environment dependencies.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

SUPPORTED_EXTS = {".pdf", ".xlsx", ".xls", ".csv"}
SKIP_PATTERNS = ("~$", "个人财务整理总账", "_finance_dashboard")


def check_dependencies():
    pkgs = ["pandas", "openpyxl", "fitz", "pdfplumber", "chardet"]
    status = {}
    for pkg in pkgs:
        try:
            __import__(pkg)
            status[pkg] = True
        except ImportError:
            status[pkg] = False
    return status


def detect_csv_encoding(raw_bytes):
    for enc in ("utf-8-sig", "gb18030", "gbk", "utf-8"):
        try:
            return enc, raw_bytes.decode(enc)
        except Exception:
            continue
    return "utf-8-replace", raw_bytes.decode("utf-8", errors="replace")


def guess_bank_from_name(filename):
    fn = filename.lower()
    if "工商" in fn or "icbc" in fn:
        return "icbc_pdf"
    if "中国银行" in fn or "中行" in fn or "boc" in fn:
        return "boc_pdf"
    if "招商" in fn or "cmb" in fn:
        return "cmb_pdf"
    if "建设" in fn or "建行" in fn or "ccb" in fn:
        return "ccb_pdf"
    if "农业" in fn or "农行" in fn or "abc" in fn:
        return "abc_pdf"
    if "交通" in fn or "交行" in fn or "bocom" in fn:
        return "bocom_pdf"
    if "邮储" in fn or "psbc" in fn:
        return "psbc_pdf"
    return "unknown_pdf"


def inspect_csv(path):
    raw = path.read_bytes()
    enc, text = detect_csv_encoding(raw)
    lines = text.splitlines()
    head_text = "\n".join(lines[:30])
    fmt = "generic_csv"
    if "支付宝" in head_text or any(l.startswith("交易时间,交易分类") for l in lines[:35]):
        fmt = "alipay_csv"
    elif "微信支付" in head_text or any(l.startswith("交易时间,交易类型") for l in lines[:35]):
        fmt = "wechat_csv"

    dates = re.findall(r"20\d{2}-\d{2}-\d{2}", head_text)
    m_cnt = re.search(r"共\s*(\d+)\s*笔", head_text)
    return {
        "path": str(path),
        "name": path.name,
        "ext": ".csv",
        "size_bytes": path.stat().st_size,
        "detected_format": fmt,
        "encoding": enc,
        "total_lines": len(lines),
        "reported_tx_count": int(m_cnt.group(1)) if m_cnt else None,
        "date_hints": sorted(set(dates))[:4],
        "encrypted_needs_password": False,
        "preview_lines": lines[:12],
    }


def inspect_xlsx(path):
    info = {
        "path": str(path),
        "name": path.name,
        "ext": path.suffix.lower(),
        "size_bytes": path.stat().st_size,
        "detected_format": "generic_xlsx",
        "encrypted_needs_password": False,
        "sheets": [],
        "preview_rows": [],
    }
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        info["sheets"] = wb.sheetnames
        ws = wb.active
        preview = []
        head_flat = []
        row_count = 0
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            row_count += 1
            if i < 22:
                vals = [str(x).strip() if x is not None else "" for x in row]
                if any(vals):
                    preview.append(vals[:10])
                    head_flat.append(" ".join(vals))
        wb.close()
        head_text = "\n".join(head_flat)
        if "微信支付" in head_text or any(r and r[0] == "交易时间" and len(r) > 1 and r[1] == "交易类型" for r in preview):
            info["detected_format"] = "wechat_xlsx"
        elif "支付宝" in head_text:
            info["detected_format"] = "alipay_xlsx"
        info["approx_rows"] = row_count
        info["preview_rows"] = preview[:10]
        dates = re.findall(r"20\d{2}-\d{2}-\d{2}", head_text)
        info["date_hints"] = sorted(set(dates))[:4]
    except Exception as e:
        info["error"] = str(e)
        if "password" in str(e).lower() or "encrypt" in str(e).lower():
            info["encrypted_needs_password"] = True
    return info


def inspect_pdf(path):
    info = {
        "path": str(path),
        "name": path.name,
        "ext": ".pdf",
        "size_bytes": path.stat().st_size,
        "detected_format": guess_bank_from_name(path.name),
        "pages": None,
        "encrypted_needs_password": False,
        "card_tail": None,
        "date_hints": [],
    }
    try:
        import fitz
        doc = fitz.open(path)
        info["pages"] = len(doc)
        if doc.needs_pass:
            if doc.authenticate("") <= 0:
                info["encrypted_needs_password"] = True
                doc.close()
                return info
        p0_text = doc[0].get_text("text") if len(doc) > 0 else ""
        plast_text = doc[-1].get_text("text") if len(doc) > 1 else p0_text
        doc.close()

        if "中国工商银行" in p0_text or "工商银行" in p0_text:
            info["detected_format"] = "icbc_pdf"
        elif "中国银行交易流水明细" in p0_text or "中国银行" in p0_text:
            info["detected_format"] = "boc_pdf"
        elif "招商银行" in p0_text:
            info["detected_format"] = "cmb_pdf"
        elif "中国建设银行" in p0_text:
            info["detected_format"] = "ccb_pdf"
        elif "中国农业银行" in p0_text:
            info["detected_format"] = "abc_pdf"

        m_card = re.search(r"(?:借记卡号|卡号|账号)[：:\s]*\d{6,}(\d{4})", p0_text)
        if m_card:
            info["card_tail"] = m_card.group(1)
        dates = re.findall(r"20\d{2}-\d{2}-\d{2}", p0_text + "\n" + plast_text)
        if dates:
            info["date_hints"] = [min(dates), max(dates)]
        info["page1_preview"] = p0_text[:600].splitlines()[:14]
    except Exception as e:
        info["error"] = str(e)
    return info


def collect_files(inputs):
    found = []
    for raw in inputs:
        p = Path(raw)
        if p.is_file():
            if p.suffix.lower() in SUPPORTED_EXTS:
                found.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if not child.is_file():
                    continue
                if child.suffix.lower() not in SUPPORTED_EXTS:
                    continue
                if any(s in child.name for s in SKIP_PATTERNS):
                    continue
                found.append(child)
    # Deduplicate while preserving order
    seen = set()
    uniq = []
    for f in found:
        rp = str(f.resolve())
        if rp not in seen:
            seen.add(rp)
            uniq.append(f)
    return uniq


def main():
    parser = argparse.ArgumentParser(description="Inspect personal finance statements.")
    parser.add_argument("inputs", nargs="+", help="Input directory or file paths.")
    parser.add_argument("--out", help="Optional path to save JSON report.")
    args = parser.parse_args()

    deps = check_dependencies()
    files = collect_files(args.inputs)
    results = []
    for f in files:
        ext = f.suffix.lower()
        if ext == ".csv":
            results.append(inspect_csv(f))
        elif ext in (".xlsx", ".xls"):
            results.append(inspect_xlsx(f))
        elif ext == ".pdf":
            results.append(inspect_pdf(f))

    encrypted_files = [r["name"] for r in results if r.get("encrypted_needs_password")]
    report = {
        "python_version": sys.version.split()[0],
        "dependencies": deps,
        "file_count": len(results),
        "encrypted_files": encrypted_files,
        "files": results,
    }

    print(f"Python: {report['python_version']}")
    print("Dependencies:", ", ".join(f"{k}={'OK' if v else 'MISSING'}" for k, v in deps.items()))
    print(f"\nFound {len(results)} candidate statement file(s):")
    for r in results:
        enc_flag = " [PASSWORD REQUIRED]" if r.get("encrypted_needs_password") else ""
        tail = f" tail={r['card_tail']}" if r.get("card_tail") else ""
        pages = f" pages={r['pages']}" if r.get("pages") is not None else ""
        dates = f" dates={r['date_hints']}" if r.get("date_hints") else ""
        print(f"  - {r['name']} | fmt={r['detected_format']}{tail}{pages}{dates}{enc_flag}")

    if encrypted_files:
        print(f"\nACTION NEEDED: {len(encrypted_files)} file(s) require an open password: {encrypted_files}")

    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSaved inspection report to: {out_p}")


if __name__ == "__main__":
    main()
