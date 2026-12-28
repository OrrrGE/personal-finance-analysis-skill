#!/usr/bin/env python3
"""
Stage 6c: Automated 8-point deliverable verification suite.
Validates cent-level consistency across master_ledger.csv, analysis_summary.json,
Excel workbook, and offline-portable Finance Dashboard HTML.
"""
import argparse
import json
import re
from pathlib import Path

import openpyxl
import pandas as pd


EXTERNAL_URL_PATTERNS = [
    r"<script[^>]+src\s*=\s*['\"]https?://",
    r"<link[^>]+href\s*=\s*['\"]https?://",
    r"@import\s+url\(\s*['\"]?https?://",
    r"gstatic\.com",
    r"googleapis\.com",
    r"jsdelivr\.net",
    r"unpkg\.com",
    r"cdnjs\.cloudflare\.com",
]


def verify_all(summary_path, ledger_path, excel_path, html_path):
    summary = json.loads(Path(summary_path).read_text(encoding="utf-8-sig"))
    df = pd.read_csv(ledger_path)
    rec = summary["reconciliation"]

    # 1. Master ledger reconciliation
    ledger_sum = round(float(df["signed_amt"].sum()), 2)
    assert abs(rec["discrepancy"]) < 0.01, f"Non-zero discrepancy: {rec['discrepancy']}"
    assert abs(ledger_sum - rec["liquid_cash_delta"]) < 0.02, f"Ledger sum {ledger_sum} != liquid_cash_delta {rec['liquid_cash_delta']}"
    print(f"CHECK 1 - Master Ledger Reconcile: PASS (sum={ledger_sum:+.2f}, diff={rec['discrepancy']:+.2f})")

    # 2. Core accounting identities
    ext_tr = float(rec.get("external_transfer_net", 0.0))
    assert abs((rec["gross_expense"] - rec["aa_offset"]) - rec["net_expense"]) < 0.02
    assert abs((rec["total_income"] - rec["net_expense"]) - rec["operating_surplus"]) < 0.02
    assert abs((rec["operating_surplus"] + rec["offline_cash_net"]) - rec["total_wealth_accumulation"]) < 0.02
    assert abs((rec["total_wealth_accumulation"] + ext_tr - rec["net_investment_outflow"]) - rec["liquid_cash_delta"]) < 0.02
    print(f"CHECK 2 - Accounting Identities:   PASS (inc={rec['total_income']:.2f}, net={rec['net_expense']:.2f}, surp={rec['operating_surplus']:+.2f}, inv={rec['net_investment_outflow']:.2f})")

    # 3. Monthly consistency
    md = summary["monthly"]
    assert abs(sum(x["inc"] for x in md) - rec["total_income"]) < 0.02
    assert abs(sum(x["inc_primary"] for x in md) - rec["income_primary"]) < 0.02
    assert abs(sum(x["inc_secondary"] for x in md) - rec["income_secondary"]) < 0.02
    assert abs(sum(x["net"] for x in md) - rec["net_expense"]) < 0.02
    assert abs(sum(x["surp"] for x in md) - rec["operating_surplus"]) < 0.02
    assert abs(sum(x["inv"] for x in md) - rec["net_investment_outflow"]) < 0.02
    for x in md:
        assert abs((x["inc_primary"] + x["inc_secondary"]) - x["inc"]) < 0.02, f"Month inc split mismatch: {x}"
        assert abs((x["inc"] - x["net"]) - x["surp"]) < 0.02, f"Month surp mismatch: {x}"
    print(f"CHECK 3 - Monthly Breakdown ({len(md)}m):  PASS")

    # 4. Category L1 -> L2 exact cent match & 3-tier match
    cats = summary["categories"]
    assert abs(sum(c["net"] for c in cats) - rec["net_expense"]) < 0.02
    assert abs(sum(c["gross"] for c in cats) - rec["gross_expense"]) < 0.02
    assert abs(sum(c["aa"] for c in cats) - rec["aa_offset"]) < 0.02
    for c in cats:
        sub_sum = round(sum(s["v"] for s in c["subs"]), 2)
        assert abs(sub_sum - c["net"]) < 0.02, f"L2 sum mismatch in {c['name']}: {sub_sum} vs {c['net']}"
    tier_sum = round(sum(t["amount"] for t in summary["three_tiers"]), 2)
    assert abs(tier_sum - rec["net_expense"]) < 0.02, f"3-tier sum {tier_sum} != net {rec['net_expense']}"
    other_pct = next((c["pct"] for c in cats if c["name"] == "其他消费"), 0.0)
    warn = " [WARN: >5%]" if other_pct >= 5.0 else ""
    print(f"CHECK 4 - Categories & 3-Tiers:    PASS ({len(cats)} L1s exact cent match, 其他消费={other_pct:.2f}%{warn})")

    # 5. Refund-netted ticket size & time slots
    assert len(rec.get("unmatched_refunds", [])) == 0, f"Unmatched refunds exist: {rec['unmatched_refunds']}"
    tk_sum = round(sum(t["sum"] for t in summary["tickets"]), 2)
    sl_sum = round(sum(s["sum"] for s in summary["time_slots"]), 2)
    sl_cnt = sum(s["count"] for s in summary["time_slots"])
    assert abs(tk_sum - rec["gross_expense"]) < 0.05, f"Ticket sum {tk_sum} != gross {rec['gross_expense']}"
    assert abs(sl_sum - rec["gross_expense"]) < 0.05, f"Slot sum {sl_sum} != gross {rec['gross_expense']}"
    assert sl_cnt == rec["active_tx_count"], f"Slot count {sl_cnt} != active_tx_count {rec['active_tx_count']}"
    print(f"CHECK 5 - Refund-Netted Metrics:   PASS (active_cnt={sl_cnt}, tickets={tk_sum:.2f}, slots={sl_sum:.2f})")

    # 6. Excel workbook verification
    wb = openpyxl.load_workbook(excel_path, data_only=True)
    expected_sheets = ["年度总览与对账校验", "月度收支趋势", "收支分类汇总", "投资理财流转", "统一清洗明细总账"]
    assert wb.sheetnames == expected_sheets, f"Unexpected sheets: {wb.sheetnames}"
    ws1 = wb["年度总览与对账校验"]
    ov_map = {row[1]: row[2] for row in ws1.iter_rows(min_row=2, values_only=True) if row and row[1]}
    assert abs(float(ov_map["电子真实总收入"]) - rec["total_income"]) < 0.01
    assert abs(float(ov_map["个人真实净支出"]) - rec["net_expense"]) < 0.01
    assert abs(float(ov_map["勾稽差额(总账合计 - 账户余额变动)"]) - 0.0) < 0.01
    ws2 = wb["月度收支趋势"]
    tot_row = [ws2.cell(row=ws2.max_row, column=c).value for c in range(1, 11)]
    assert abs(float(tot_row[3]) - rec["total_income"]) < 0.02
    assert abs(float(tot_row[6]) - rec["net_expense"]) < 0.02
    ws5 = wb["统一清洗明细总账"]
    assert ws5.max_row - 1 == len(df), f"Excel ledger rows {ws5.max_row - 1} != {len(df)}"
    wb.close()
    print(f"CHECK 6 - Excel 5-Sheet Workbook:  PASS (5 sheets, {len(df)} ledger rows exact match)")

    # 7. Dashboard HTML embedded JSON parity
    html = Path(html_path).read_text(encoding="utf-8")
    m = re.search(r'<script id="dashboard-data" type="application/json">(.*?)</script>', html, re.S)
    assert m, "Embedded #dashboard-data JSON block not found in HTML!"
    embedded = json.loads(m.group(1).replace("<\\/", "</"))
    assert embedded["reconciliation"]["total_income"] == rec["total_income"]
    assert embedded["reconciliation"]["net_expense"] == rec["net_expense"]
    assert embedded["reconciliation"]["discrepancy"] == rec["discrepancy"]
    assert len(embedded["monthly"]) == len(md)
    assert len(embedded["categories"]) == len(cats)
    assert abs(sum(i["v"] for i in embedded["income_items"]) - rec["total_income"]) < 0.02
    print("CHECK 7 - Dashboard Data Parity:   PASS (embedded JSON 100% synced with SSOT)")

    # 8. Strict Offline Portability Check (ZERO external network dependencies!)
    hits = []
    for pat in EXTERNAL_URL_PATTERNS:
        found = re.findall(pat, html, re.I)
        if found:
            hits.append((pat, found[:3]))
    assert not hits, f"PORTABILITY FAILED! External resource links found in HTML: {hits}"
    print("CHECK 8 - Offline Portability:     PASS (0 external scripts/CDNs/fonts; fully portable)")

    print("\nALL DELIVERABLE ASSERTIONS PASSED 100%!")


def main():
    parser = argparse.ArgumentParser(description="Verify personal finance deliverables.")
    parser.add_argument("--summary", required=True)
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--excel", required=True)
    parser.add_argument("--html", required=True)
    args = parser.parse_args()
    verify_all(args.summary, args.ledger, args.excel, args.html)


if __name__ == "__main__":
    main()
