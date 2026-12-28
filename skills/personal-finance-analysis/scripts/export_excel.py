#!/usr/bin/env python3
"""
Stage 6a: Generate publication-grade 5-sheet Excel Personal Finance Master Workbook
from master_ledger.csv and analysis_summary.json (Single Source of Truth).
"""
import argparse
import json
from pathlib import Path

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


HDR_FILL = PatternFill("solid", fgColor="1E3A5F")
HDR_FONT = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
SUB_FILL = PatternFill("solid", fgColor="EBF1F6")
BOLD_FONT = Font(name="Microsoft YaHei", size=10, bold=True, color="111827")
NORM_FONT = Font(name="Microsoft YaHei", size=10, color="1F2937")
THIN_BORDER = Border(
    left=Side(style="thin", color="D1D5DB"),
    right=Side(style="thin", color="D1D5DB"),
    top=Side(style="thin", color="D1D5DB"),
    bottom=Side(style="thin", color="D1D5DB"),
)


def style_sheet(ws, col_widths, money_cols=None, pct_cols=None, enable_filter=True):
    money_cols = set(money_cols or [])
    pct_cols = set(pct_cols or [])
    ws.views.sheetView[0].showGridLines = True
    for col_idx, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = w
    for r_idx, row in enumerate(ws.iter_rows(), 1):
        ws.row_dimensions[r_idx].height = 22 if r_idx == 1 else 19
        for c_idx, cell in enumerate(row, 1):
            cell.border = THIN_BORDER
            if r_idx == 1:
                cell.fill = HDR_FILL
                cell.font = HDR_FONT
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.font = NORM_FONT
                if c_idx in money_cols:
                    cell.number_format = "#,##0.00"
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                elif c_idx in pct_cols:
                    cell.number_format = "0.0%"
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.freeze_panes = "A2"
    if enable_filter and ws.max_row >= 2:
        ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"


def export_excel(ledger_path, summary_path, out_path):
    df = pd.read_csv(ledger_path)
    summary = json.loads(Path(summary_path).read_text(encoding="utf-8-sig"))
    meta = summary["meta"]
    rec = summary["reconciliation"]
    monthly = summary["monthly"]

    inc = df[df["flow_type"] == "真实收入"].copy()
    exp = df[df["flow_type"] == "真实支出"].copy()
    exp["spend"] = -exp["signed_amt"]
    aa = df[df["flow_type"] == "AA与往来冲减"].copy()
    inv = df[df["flow_type"] == "投资理财流转"].copy()

    wb = openpyxl.Workbook()

    # Sheet 1: 总览与对账校验
    ws1 = wb.active
    ws1.title = "年度总览与对账校验"
    period_label = meta.get("period_label", "统计期")
    ws1.append(["项目类别", "指标名称", f"{period_label}金额(元)", "占比/说明"])

    acc_delta_str = "、".join(f"{a['label']}{a['delta']:+.2f}" for a in rec["accounts"])
    overview_rows = [
        ["核心收支", "电子真实总收入", rec["total_income"], f"{meta['income_primary_label']} ¥{rec['income_primary']:,.2f} + {meta['income_secondary_label']} ¥{rec['income_secondary']:,.2f}（占 {rec['income_secondary_pct']:.1f}%）"],
        ["核心收支", "真实毛支出(已冲销退款)", rec["gross_expense"], f"跨 {meta['account_count']} 账户去重且扣除全额/部分退款（净额化有效 {rec['active_tx_count']} 笔）"],
        ["核心收支", "AA与往来回款冲减", rec["aa_offset"], "聚餐AA、群收款、报销还款及伴侣/亲友日常回转冲减"],
        ["核心收支", "个人真实净支出", rec["net_expense"], f"月均净支出 ¥{rec['monthly_avg_net_expense']:,.2f}（日均 ¥{rec['daily_avg_net_expense']:,.2f}，共 {meta['days_span']} 天）"],
        ["核心收支", "纯收支经营性结余", rec["operating_surplus"], f"纯收支储蓄率 {rec['savings_rate_pct']:.1f}%"],
        ["资金变动", "线下ATM现金净存入", rec["offline_cash_net"], "ATM自助存取现净额（已剥离明确代存过账）"],
    ]
    if abs(rec.get("external_transfer_net", 0.0)) > 0.01:
        overview_rows.append(["资金变动", "未导入本人账户单边划转", rec["external_transfer_net"], "与未导入流水的本人其他银行卡之间的资金划转净额"])
    overview_rows.extend([
        ["资金变动", "财富净积累(含线下存现)", rec["total_wealth_accumulation"], f"等于 理财净投入({rec['net_investment_outflow']:,.2f}) + 流动现金净变动({rec['liquid_cash_delta']:+.2f})" + (f" - 外部本人卡划转({rec['external_transfer_net']:+.2f})" if abs(rec.get("external_transfer_net", 0.0)) > 0.01 else "")],
        ["资产配置", "投资理财净投入(资金转出)", rec["net_investment_outflow"], f"涵盖 {len(summary['investments'])} 个投资渠道的申购/赎回/银证净流量"],
        ["资产配置", "多账户流动现金净变动", rec["liquid_cash_delta"], acc_delta_str],
        ["对账校验", "勾稽差额(总账合计 - 账户余额变动)", rec["discrepancy"], "精确到分零误差校验通过" if abs(rec["discrepancy"]) < 0.01 else "存在差额需核查"],
    ])
    if meta.get("data_scope_notice"):
        overview_rows.append(["口径说明", f"数据覆盖范围 ({meta.get('data_scope', '')})", 0.00, meta["data_scope_notice"]])
    for a in rec["accounts"]:
        if a.get("close") is not None:
            overview_rows.append([
                "银行余额", f"{a['label']} 期末余额", a["close"],
                f"期初 {a['open']:,.2f} -> 期末 {a['close']:,.2f}（变动 {a['delta']:+.2f}）| {a.get('role', '')}",
            ])
    for r in overview_rows:
        ws1.append(r)
    style_sheet(ws1, [16, 36, 22, 68], money_cols=[3], enable_filter=False)

    # Sheet 2: 月度收支趋势
    ws2 = wb.create_sheet("月度收支趋势")
    ws2.append([
        "月份", meta["income_primary_label"], meta["income_secondary_label"], "总真实收入",
        "真实毛支出", "AA与往来冲减", "个人真实净支出", "单月收支结余", "理财净投入", "线下现金净存入",
    ])
    for m in monthly:
        ws2.append([
            m["month"], m["inc_primary"], m["inc_secondary"], m["inc"],
            m["gross"], m["aa"], m["net"], m["surp"], m["inv"], m["cash"],
        ])
    ws2.append([
        "合计",
        round(sum(m["inc_primary"] for m in monthly), 2),
        round(sum(m["inc_secondary"] for m in monthly), 2),
        round(sum(m["inc"] for m in monthly), 2),
        round(sum(m["gross"] for m in monthly), 2),
        round(sum(m["aa"] for m in monthly), 2),
        round(sum(m["net"] for m in monthly), 2),
        round(sum(m["surp"] for m in monthly), 2),
        round(sum(m["inv"] for m in monthly), 2),
        round(sum(m["cash"] for m in monthly), 2),
    ])
    style_sheet(ws2, [12, 16, 20, 15, 15, 15, 16, 15, 14, 15], money_cols=[2, 3, 4, 5, 6, 7, 8, 9, 10], enable_filter=False)
    tot_r = ws2.max_row
    for c in range(1, 11):
        ws2.cell(row=tot_r, column=c).fill = SUB_FILL
        ws2.cell(row=tot_r, column=c).font = BOLD_FONT

    # Sheet 3: 收支分类汇总
    ws3 = wb.create_sheet("收支分类汇总")
    ws3.append(["方向", "一级分类", "二级分类", "笔数", "金额(元)", "占同类比例"])
    tot_inc = max(0.01, float(inc["signed_amt"].sum())) if len(inc) else 1.0
    tot_exp = max(0.01, float(exp["spend"].sum())) if len(exp) else 1.0
    tot_aa = max(0.01, float(aa["signed_amt"].sum())) if len(aa) else 1.0
    if len(inc):
        for (c1, c2), grp in inc.groupby(["cat_l1", "cat_l2"]):
            s = round(float(grp["signed_amt"].sum()), 2)
            ws3.append(["真实收入", c1, c2, int(len(grp)), s, s / tot_inc])
    if len(exp):
        for (c1, c2), grp in exp.groupby(["cat_l1", "cat_l2"]):
            s = round(float(grp["spend"].sum()), 2)
            ws3.append(["真实支出(毛)", c1, c2, int(len(grp)), s, s / tot_exp])
    if len(aa):
        for (c1, c2), grp in aa.groupby(["cat_l1", "cat_l2"]):
            s = round(float(grp["signed_amt"].sum()), 2)
            ws3.append(["AA与回转冲减", c1, c2, int(len(grp)), s, s / tot_aa])
    style_sheet(ws3, [16, 18, 28, 10, 16, 14], money_cols=[5], pct_cols=[6])

    # Sheet 4: 投资理财流转
    ws4 = wb.create_sheet("投资理财流转")
    ws4.append(["交易时间", "来源账户", "流转方向", "平台/标的", "对方户名", "说明", "现金流变动(元)"])
    for _, r in inv.iterrows():
        ws4.append([
            str(r["dt"]), str(r["source"]), str(r["cat_l1"]), str(r["cat_l2"]),
            str(r["counterparty"]), str(r["desc"]), round(float(r["signed_amt"]), 2),
        ])
    style_sheet(ws4, [20, 14, 16, 20, 28, 36, 16], money_cols=[7])

    # Sheet 5: 统一清洗明细总账
    ws5 = wb.create_sheet("统一清洗明细总账")
    ws5.append(["交易时间", "月份", "主数据来源", "支付方式", "资金性质", "一级分类", "二级分类", "交易对方", "商品/附言说明", "现金流金额(元)", "备注"])
    for _, r in df.iterrows():
        note_v = "" if pd.isna(r.get("note")) else str(r["note"])
        ws5.append([
            str(r["dt"]), str(r["month"]), str(r["source"]), str(r["pay_channel"]),
            str(r["flow_type"]), str(r["cat_l1"]), str(r["cat_l2"]),
            str(r["counterparty"]), str(r["desc"]), round(float(r["signed_amt"]), 2), note_v,
        ])
    style_sheet(ws5, [20, 10, 12, 22, 16, 16, 24, 26, 38, 16, 26], money_cols=[10])

    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_p)
    print(f"Excel workbook saved successfully to: {out_p}")


def main():
    parser = argparse.ArgumentParser(description="Export 5-sheet Personal Finance Excel workbook.")
    parser.add_argument("--ledger", required=True, help="Path to master_ledger.csv.")
    parser.add_argument("--summary", required=True, help="Path to analysis_summary.json.")
    parser.add_argument("--out", required=True, help="Output .xlsx path.")
    args = parser.parse_args()
    export_excel(args.ledger, args.summary, args.out)


if __name__ == "__main__":
    main()
