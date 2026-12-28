#!/usr/bin/env python3
"""
Stage 3-5: Multi-channel reconciliation, zero-discrepancy verification,
audit-first categorization, 1-to-1 refund netting, and SSOT analysis_summary.json builder.

Modes:
  --mode explore : Fast diagnostic scan (cross-channel matching, counterparties,
                   suspected passthrough pairs, refunds, starter run_config skeleton).
  --mode build   : Config-driven master ledger + 0.00 hard reconciliation assertion +
                   active_tx refund netting + audit_report.txt + analysis_summary.json.
"""
import argparse
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd


# ==============================================================================
# 1. Generic Rule Matching Helpers
# ==============================================================================
def row_matches(match_spec, ctx):
    if not match_spec:
        return False
    for key, val in match_spec.items():
        if key == "source":
            if isinstance(val, list):
                if ctx["source"] not in val and ctx.get("source_kind") not in val:
                    return False
            else:
                if ctx["source"] != val and ctx.get("source_kind") != val:
                    return False
        elif key == "direction":
            if ctx.get("direction") != val:
                return False
        elif key == "date_prefix":
            if isinstance(val, list):
                if not any(str(ctx["dt"]).startswith(p) for p in val):
                    return False
            elif not str(ctx["dt"]).startswith(str(val)):
                return False
        elif key == "amt":
            if abs(float(ctx["amt"]) - float(val)) > 0.02:
                return False
        elif key == "abs_amt":
            if abs(abs(float(ctx["amt"])) - float(val)) > 0.02:
                return False
        elif key == "amt_min":
            if abs(float(ctx["amt"])) < float(val) - 0.001:
                return False
        elif key == "amt_max":
            if abs(float(ctx["amt"])) > float(val) + 0.001:
                return False
        elif key == "counterparty_exact":
            if str(ctx["counterparty"]).strip() != str(val):
                return False
        elif key == "counterparty_contains":
            if str(val).lower() not in str(ctx["counterparty"]).lower():
                return False
        elif key == "counterparty_regex":
            if not re.search(val, str(ctx["counterparty"]), re.I):
                return False
        elif key == "desc_contains":
            if str(val).lower() not in str(ctx["desc"]).lower():
                return False
        elif key == "desc_regex":
            if not re.search(val, str(ctx["desc"]), re.I):
                return False
        elif key == "raw_type_exact":
            if str(ctx["raw_type"]).strip() != str(val):
                return False
        elif key == "raw_type_contains":
            if str(val).lower() not in str(ctx["raw_type"]).lower():
                return False
        elif key == "text_regex":
            comb = f"{ctx['counterparty']} {ctx['desc']} {ctx['raw_type']}"
            if not re.search(val, comb, re.I):
                return False
        elif key == "not_text_regex":
            comb = f"{ctx['counterparty']} {ctx['desc']} {ctx['raw_type']}"
            if re.search(val, comb, re.I):
                return False
        elif key == "pay_method_contains":
            if str(val).lower() not in str(ctx.get("pay_method", "")).lower():
                return False
    return True


# ==============================================================================
# 2. Generic Built-In Chinese Personal Finance Expense Classifier
#    (Zero personal PII; enforces the 8 false-positive guardrails!)
# ==============================================================================
DEFAULT_TIER_MAP = {
    "基础刚需": [
        "校内食堂与日常简餐", "外卖与校外正餐", "食材生鲜买菜",
        "本地交通通勤", "通讯话费", "房租与物业水电",
        "校园服务与杂项", "社区与生活服务", "医疗健康与护理",
        "宿舍家居改善", "家居改善与维修", "洗护美妆与理发",
        "学业与校园缴费", "手续费与杂项", "家庭赡养", "育儿与子女教育", "商业保险",
    ],
    "成长与健康投资": [
        "健身运动", "AI工具与云端订阅", "数码硬件与配件", "职业技能与培训", "书籍与知识付费",
    ],
}


def default_classify_expense(cp, desc, raw_type="", source="", custom_rules=None, overrides=None, ctx=None):
    if overrides and ctx:
        for ov in overrides:
            if row_matches(ov.get("match"), ctx):
                return ov["cat_l1"], ov["cat_l2"]
    if custom_rules and ctx:
        for cr in custom_rules:
            if row_matches(cr.get("match"), ctx):
                return cr["cat_l1"], cr["cat_l2"]

    cp_l = str(cp).lower()
    desc_l = str(desc).lower()
    text = f"{cp} {desc} {raw_type}".lower()

    # 0. Guardrails against common substring false positives
    if any(k in desc_l for k in ("枕套", "床垫", "被套", "四件套", "人体工学椅", "遥控器", "收纳箱", "垃圾袋")):
        return "日用与校园生活", "宿舍家居改善"
    if any(k in desc_l for k in ("润唇膏", "洗发水", "沐浴露", "护发素", "防晒", "洗面奶", "面霜", "雨伞")):
        return "日用与校园生活", "洗护美妆与理发"
    if "生活超市" in cp_l:
        return "餐饮美食", "便利店与零食水果"

    # 1. Medical / Health / Supplements (override platform misclassifications!)
    if any(k in text for k in (
        "ok镜", "rgp", "角膜塑形", "护理液", "卫生中心", "门诊", "药房", "药店", "大药房",
        "一心堂", "健之佳", "老百姓大药房", "益丰", "甘氨酸镁", "维生素", "鱼油", "洗鼻器",
        "博士伦", "眼药水", "眼用凝胶", "医疗器械", "医院", "体检", "牙科", "口腔", "诊所", "挂号",
    )):
        return "健康与医疗", "医疗健康与护理"
    if any(k in text for k in ("健身", "泳池", "游泳", "羽毛球", "篮球", "瑜伽", "普拉提", "迪卡侬", "keep", "铁馆")):
        return "健康与医疗", "健身运动"

    # 2. Credit / Pay-Later Repayments (standalone without underlying details)
    if "还款" in text or any(k in text for k in ("白条", "月付", "小额贷款", "对外经济贸易信托", "花呗", "信用借还", "信用卡还款")):
        return "信用月付账单", "白条/月付结算"

    # 3. Shared Power Banks / Laundry / Express / Campus & Living Utilities (BEFORE Hardware!)
    if any(k in text for k in ("租借充电宝", "共享充电宝", "怪兽充电", "街电", "小电", "咻电", "倍电科技", "来电科技", "搜电")):
        return "日用与校园生活", "共享充电宝与校园杂项"
    if any(k in text for k in ("房租", "租金", "自如", "贝壳租房", "物业费", "燃气费", "暖气费", "供暖")):
        return "日用与校园生活", "房租与物业水电"
    if any(k in text for k in (
        "企鹅科技", "企鹅洗衣", "海尔洗衣", "U净", "u净", "洗衣", "校园网", "电费", "水费", "热水",
        "快递", "菜鸟", "丰巢", "顺丰", "中通", "圆通", "韵达", "申通", "极兔", "邮政速递",
        "美团跑腿", "达达", "闪送", "打印", "复印", "闲鱼信息技术", "随心省",
    )):
        return "日用与校园生活", "校园服务与杂项"

    # 4. E-sports Hotels & Internet Cafes (BEFORE Hardware/AI/Regular Hotels!)
    if any(k in text for k in ("电竞酒店", "电竞大床房", "电竞房", "大床房2pc", "游戏加速器 机械臂")):
        return "休闲娱乐", "电竞酒店"
    if any(k in text for k in ("网吧", "网咖", "网鱼", "网费", "240hz包厢", "电竞网咖", "电竞馆")):
        return "休闲娱乐", "网吧与网咖"

    # 5. AI Tools, Cloud & Digital Subscriptions
    if any(k in text for k in (
        "wavespeed", "grok", "google one", "google*google", "深度求索", "deepseek", "icloud",
        "云上贵州", "openai", "chatgpt", "claude", "anthropic", "cursor", "copilot", "github",
        "apple gift card", "apple 服务", "88vip", "百度网盘", "夸克网盘", "wps", "notion",
        "canva", "可画会员", "阿里云", "腾讯云", "cloudflare", "vercel", "payssion", "ai拼单",
    )):
        return "学业科研与数字", "AI工具与云端订阅"

    # 6. Digital Hardware & Repair
    if any(k in text for k in (
        "airpods", "kindle", "钢化膜", "绿联", "数码", "耳机", "鼠标", "键盘", "数据线",
        "u盘", "固态硬盘", "移动硬盘", "手机壳", "ipad", "macbook", "iphone", "apple/苹果",
        "显示器", "路由器", "维修手机", "码上修",
    )):
        return "学业科研与数字", "数码硬件与配件"

    # 7. Games, Movies & Leisure Entertainment
    if any(k in text for k in (
        "valve", "steam", "epic games", "nintendo", "playstation", "ps5", "腾讯计算机", "网易游戏",
        "虚拟道具", "游戏", "桌游", "影城", "电影", "猫眼", "淘票票", "万达影", "剧场", "演唱会",
        "大麦", "乐园", "游乐场", "茶馆", "泡泡玛特", "ktv", "剧本杀", "密室", "台球", "麻将",
        "优酷", "爱奇艺", "腾讯视频", "哔哩哔哩", "bilibili", "网易云音乐", "qq音乐",
    )):
        return "休闲娱乐", "游戏影音与文娱"

    # 8. Intercity Travel & Regular Hotels (Guard against '12306' in Taobao/PDD order IDs!)
    is_ecom = any(e in cp_l for e in ("淘宝平台", "拼多多", "京东商城"))
    if not is_ecom:
        if any(k in text for k in (
            "酒店", "民宿", "宾馆", "旅馆", "全季", "亚朵", "汉庭", "如家", "维也纳", "桔子", "锦江",
            "中铁网络", "铁路12306", "12306消费", "火车票", "高铁", "铁路", "去哪儿", "飞猪",
            "同程", "智行", "携程", "航空公司", "国航", "东航", "南航", "川航", "机票", "航站楼",
            "客运", "出入境管理局", "景区", "门票",
        )):
            return "交通与旅行", "城际出行与酒店"

    # 9. Local Commute / Transport
    if any(k in text for k in (
        "滴滴", "高德", "花小猪", "打车", "地铁", "公交", "通卡", "交通卡", "哈啰", "美团骑行",
        "青桔", "共享单车", "单车", "骑行", "顺风车", "曹操出行", "t3出行", "首汽", "停车",
        "加油", "中石化", "中石油", "充电桩", "特来电", "星星充电", "etc",
    )):
        return "交通与旅行", "本地交通通勤"

    # 10. Telecom
    if any(k in text for k in ("中国移动", "中国联通", "中国电信", "广电", "话费", "宽带", "流量")):
        return "日用与校园生活", "通讯话费"

    # 11. Gifts / Flowers / Jewelry
    if any(k in text for k in ("老凤祥", "周大福", "周生生", "银楼", "花店", "鲜花", "珠宝", "饰品")):
        return "恋爱社交与人情", "伴侣礼物与约会"

    # 12. Coffee, Milk Tea & Snacks/Convenience Store
    if any(k in text for k in (
        "瑞幸", "luckin", "幸运咖", "库迪", "星巴克", "manner", "瑞幸咖啡", "奈雪", "霸王茶姬",
        "喜茶", "沪上阿姨", "古茗", "茶百道", "蜜雪冰城", "书亦", "一点点", "1点点", "一点点奶茶",
        "茶颜悦色", "coco", "一只酸奶牛", "爷爷不泡茶", "奶茶", "咖啡", "甜品", "刨冰", "蛋糕", "烘焙", "面包",
    )):
        return "餐饮美食", "咖啡奶茶与甜品"
    if any(k in text for k in (
        "罗森", "lawson", "全家", "familymart", "7-eleven", "711", "美宜佳", "红旗连锁", "舞东风",
        "便利店", "校园超市", "零食有鸣", "零食很忙", "好想来", "赵一鸣", "奥特乐", "干果",
        "水果", "百果园", "鲜丰水果", "鸭脖", "绝味", "周黑鸭", "小卖部", "超市",
    )):
        if not any(t in text for t in ("美团", "外卖", "淘宝闪购", "饿了么")):
            return "餐饮美食", "便利店与零食水果"

    # 13. Canteen / Fresh Groceries / Fast Meals
    if any(k in text for k in ("盒马", "叮咚买菜", "朴朴", "小象超市", "山姆", "菜市场", "生鲜", "农贸")):
        return "餐饮美食", "食材生鲜买菜"
    if any(k in text for k in ("食堂", "一卡通", "校园卡", "餐饮中心", "面馆", "粉店", "卤肉饭", "猪脚饭", "盖码饭", "饺子", "馄饨", "炒饭", "快餐", "简餐", "早餐", "包子")):
        if "卫生中心" not in text and "缴费" not in text:
            return "餐饮美食", "校内食堂与日常简餐"

    # 14. Takeout & Dining Out
    if any(k in text for k in (
        "外卖", "淘宝闪购", "超级吃货卡", "饿了么", "拉扎斯", "美团", "汉海信息", "三快在线",
        "大众点评", "海底捞", "新派（上海）餐饮", "麦当劳", "金拱门", "肯德基", "kfc", "汉堡",
        "burger", "德克士", "华莱士", "塔斯汀", "必胜客", "烧烤", "烤肉", "火锅", "串串", "冒菜",
        "麻辣烫", "烤鱼", "小龙虾", "轻食", "沙拉", "螺蛳粉", "米线", "餐馆", "餐厅", "餐饮",
        "厨房", "饭店", "小炒", "砂锅", "干锅", "鸡公煲", "餐饮美食",
    )):
        return "餐饮美食", "外卖与校外正餐"

    # 15. Dorm / Home & Personal Care
    if any(k in text for k in ("家居家装", "宜家", "收纳", "被子", "拖鞋", "毛巾", "家纺")):
        return "日用与校园生活", "宿舍家居改善"
    if any(k in text for k in ("理发", "剪发", "烫发", "美容美发", "护肤", "纸巾", "抽纸", "名创优品", "屈臣氏", "洗护")):
        return "日用与校园生活", "洗护美妆与理发"

    # 16. Apparel & Streetwear
    if any(k in text for k in ("得物", "服饰", "裤", "t恤", "衬衫", "鞋", "帽", "袜", "外套", "卫衣", "夹克", "羽绒", "优衣库", "耐克", "阿迪", "安踏", "李宁", "lululemon", "zara", "服饰装扮")):
        return "服饰鞋包与购物", "服饰鞋包与潮玩"

    # 17. General E-commerce / Daily Goods
    if any(k in text for k in ("淘宝", "天猫", "京东", "网银在线", "拼多多", "小红书", "抖音电商", "唯品会", "日用百货", "商贸", "百货", "生活服务", "商业服务")):
        return "服饰鞋包与购物", "综合网购与日用百货"

    # 18. Academic / Training / Books
    if any(k in text for k in ("学费", "书费", "考试", "报名", "知网", "论文", "教育培训", "书店", "图书", "文具", "当当", "得到")):
        return "学业科研与数字", "学业与校园缴费"

    return "其他消费", "待细化零散消费"


DEFAULT_BRAND_RULES = [
    (r"瑞幸|luckin", "瑞幸咖啡"),
    (r"得物", "得物 App"),
    (r"海底捞|新派（上海）餐饮", "海底捞火锅"),
    (r"老凤祥", "老凤祥银楼"),
    (r"中铁网络|铁路12306", "铁路 12306 / 中铁网络"),
    (r"去哪儿", "去哪儿网"),
    (r"携程|程支付", "携程旅行"),
    (r"飞猪", "飞猪旅行"),
    (r"滴滴", "滴滴出行"),
    (r"高德", "高德打车"),
    (r"淘宝闪购|拉扎斯|饿了么", "淘宝闪购 / 饿了么"),
    (r"罗森|lawson", "罗森便利店"),
    (r"星巴克", "星巴克"),
    (r"麦当劳|金拱门", "麦当劳"),
    (r"肯德基|kfc", "肯德基"),
    (r"中国移动", "中国移动"),
    (r"中国联通", "中国联通"),
    (r"中国电信", "中国电信"),
]


def normalize_brand(row, custom_brand_rules=None):
    cp = str(row["counterparty"])
    desc = str(row["desc"])
    comb = f"{cp} {desc}"
    if custom_brand_rules:
        for br in custom_brand_rules:
            if br.get("counterparty_exact") and cp == br["counterparty_exact"]:
                return br["brand"]
            if br.get("match_regex") and re.search(br["match_regex"], comb, re.I):
                return br["brand"]
    # Super-app scenario split for Meituan
    if any(k in comb for k in ("美团", "汉海信息", "三快在线", "美团骑行")):
        if row.get("cat_l2") == "电竞酒店" or "电竞酒店" in comb:
            return "美团-电竞酒店"
        if "充电宝" in comb:
            return "美团-共享充电宝"
        return "美团/大众点评(外卖与到店)"
    for pat, bname in DEFAULT_BRAND_RULES:
        if re.search(pat, comb, re.I):
            return bname
    if any(k in cp for k in ("淘宝", "天猫")):
        return "淘宝 / 天猫"
    if "京东" in comb or "网银在线" in comb:
        return "京东 / 网银在线"
    if "拼多多" in comb:
        return "拼多多"
    return cp


# ==============================================================================
# 3. Loading & Cross-Channel Matching Engine
# ==============================================================================
def load_raw_sources(raw_dir):
    raw_dir = Path(raw_dir)
    manifest = json.loads((raw_dir / "extract_manifest.json").read_text(encoding="utf-8-sig"))
    banks = {}
    wx_df = None
    ali_df = None
    for s in manifest["sources"]:
        df = pd.read_csv(raw_dir / s["csv_file"])
        if len(df) > 0:
            df["dt_ts"] = pd.to_datetime(df["dt"])
        else:
            df["dt_ts"] = pd.to_datetime(pd.Series([], dtype="object"))
        if s["kind"] == "bank":
            banks[s["account_id"]] = {"meta": s, "all": df}
        elif s["kind"] == "wechat":
            wx_df = df
        elif s["kind"] == "alipay":
            ali_df = df
    return manifest, banks, wx_df, ali_df


def filter_period(df, start_date, end_date):
    if df is None or len(df) == 0:
        return df, pd.DataFrame()
    dcol = df["date"].astype(str)
    mask = pd.Series(True, index=df.index)
    if start_date:
        mask &= (dcol >= start_date)
    if end_date:
        mask &= (dcol <= end_date)
    return df[mask].copy().reset_index(drop=True), df[~mask].copy().reset_index(drop=True)


def build_platform_events(wx, ali, bank_tails):
    """Build all bank-card-linked events from Alipay and WeChat."""
    ev_list = []
    if ali is not None and len(ali):
        for i, r in ali.iterrows():
            pm = str(r["pay_method"])
            matched_aid = None
            for aid, tail in bank_tails.items():
                if tail and tail in pm:
                    matched_aid = aid
                    break
            if not matched_aid:
                continue
            dirc = str(r["direction"])
            st = str(r["status"])
            if dirc == "支出":
                sign = -1
            elif dirc == "收入":
                sign = 1
            elif st == "退款成功":
                sign = 1
            else:
                sign = -1
            ev_list.append({
                "src": "ALI", "idx": i, "ts": r["dt_ts"].timestamp(),
                "aid": matched_aid, "amt": float(r["amount"]), "sign": sign,
                "closed": (st == "交易关闭"),
                "pm": pm, "desc": f"{r['raw_type']}|{r['counterparty']}|{r['desc']}|{st}",
            })
    if wx is not None and len(wx):
        for i, r in wx.iterrows():
            comb = f"{r['pay_method']} {r['counterparty']} {r['raw_type']}"
            matched_aid = None
            for aid, tail in bank_tails.items():
                if tail and tail in comb:
                    matched_aid = aid
                    break
            if not matched_aid:
                continue
            dirc = str(r["direction"])
            tp = str(r["raw_type"])
            if dirc == "支出":
                sign = -1
            elif dirc == "收入":
                sign = 1
            elif "提现" in tp or "转出" in tp:
                sign = 1
            else:
                sign = -1
            ev_list.append({
                "src": "WX", "idx": i, "ts": r["dt_ts"].timestamp(),
                "aid": matched_aid, "amt": float(r["amount"]), "sign": sign,
                "closed": False,
                "pm": str(r["pay_method"]), "desc": f"{tp}|{r['counterparty']}|{r['desc']}|{r['status']}",
            })
    return ev_list


def match_bank_events(df_bank, aid, ev_list):
    """3-stage bipartite matching: exact -> merged cart (2-3 items) -> discount/fee/delayed."""
    evs = [e for e in ev_list if e["aid"] == aid]
    used_ev = set()
    matched_b = {}
    match_meta = {}
    b_rows = [(i, float(r["amount"]), r["dt_ts"].timestamp()) for i, r in df_bank.iterrows()]

    # Stage 1: exact (non-closed first, then closed)
    for closed_flag in (False, True):
        for bi, b_amt, b_ts in b_rows:
            if bi in matched_b:
                continue
            cands = []
            for ei, e in enumerate(evs):
                if ei in used_ev or e["closed"] != closed_flag:
                    continue
                if e["sign"] * b_amt <= 0:
                    continue
                dt = abs(b_ts - e["ts"])
                ad = abs(abs(b_amt) - e["amt"])
                if dt <= 300 and ad <= 0.02:
                    cands.append((ad, dt, ei))
            if cands:
                cands.sort()
                used_ev.add(cands[0][2])
                matched_b[bi] = [evs[cands[0][2]]]
                match_meta[bi] = "exact"

    # Stage 2: merged cart (2 or 3 platform items == 1 bank debit within 300s)
    for bi, b_amt, b_ts in b_rows:
        if bi in matched_b:
            continue
        near = [
            ei for ei in range(len(evs))
            if ei not in used_ev and not evs[ei]["closed"]
            and evs[ei]["sign"] * b_amt > 0 and abs(b_ts - evs[ei]["ts"]) <= 300
        ]
        if len(near) >= 2:
            found = False
            for a_i in range(len(near)):
                for b_i in range(a_i + 1, len(near)):
                    if abs((evs[near[a_i]]["amt"] + evs[near[b_i]]["amt"]) - abs(b_amt)) <= 0.02:
                        used_ev.update([near[a_i], near[b_i]])
                        matched_b[bi] = [evs[near[a_i]], evs[near[b_i]]]
                        match_meta[bi] = "merged_2"
                        found = True
                        break
                if found:
                    break
            if not found and len(near) >= 3:
                for a_i in range(len(near)):
                    for b_i in range(a_i + 1, len(near)):
                        for c_i in range(b_i + 1, len(near)):
                            s3 = evs[near[a_i]]["amt"] + evs[near[b_i]]["amt"] + evs[near[c_i]]["amt"]
                            if abs(s3 - abs(b_amt)) <= 0.02:
                                used_ev.update([near[a_i], near[b_i], near[c_i]])
                                matched_b[bi] = [evs[near[a_i]], evs[near[b_i]], evs[near[c_i]]]
                                match_meta[bi] = "merged_3"
                                found = True
                                break
                        if found:
                            break
                    if found:
                        break

    # Stage 3: discount/fee/split-payment (<=300s, bank <= plat) or delayed exact (<=72h)
    for bi, b_amt, b_ts in b_rows:
        if bi in matched_b:
            continue
        cands = []
        for ei, e in enumerate(evs):
            if ei in used_ev or e["closed"]:
                continue
            if e["sign"] * b_amt <= 0:
                continue
            dt = abs(b_ts - e["ts"])
            diff = e["amt"] - abs(b_amt)
            if dt <= 300 and -0.02 <= diff <= max(50.0, e["amt"] * 0.5):
                cands.append((0, dt, abs(diff), ei, "discount_or_fee"))
            elif abs(diff) <= 0.02 and dt <= 72 * 3600:
                cands.append((1, dt, 0.0, ei, "delayed_exact"))
        if cands:
            cands.sort()
            used_ev.add(cands[0][3])
            matched_b[bi] = [evs[cands[0][3]]]
            match_meta[bi] = cands[0][4]

    unmatched_evs = [evs[ei] for ei in range(len(evs)) if ei not in used_ev]
    return matched_b, match_meta, unmatched_evs


# ==============================================================================
# 4. Mode: EXPLORE (One-Shot Diagnostic Scan & Starter Config Generator)
# ==============================================================================
def run_explore(raw_dir, out_dir, start_date, end_date):
    manifest, banks, wx_all, ali_all = load_raw_sources(raw_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Infer default date range if not provided
    all_dates = []
    for b in banks.values():
        if len(b["all"]):
            all_dates.extend([str(b["all"]["date"].min()), str(b["all"]["date"].max())])
    if wx_all is not None and len(wx_all):
        all_dates.extend([str(wx_all["date"].min()), str(wx_all["date"].max())])
    if ali_all is not None and len(ali_all):
        all_dates.extend([str(ali_all["date"].min()), str(ali_all["date"].max())])
    if not start_date and all_dates:
        start_date = min(all_dates)
    if not end_date and all_dates:
        end_date = max(all_dates)

    lines = [f"=== EXPLORE DIAGNOSTIC REPORT ({start_date} -> {end_date}) ===\n"]
    bank_tails = {aid: b["meta"]["card_tail"] for aid, b in banks.items()}
    wx, wx_out = filter_period(wx_all, start_date, end_date)
    ali, ali_out = filter_period(ali_all, start_date, end_date)

    lines.append("1. BOUNDARY ROWS OUTSIDE PERIOD:")
    for aid, b in banks.items():
        bf, bo = filter_period(b["all"], start_date, end_date)
        b["in_range"] = bf
        b["out_range"] = bo
        lines.append(f"  Bank {aid} (tail={b['meta']['card_tail']}): in_range={len(bf)}, out_range={len(bo)}")
        if len(bf):
            prev_rows = b["all"][b["all"]["date"].astype(str) < start_date]
            open_bal = float(prev_rows.iloc[-1]["balance"]) if len(prev_rows) else round(float(bf.iloc[0]["balance"] - bf.iloc[0]["amount"]), 2)
            close_bal = float(bf.iloc[-1]["balance"])
            lines.append(f"    open={open_bal:.2f} -> close={close_bal:.2f} | delta={close_bal - open_bal:+.2f}")
    if wx is not None:
        lines.append(f"  WeChat: in_range={len(wx)}, out_range={len(wx_out)}")
    if ali is not None:
        lines.append(f"  Alipay: in_range={len(ali)}, out_range={len(ali_out)}")

    # Cross-channel matching diagnostics
    ev_list = build_platform_events(wx, ali, bank_tails)
    lines.append(f"\n2. CROSS-CHANNEL MATCH DIAGNOSTICS (total bank-linked platform events={len(ev_list)}):")
    unmatched_banks = {}
    for aid, b in banks.items():
        bf = b["in_range"]
        mb, mm, um_evs = match_bank_events(bf, aid, ev_list)
        unmatched_banks[aid] = bf.drop(index=list(mb.keys())).reset_index(drop=True)
        mc = pd.Series(list(mm.values())).value_counts().to_dict() if mm else {}
        lines.append(f"  {aid}: bank_rows={len(bf)} | matched={len(mb)} {mc} | unmatched_bank={len(unmatched_banks[aid])} | unmatched_platform={len(um_evs)}")
        for bi, mtype in mm.items():
            if mtype == "discount_or_fee":
                ev = mb[bi][0]
                b_amt = float(bf.loc[bi, "amount"])
                lines.append(f"    [DIFF] {bf.loc[bi,'dt']} bank={b_amt:.2f} ({bf.loc[bi,'raw_type']}|{bf.loc[bi,'counterparty']}) <-> {ev['src']}#{ev['idx']} amt={ev['amt']:.2f} pm='{ev['pm']}' diff={ev['amt']-abs(b_amt):.2f}")
        for ev in um_evs[:10]:
            lines.append(f"    [UNMATCHED PLAT] {ev['src']}#{ev['idx']} amt={ev['amt']:.2f} sign={ev['sign']} {ev['desc']}")

    # Alipay special diagnostics
    if ali is not None and len(ali):
        lines.append("\n3. ALIPAY EDGE CASES (Split Payments / Closed Orders / NaN-PM Fees):")
        tail_pat = "|".join(re.escape(t) for t in bank_tails.values() if t)
        splits = ali[ali["pay_method"].astype(str).str.contains("余额宝|账户余额", na=False) & ali["pay_method"].astype(str).str.contains(tail_pat, na=False)] if tail_pat else pd.DataFrame()
        lines.append(f"  Split payment candidates ({len(splits)}):")
        for _, r in splits.iterrows():
            lines.append(f"    {r['dt']} | {r['amount']} | {r['pay_method']} | {r['counterparty']} | {r['desc']}")
        closed_nb = (
            ali[(ali["status"] == "交易关闭") & (ali["direction"] == "支出") & (~ali["pay_method"].astype(str).isin(["", "nan", "None"])) & (~ali["pay_method"].astype(str).str.contains(tail_pat, na=False))]
            if tail_pat else
            ali[(ali["status"] == "交易关闭") & (ali["direction"] == "支出") & (~ali["pay_method"].astype(str).isin(["", "nan", "None"]))]
        )
        lines.append(f"  Non-provided-bank paid closed orders ({len(closed_nb)}, sum={closed_nb['amount'].sum():.2f}):")
        for _, r in closed_nb.head(15).iterrows():
            lines.append(f"    {r['dt']} | {r['amount']} | {r['pay_method']} | {r['counterparty']} | {r['desc']}")
        nan_pm = ali[(ali["direction"] == "支出") & (ali["status"] != "交易关闭") & (ali["amount"] > 0) & (ali["pay_method"].astype(str).isin(["", "nan", "None"]))]
        lines.append(f"  Positive expense with empty pay_method ({len(nan_pm)}, sum={nan_pm['amount'].sum():.2f}):")
        for _, r in nan_pm.head(15).iterrows():
            lines.append(f"    {r['dt']} | {r['amount']} | {r['counterparty']} | {r['desc']}")

    # Bank unmatched overview
    lines.append("\n4. UNMATCHED BANK TRANSACTIONS BY TYPE & TOP COUNTERPARTIES:")
    for aid, ubf in unmatched_banks.items():
        lines.append(f"  --- {aid} ({len(ubf)} unmatched rows) ---")
        if len(ubf):
            grp = ubf.groupby("raw_type")["amount"].agg(["count", "sum"]).sort_values("count", ascending=False)
            lines.append(grp.to_string())
            non_std = ubf[(ubf["amount"] > 0) | (ubf["raw_type"].astype(str).str.contains("基金|申购|银证|理财|存款|转账|退款|退货|助学|奖学|工资|结息|利息", na=False))]
            lines.append(f"  Key inflows / investments / deposits / refunds in {aid} ({len(non_std)} rows, first 60):")
            for _, r in non_std.head(60).iterrows():
                lines.append(f"    {r['dt']} | {r['amount']:+9.2f} | {r['raw_type']} | {r['counterparty']} | {r['desc'][:40]}")

    # WeChat & Alipay top counterparties + suspected passthrough detector
    if wx is not None and len(wx):
        lines.append("\n5. WECHAT TOP INCOME COUNTERPARTIES:")
        wx_in = wx[wx["direction"] == "收入"]
        if len(wx_in):
            lines.append(wx_in.groupby(["raw_type", "counterparty"])["amount"].agg(["count", "sum"]).sort_values("sum", ascending=False).head(35).to_string())
        lines.append("\n6. WECHAT NEUTRAL ROWS (direction == '/'):")
        wx_neu = wx[wx["direction"] == "/"]
        if len(wx_neu):
            lines.append(wx_neu.groupby(["raw_type", "status"])["amount"].agg(["count", "sum"]).to_string())
        lines.append("\n7. WECHAT PEER TRANSFER SUMMARY (OUT vs IN by counterparty, top 25 by volume):")
        wx_peer = wx[wx["raw_type"].isin(["转账", "转账-退款", "微信红包", "微信红包（单发）", "微信红包（群红包）", "群收款"]) & (~wx["status"].isin(["已全额退款", "对方已退还"]))]
        if len(wx_peer):
            piv = wx_peer.pivot_table(index="counterparty", columns="direction", values="amount", aggfunc="sum", fill_value=0)
            for col in ("支出", "收入"):
                if col not in piv.columns:
                    piv[col] = 0.0
            piv["net"] = piv["收入"] - piv["支出"]
            piv["vol"] = piv["收入"] + piv["支出"]
            lines.append(piv.sort_values("vol", ascending=False).head(25).round(2).to_string())

        # Automatic suspected passthrough detector!
        lines.append("\n8. SUSPECTED PASSTHROUGH / DEPOSIT PAIRS (same counterparty ±exact amt within 24h, or ATM deposit + rapid outflow):")
        wx_active = wx[~wx["status"].isin(["已全额退款", "对方已退还"])].copy()
        in_rows = wx_active[wx_active["direction"] == "收入"]
        out_rows = wx_active[wx_active["direction"] == "支出"]
        seen_pairs = set()
        for _, ir in in_rows.iterrows():
            if ir["amount"] < 30:
                continue
            cand = out_rows[(out_rows["counterparty"] == ir["counterparty"]) & ((out_rows["amount"] - ir["amount"]).abs() <= 0.02) & ((out_rows["dt_ts"] - ir["dt_ts"]).abs() <= pd.Timedelta(hours=24))]
            for _, o_r in cand.iterrows():
                key = (ir["dt"], o_r["dt"], ir["amount"])
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    dt_sec = abs((o_r["dt_ts"] - ir["dt_ts"]).total_seconds())
                    lines.append(f"  [WX PAIR dt={dt_sec:.0f}s] {ir['counterparty']} ±{ir['amount']:.2f} | IN={ir['dt']} | OUT={o_r['dt']}")
        for aid, ubf in unmatched_banks.items():
            deps = ubf[ubf["raw_type"].astype(str).str.contains("自助存款|现金存入|ATM", na=False) & (ubf["amount"] > 0)]
            for _, dr in deps.iterrows():
                cand = out_rows[((out_rows["amount"] - dr["amount"]).abs() <= 0.02) & ((out_rows["dt_ts"] - dr["dt_ts"]).abs() <= pd.Timedelta(minutes=30))]
                for _, o_r in cand.iterrows():
                    dt_sec = (o_r["dt_ts"] - dr["dt_ts"]).total_seconds()
                    lines.append(f"  [ATM->WX PAIR dt={dt_sec:.0f}s] {aid} ATM +{dr['amount']:.2f} ({dr['dt']}) -> WX OUT to {o_r['counterparty']} ({o_r['dt']})")

    if ali is not None and len(ali):
        lines.append("\n9. ALIPAY TOP INCOME & INVESTMENT ROWS:")
        ali_in = ali[ali["direction"] == "收入"]
        if len(ali_in):
            lines.append(ali_in.groupby(["raw_type", "counterparty"])["amount"].agg(["count", "sum"]).sort_values("sum", ascending=False).head(20).to_string())
        ali_inv = ali[ali["direction"] == "不计收支"]
        if len(ali_inv):
            lines.append(ali_inv.groupby(["raw_type", "counterparty", "status"])["amount"].agg(["count", "sum"]).sort_values("sum", ascending=False).head(20).to_string())

    rep_path = out_dir / "explore_report.txt"
    rep_path.write_text("\n".join(lines), encoding="utf-8")

    # Save starter run_config skeleton
    holder = next((s.get("holder_name") for s in manifest["sources"] if s.get("holder_name")), "")
    skeleton = {
        "meta": {
            "period_label": f"{start_date[:4]}年度" if start_date[:4] == end_date[:4] else f"{start_date}至{end_date}",
            "start_date": start_date,
            "end_date": end_date,
            "title": f"{start_date[:4]} 年度个人财务分析看板",
            "subtitle": "全年收支全景复盘 · 多账户穿透审计 · 未来预算规划",
            "owner_name": holder,
            "life_stage": "general",
            "age": None,
            "income_groups": {
                "primary_label": "固定规律收入",
                "primary_cats": ["主业薪资", "家庭支持"],
                "secondary_label": "浮动/自筹/其他收入",
            },
        },
        "accounts": {
            "bank_cards": [
                {
                    "account_id": aid,
                    "label": f"{b['meta']['display_label']} ({b['meta']['card_tail']})",
                    "tail": b["meta"]["card_tail"],
                    "role": "主力银行卡",
                }
                for aid, b in banks.items()
            ],
            "split_payments": [],
        },
        "passthrough_rules": [],
        "income_rules": [],
        "aa_rules": [],
        "investment_rules": [],
        "expense_overrides": [],
        "refund_overrides": [],
        "custom_expense_rules": [],
        "brand_rules": [],
        "tier_mapping": DEFAULT_TIER_MAP,
        "insights": {
            "month_notes": {},
            "overview_waterfall_note": "",
            "tier_descriptions": {},
            "monthly_headline_note": "",
            "health_score": None,
            "audits": [],
            "simulator": None,
        },
    }
    skel_path = out_dir / "run_config.skeleton.json"
    skel_path.write_text(json.dumps(skeleton, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Explore report saved to: {rep_path} ({len(lines)} lines)")
    print(f"Starter config skeleton saved to: {skel_path}")


# ==============================================================================
# 5. Mode: BUILD (Full Reconciliation, Categorization, Refund Netting & SSOT JSON)
# ==============================================================================
def compute_auto_health_score(reconc, three_tiers, inv_platforms, life_stage):
    inc = reconc["total_income"]
    net = reconc["net_expense"]
    sr = reconc["savings_rate_pct"]
    # 1. Income / independence
    sec_inc = reconc["income_secondary"]
    need_exp = three_tiers[0]["amount"] if three_tiers else net * 0.4
    cov = (sec_inc / need_exp * 100) if (life_stage == "student" and need_exp > 0) else (inc / max(1, net) * 100)
    s_inc = int(min(96, max(45, 55 + cov * 0.3)))
    # 2. Consumption structure
    flex_pct = three_tiers[2]["pct"] if len(three_tiers) >= 3 else 50.0
    grow_pct = three_tiers[1]["pct"] if len(three_tiers) >= 2 else 5.0
    s_exp = int(min(95, max(40, 100 - max(0, flex_pct - 25) * 1.15 + min(10, grow_pct))))
    # 3. Savings & liquid buffer
    has_banks = any(a.get("close") is not None for a in reconc["accounts"])
    if has_banks:
        bank_close = sum(a["close"] for a in reconc["accounts"] if a.get("close") is not None)
        months_buf = bank_close / max(1.0, net / 12.0)
        s_sav = int(min(96, max(35, 42 + max(0, sr) * 1.4 + min(30, months_buf * 8))))
        sav_comment = f"纯收支储蓄率 {sr:.1f}%，银行期末现金约覆盖 {months_buf:.1f} 个月支出"
    else:
        s_sav = int(min(90, max(45, 55 + max(-15, sr) * 0.9)))
        sav_comment = f"平台内表观储蓄率 {sr:.1f}%（未导入银行卡流水，银行余额与银行端收入未计入）"
    # 4. Investment discipline
    n_plat = len(inv_platforms)
    net_inv = reconc["net_investment_outflow"]
    s_inv = 70 if n_plat == 0 else int(min(92, max(50, 75 + (8 if net_inv > 0 else -5) - max(0, n_plat - 3) * 3)))
    total = int(round(s_inc * 0.25 + s_exp * 0.30 + s_sav * 0.25 + s_inv * 0.20))
    return {
        "total": total,
        "dimensions": [
            {"name": "创收与独立度" if life_stage == "student" else "收入稳定性", "score": s_inc, "comment": f"已入账总收入 ¥{inc:,.0f}，第二分组 ¥{sec_inc:,.0f}" + ("" if has_banks else "（不含银行直连收入）")},
            {"name": "消费结构合理性", "score": s_exp, "comment": f"弹性消费占比 {flex_pct:.1f}%，成长与健康投资占 {grow_pct:.1f}%"},
            {"name": "储蓄率与现金缓冲", "score": s_sav, "comment": sav_comment},
            {"name": "投资与账户纪律", "score": s_inv, "comment": f"共涉及 {n_plat} 个投资渠道，净投入 ¥{net_inv:,.0f}" if n_plat else "暂未检测到显著理财流转（若通过银行App理财需补录银行流水）"},
        ],
    }


def build_default_audits(active_tx, exp, inv_table, monthly_list):
    """Data-driven fallback 4 audit cards when run_config.insights.audits is empty."""
    audits = []

    # Card 1: Latte Factor (list_card)
    latte_defs = [
        ("网约车打车", lambda d: (d["cat_l2"] == "本地交通通勤") & (d["counterparty"].astype(str) + " " + d["desc"].astype(str)).str.contains("滴滴|高德|花小猪|打车|顺风车|曹操|T3", case=False, na=False)),
        ("便利店与零食水果", lambda d: d["cat_l2"] == "便利店与零食水果"),
        ("咖啡奶茶与甜品", lambda d: d["cat_l2"] == "咖啡奶茶与甜品"),
        ("共享充电宝租借", lambda d: d["cat_l2"] == "共享充电宝与校园杂项"),
    ]
    latte_items = []
    latte_total = 0.0
    for label, fn in latte_defs:
        sub = active_tx[fn(active_tx)]
        if len(sub) > 0:
            s = round(float(sub["net_spend"].sum()), 2)
            latte_total = round(latte_total + s, 2)
            latte_items.append({
                "title": f"{label}（{len(sub)} 笔有效）",
                "amount": s,
                "desc": f"笔均 ¥{s / len(sub):.2f}，属于可精细化控频的高频弹性小额消费",
            })
    audits.append({
        "type": "list_card",
        "title": "隐形“拿铁因子”扫描",
        "badge": f"合计 ¥{latte_total:,.2f}",
        "badge_tone": "warning",
        "items": latte_items or [{"title": "高频小额消费占比健康", "amount": 0.0, "desc": "未发现显著高频零散消耗项"}],
    })

    # Card 2: Top discretionary monthly trend (stacked_bar_formula_card)
    l2_sums = exp.groupby("cat_l2")["spend"].sum().sort_values(ascending=False)
    top2 = [c for c in l2_sums.index if c not in ("校内食堂与日常简餐", "外卖与校外正餐", "房租与物业水电")][:2]
    s1_name = top2[0] if len(top2) > 0 else "弹性项A"
    s2_name = top2[1] if len(top2) > 1 else "弹性项B"
    months = [m["month"] for m in monthly_list]
    series_rows = []
    s1_tot, s2_tot = 0.0, 0.0
    for m in months:
        v1 = round(float(exp[(exp["month"] == m) & (exp["cat_l2"] == s1_name)]["spend"].sum()), 2)
        v2 = round(float(exp[(exp["month"] == m) & (exp["cat_l2"] == s2_name)]["spend"].sum()), 2)
        s1_tot = round(s1_tot + v1, 2)
        s2_tot = round(s2_tot + v2, 2)
        series_rows.append({"m": f"{int(m[5:7])}月", "a": v1, "b": v2})
    audits.append({
        "type": "stacked_bar_formula_card",
        "title": f"重点弹性支出月度趋势（{s1_name} + {s2_name}）",
        "badge": f"合计 ¥{s1_tot + s2_tot:,.2f}",
        "badge_tone": "error",
        "series_a_label": s1_name,
        "series_b_label": s2_name,
        "series_a_total": s1_tot,
        "series_b_total": s2_tot,
        "monthly": series_rows,
        "formula_boxes": [
            {"label": s1_name, "value": s1_tot, "tone": "warning"},
            {"label": f"+ {s2_name}", "value": s2_tot, "tone": "error"},
            {"label": "= 两项合计", "value": round(s1_tot + s2_tot, 2), "tone": "default"},
        ],
        "footnote": "系统自动选取当年金额最高的两个非基础餐饮类弹性二级项展示月度分布。",
    })

    # Card 3: Digital / AI Subscriptions (hbar_card)
    sub_df = active_tx[active_tx["cat_l2"] == "AI工具与云端订阅"]
    sub_items = []
    if len(sub_df):
        g = sub_df.groupby("counterparty")["net_spend"].agg(["count", "sum"]).sort_values("sum", ascending=False).head(8)
        for cp, r in g.iterrows():
            sub_items.append({"n": f"{cp} ({int(r['count'])}笔)", "v": round(float(r["sum"]), 2)})
    sub_tot = round(float(exp[exp["cat_l2"] == "AI工具与云端订阅"]["spend"].sum()), 2)
    audits.append({
        "type": "hbar_card",
        "title": "数字工具与云端订阅审计",
        "badge": f"合计 ¥{sub_tot:,.2f}",
        "badge_tone": "primary",
        "items": sub_items or [{"n": "暂无显著云端/AI 订阅支出", "v": 0.0}],
        "footnote": "建议定期核查自动续费清单，取消闲置会员或善用教育/年付优惠。",
    })

    # Card 4: Investments Table (table_card)
    audits.append({
        "type": "table_card",
        "title": f"投资理财本金流转（共 {len(inv_table)} 个渠道）",
        "badge": f"净投入 {sum(r['net'] for r in inv_table):+,.2f}",
        "badge_tone": "success" if sum(r["net"] for r in inv_table) >= 0 else "warning",
        "columns": ["渠道/标的", "买入", "赎回", "净投入"],
        "rows": [[r["platform"], r["buy"], r["sell"], r["net"]] for r in inv_table],
        "footnote": "仅反映资金进出本金流转，不含未实现持仓浮盈浮亏；建议结合用钱期限匹配资产波动度。",
    })
    return audits


def build_default_simulator(reconc, categories, life_stage):
    net_exp = reconc["net_expense"]
    tot_inc = reconc["total_income"]
    goal = round(max(10000.0, (net_exp / 12.0) * 3.5), -3)
    top_flex = [c for c in categories if c["name"] not in ("餐饮美食", "健康与医疗", "其他消费", "信用月付账单")][:3]
    sliders = []
    for idx, c in enumerate(top_flex):
        cur_m = max(50, int(round(c["net"] / 12.0 / 20.0) * 20))
        rec_m = max(0, int(round(cur_m * 0.7 / 20.0) * 20))
        sliders.append({
            "id": f"cut_{idx}",
            "label": f"{idx+1}. {c['name']}月预算 (当期: ¥{round(c['net']/12):,}/月)",
            "kind": "expense_cap",
            "base_annual": round(c["net"], 2),
            "min": 0,
            "max": int(max(cur_m * 1.5, 200)),
            "step": 20,
            "default": rec_m,
            "unit": "/月",
            "multiplier": 12,
        })
    sliders.append({
        "id": "extra_inc",
        "label": f"{len(sliders)+1}. 开源/副业/增收月均预期",
        "kind": "income_add",
        "base_annual": 0.0,
        "min": 0,
        "max": 3000,
        "step": 100,
        "default": 500,
        "unit": "/月",
        "multiplier": 12,
    })
    return {
        "title": "下年度预算与储蓄模拟器",
        "subtitle": "拖动滑块模拟节流与开源组合，实时测算储备金目标达标进度",
        "base_income": round(tot_inc, 2),
        "base_net_expense": round(net_exp, 2),
        "min_expense_floor": round(net_exp * 0.35, 2),
        "goal_label": f"下阶段储备金目标（¥{int(goal):,}）",
        "goal_amount": goal,
        "footnote": "注：基于本期核验后的收支底数推演，不含投资浮盈浮亏与偶发存现。",
        "sliders": sliders,
        "advice_thresholds": [
            {"min_surplus": goal, "text": "非常健康！预计结余可 100% 覆盖储备目标，并有余力进行稳健资产配置。"},
            {"min_surplus": goal * 0.55, "text": "稳健向好：已具备较充足的缓冲垫，小幅压降高频弹性项即可完全达标。"},
            {"min_surplus": 0, "text": "偏紧平衡：结余偏薄，抗意外波动能力较弱，建议锁定主要弹性类目月上限。"},
            {"min_surplus": -99999999, "text": "赤字预警：该方案将消耗已有积蓄，强烈建议收紧非刚需开支并拓展稳定收入。"},
        ],
    }


def run_build(raw_dir, config_path, out_dir, allow_unreconciled=False):
    manifest, banks, wx_all, ali_all = load_raw_sources(raw_dir)
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    meta_cfg = cfg["meta"]
    start_date = meta_cfg["start_date"]
    end_date = meta_cfg["end_date"]
    owner_name = meta_cfg.get("owner_name", "")
    life_stage = meta_cfg.get("life_stage", "general")

    wx, _ = filter_period(wx_all, start_date, end_date)
    ali, _ = filter_period(ali_all, start_date, end_date)

    bank_cfg_map = {c["account_id"]: c for c in cfg.get("accounts", {}).get("bank_cards", [])}
    bank_tails = {}
    bank_frames = {}
    account_summaries = []
    total_bank_delta = 0.0
    raw_total_rows = 0

    for aid, b in banks.items():
        tail = bank_cfg_map.get(aid, {}).get("tail") or b["meta"]["card_tail"]
        bank_tails[aid] = tail
        bf, _ = filter_period(b["all"], start_date, end_date)
        bank_frames[aid] = bf
        raw_total_rows += len(b["all"])
        if len(bf):
            prev_rows = b["all"][b["all"]["date"].astype(str) < start_date]
            open_bal = float(prev_rows.iloc[-1]["balance"]) if len(prev_rows) else round(float(bf.iloc[0]["balance"] - bf.iloc[0]["amount"]), 2)
            close_bal = float(bf.iloc[-1]["balance"])
            delta = round(close_bal - open_bal, 2)
            assert abs(delta - bf["amount"].sum()) < 0.02, f"Bank {aid} delta mismatch: {delta} vs {bf['amount'].sum()}"
        else:
            open_bal = close_bal = delta = 0.0
        total_bank_delta = round(total_bank_delta + delta, 2)
        account_summaries.append({
            "account_id": aid,
            "label": bank_cfg_map.get(aid, {}).get("label", b["meta"]["display_label"]),
            "open": round(open_bal, 2),
            "close": round(close_bal, 2),
            "delta": round(delta, 2),
            "role": bank_cfg_map.get(aid, {}).get("role", "银行储蓄卡"),
        })

    if wx_all is not None:
        raw_total_rows += len(wx_all)
    if ali_all is not None:
        raw_total_rows += len(ali_all)

    tail_list = [t for t in bank_tails.values() if t]
    tail_regex = "|".join(re.escape(t) for t in tail_list) if tail_list else "$^"
    split_payments = cfg.get("accounts", {}).get("split_payments", [])

    # Detect bank cards referenced in WeChat/Alipay whose bank statements were NOT provided (dedup by 4-digit tail)
    unprovided_by_tail = {}
    card_pat = re.compile(r"([\u4e00-\u9fa5A-Za-z0-9]+?(?:银行|信用社)[^\s&]*?\((\d{4})\))")
    for df_plat in (wx, ali):
        if df_plat is None or len(df_plat) == 0:
            continue
        for val in df_plat["pay_method"].dropna().astype(str).unique():
            for full_c, tail4 in card_pat.findall(val):
                if tail4 not in tail_list:
                    if tail4 not in unprovided_by_tail or len(full_c) > len(unprovided_by_tail[tail4]):
                        unprovided_by_tail[tail4] = full_c
    unprovided_cards = sorted(unprovided_by_tail.values())
    if len(banks) == 0:
        data_scope = "wallet_only"
    elif unprovided_cards:
        data_scope = "partial_bank"
    else:
        data_scope = "full_multi_account"

    # Compute exact WeChat & Alipay wallet/channel deltas
    def find_split_wallet_amt(r):
        for sp in split_payments:
            if sp.get("source") != "alipay":
                continue
            if sp.get("date_prefix") and not str(r["dt"]).startswith(sp["date_prefix"]):
                continue
            if sp.get("pm_contains") and sp["pm_contains"] not in str(r["pay_method"]):
                continue
            if sp.get("nominal_amt") is not None and abs(float(r["amount"]) - float(sp["nominal_amt"])) > 0.02:
                continue
            return float(sp["wallet_amt"])
        return None

    wx_delta = 0.0
    if wx is not None and len(wx):
        def wx_wflow(r):
            pm, dirc, tp, cp, amt = str(r["pay_method"]), str(r["direction"]), str(r["raw_type"]), str(r["counterparty"]), float(r["amount"])
            uses_provided_bank = any(t in pm for t in tail_list)
            touches_provided_bank = any(t in f"{pm} {cp} {tp}" for t in tail_list)
            if dirc == "收入":
                return 0.0 if uses_provided_bank else +amt
            if dirc == "支出":
                return 0.0 if uses_provided_bank else -amt
            if dirc == "/":
                # Only count neutral transfers into/out of wallet when the counterpart bank statement IS imported
                if not touches_provided_bank:
                    return 0.0
                if "提现" in tp or ("零钱通转出" in tp and "银行" in tp):
                    return -amt
                if "零钱充值" in tp or "转入零钱通" in tp:
                    return +amt
            return 0.0
        wx_delta = round(float(wx.apply(wx_wflow, axis=1).sum()), 2)
        wx_label = "微信零钱 / 零钱通" if data_scope == "full_multi_account" else "微信渠道（含经微信绑卡扣款）"
        wx_role = "日常高频电子钱包" if data_scope == "full_multi_account" else "微信零钱及经微信未导入银行卡支付净流量"
        account_summaries.append({
            "account_id": "WECHAT", "label": wx_label,
            "open": None, "close": None, "delta": wx_delta, "role": wx_role,
        })

    ali_delta = 0.0
    ali_yeb_closed = pd.DataFrame()
    if ali is not None and len(ali):
        def ali_wflow(r):
            pm, st, dirc, cp, desc, amt = (
                str(r["pay_method"]), str(r["status"]), str(r["direction"]),
                str(r["counterparty"]), str(r["desc"]), float(r["amount"]),
            )
            if st == "交易关闭":
                return 0.0
            uses_provided_bank = any(t in pm for t in tail_list)
            if dirc == "支出":
                if "支付宝小荷包-转入" in desc and owner_name and owner_name in cp:
                    return 0.0
                if uses_provided_bank:
                    sp_w = find_split_wallet_amt(r)
                    if sp_w is not None:
                        return -sp_w
                    return 0.0
                if "哈啰骑行卡" in pm or amt == 0.0:
                    return 0.0
                return -amt
            if dirc == "收入":
                if "支付宝小荷包-转出到余额" in desc and owner_name and owner_name in cp:
                    return 0.0
                return +amt
            if dirc == "不计收支":
                if st == "退款成功":
                    return 0.0 if uses_provided_bank else +amt
                if "收益发放" in desc:
                    return +amt
                if "余额宝-单次转入" in desc and uses_provided_bank:
                    return +amt
                if "蚂蚁财富" in cp:
                    if "卖出至余额宝" in desc or "转出至余额宝" in desc:
                        return +amt
                    if "买入" in desc and not uses_provided_bank:
                        return -amt
            return 0.0

        ali_yeb_closed = ali[
            (ali["status"] == "交易关闭")
            & (ali["direction"] == "支出")
            & (~ali["pay_method"].astype(str).isin(["", "nan", "None"]))
            & (~ali["pay_method"].astype(str).str.contains(tail_regex, na=False))
        ].copy()
        # Only deduct non-provided-bank closed orders that actually have a paired refund in Alipay
        ali_refund_amts = ali[(ali["direction"] == "不计收支") & (ali["status"] == "退款成功") & (~ali["pay_method"].astype(str).str.contains(tail_regex, na=False))]["amount"].tolist()
        valid_closed_idx = []
        rem_refs = list(ali_refund_amts)
        for ci, cr in ali_yeb_closed.iterrows():
            hit = next((ri for ri, ra in enumerate(rem_refs) if abs(ra - float(cr["amount"])) <= 0.02), None)
            if hit is not None:
                rem_refs.pop(hit)
                valid_closed_idx.append(ci)
        ali_yeb_closed = ali_yeb_closed.loc[valid_closed_idx]
        ali_delta = round(float(ali.apply(ali_wflow, axis=1).sum() - ali_yeb_closed["amount"].sum()), 2)
        ali_label = "支付宝余额 / 余额宝" if data_scope == "full_multi_account" else "支付宝渠道（含经支付宝绑卡扣款）"
        ali_role = "消费与货币理财钱包" if data_scope == "full_multi_account" else "余额宝及经支付宝未导入银行卡支付净流量"
        account_summaries.append({
            "account_id": "ALIPAY", "label": ali_label,
            "open": None, "close": None, "delta": ali_delta, "role": ali_role,
        })

    target_liquid_delta = round(total_bank_delta + wx_delta + ali_delta, 2)

    # Cross-channel matching
    ev_list = build_platform_events(wx, ali, bank_tails)
    matched_by_bank = {}
    wx_fee_rows = {}
    ali_actual_overrides = {}

    for aid, bf in bank_frames.items():
        mb, mm, _ = match_bank_events(bf, aid, ev_list)
        matched_by_bank[aid] = mb
        for bi, evs in mb.items():
            b_amt = abs(float(bf.loc[bi, "amount"]))
            if len(evs) == 1:
                ev = evs[0]
                diff = round(ev["amt"] - b_amt, 2)
                if abs(diff) > 0.005:
                    if ev["src"] == "WX":
                        wx_fee_rows[ev["idx"]] = diff
                    elif ev["src"] == "ALI":
                        sp_w = find_split_wallet_amt(ali.loc[ev["idx"]])
                        if sp_w is None:
                            ali_actual_overrides[ev["idx"]] = b_amt

    # Build unified master ledger rows
    passthrough_rules = cfg.get("passthrough_rules", [])
    income_rules = cfg.get("income_rules", [])
    aa_rules = cfg.get("aa_rules", [])
    investment_rules = cfg.get("investment_rules", [])
    expense_overrides = cfg.get("expense_overrides", [])
    refund_overrides = cfg.get("refund_overrides", [])
    custom_expense_rules = cfg.get("custom_expense_rules", [])
    brand_rules = cfg.get("brand_rules", [])

    rows = []

    def add_row(dt, source, pay_channel, counterparty, desc, signed_amt, raw_type, raw_status, flow_type, cat_l1, cat_l2, note=""):
        rows.append({
            "dt": str(dt), "date": str(dt)[:10], "month": str(dt)[:7],
            "source": source, "pay_channel": str(pay_channel),
            "counterparty": str(counterparty), "desc": str(desc),
            "signed_amt": round(float(signed_amt), 2),
            "raw_type": str(raw_type), "raw_status": str(raw_status),
            "flow_type": flow_type, "cat_l1": cat_l1, "cat_l2": cat_l2, "note": note,
        })

    def check_passthrough(ctx):
        for pr in passthrough_rules:
            if row_matches(pr.get("match"), ctx):
                return pr.get("cat_l2", "同日过账/借款/押金"), pr.get("label", "配置过账规则")
        return None

    def check_income_or_aa(ctx):
        for ir in income_rules:
            if row_matches(ir.get("match"), ctx):
                c2 = ir["cat_l2"]
                by_amt = ir.get("cat_l2_by_amt", {})
                for ak, av in by_amt.items():
                    if abs(abs(float(ctx["amt"])) - float(ak)) <= 0.02:
                        c2 = av
                        break
                return "真实收入", ir["cat_l1"], c2
        for ar in aa_rules:
            if row_matches(ar.get("match"), ctx):
                return "AA与往来冲减", ar["cat_l1"], ar["cat_l2"]
        return None

    def check_refund_override(ctx):
        for ro in refund_overrides:
            if row_matches(ro.get("match"), ctx):
                return ro["cat_l1"], ro["cat_l2"]
        return None

    # A. WeChat rows
    if wx is not None and len(wx):
        wx_full_ref_out = set(wx[(wx["direction"] == "支出") & (wx["status"].isin(["已全额退款", "对方已退还"]))].index)
        wx_full_ref_in = set(wx[(wx["direction"] == "收入") & (wx["status"] == "已全额退款")].index)
        for i, r in wx.iterrows():
            dt, tp, cp, desc, dirc, amt, pm, st = (
                r["dt"], str(r["raw_type"]), str(r["counterparty"]), str(r["desc"]),
                str(r["direction"]), float(r["amount"]), str(r["pay_method"]), str(r["status"]),
            )
            ctx = {"source": "微信", "source_kind": "wechat", "dt": dt, "raw_type": tp, "counterparty": cp, "desc": desc, "direction": dirc, "amt": +amt if dirc == "收入" else -amt, "pay_method": pm}
            if dirc == "/":
                fee = wx_fee_rows.get(i, 0.0)
                if fee > 0:
                    add_row(dt, "微信", pm, cp, "微信零钱提现手续费", -fee, tp, st, "真实支出", "日用与校园生活", "手续费与杂项", "零钱提现手续费")
                add_row(dt, "微信", pm, cp, desc, 0.0, tp, st, "内部互转与退款", "内部互转", "微信提现/零钱通", f"原金额{amt}")
                continue
            if i in wx_full_ref_out:
                add_row(dt, "微信", pm, cp, desc, -amt, tp, st, "内部互转与退款", "退款冲销", "微信全额退款(原支出)")
                continue
            if i in wx_full_ref_in:
                add_row(dt, "微信", pm, cp, desc, +amt, tp, st, "内部互转与退款", "退款冲销", "微信全额退款(退回)")
                continue
            pt = check_passthrough(ctx)
            if pt:
                s_amt = +amt if dirc == "收入" else -amt
                add_row(dt, "微信", pm, cp, desc, s_amt, tp, st, "内部互转与退款", "过账与周转", pt[0], pt[1])
                continue
            if dirc == "收入" and "已退款" in st:
                ro = check_refund_override(ctx)
                c1, c2 = ro if ro else default_classify_expense(cp, desc, tp, "微信", custom_expense_rules, expense_overrides, ctx)
                add_row(dt, "微信", pm, cp, f"部分退款-{desc}", +amt, tp, st, "真实支出", c1, c2, "部分退款冲减原支出")
                continue
            if dirc == "收入":
                hit = check_income_or_aa(ctx)
                if hit:
                    add_row(dt, "微信", pm, cp, desc, +amt, tp, st, hit[0], hit[1], hit[2])
                elif tp == "群收款":
                    add_row(dt, "微信", pm, cp, desc, +amt, tp, st, "AA与往来冲减", "餐饮美食", "同学群收款/AA回款")
                elif "红包" in tp:
                    add_row(dt, "微信", pm, cp, desc, +amt, tp, st, "真实收入", "其他收入", "亲友/群红包")
                elif any(k in cp for k in ("支付", "商贸", "科技", "蛋糕", "餐饮", "超市")):
                    add_row(dt, "微信", pm, cp, desc, +amt, tp, st, "真实收入", "利息与返现", "商户返现/好评返现")
                else:
                    add_row(dt, "微信", pm, cp, desc, +amt, tp, st, "AA与往来冲减", "餐饮美食", "朋友聚餐AA与代付回款")
                continue
            if dirc == "支出":
                # Check overrides/custom rules first, then peer transfers, then generic classifier
                ov_hit = None
                for ov in expense_overrides:
                    if row_matches(ov.get("match"), ctx):
                        ov_hit = (ov["cat_l1"], ov["cat_l2"])
                        break
                if ov_hit:
                    add_row(dt, "微信", pm, cp, desc, -amt, tp, st, "真实支出", ov_hit[0], ov_hit[1])
                elif tp == "群收款":
                    add_row(dt, "微信", pm, cp, desc, -amt, tp, st, "真实支出", "恋爱社交与人情", "同学群收款(聚餐/宿舍AA)")
                elif tp in ("转账", "微信红包（单发）", "微信红包（群红包）", "微信红包"):
                    add_row(dt, "微信", pm, cp, desc, -amt, tp, st, "真实支出", "恋爱社交与人情", "同学转账与社交红包")
                else:
                    c1, c2 = default_classify_expense(cp, desc, tp, "微信", custom_expense_rules, None, ctx)
                    add_row(dt, "微信", pm, cp, desc, -amt, tp, st, "真实支出", c1, c2)

    # B. Alipay rows
    if ali is not None and len(ali):
        for i, r in ali.iterrows():
            dt, cat, cp, desc, dirc, amt, pm, st = (
                r["dt"], str(r["raw_type"]), str(r["counterparty"]), str(r["desc"]),
                str(r["direction"]), float(r["amount"]), str(r["pay_method"]), str(r["status"]),
            )
            if i in ali_actual_overrides:
                amt = ali_actual_overrides[i]
            uses_bank = any(t in pm for t in tail_list)
            ctx = {"source": "支付宝", "source_kind": "alipay", "dt": dt, "raw_type": cat, "counterparty": cp, "desc": desc, "direction": dirc, "amt": +amt if dirc == "收入" else -amt, "pay_method": pm}
            if st == "交易关闭":
                if uses_bank and dirc == "支出":
                    add_row(dt, "支付宝", pm, cp, desc, -amt, cat, st, "内部互转与退款", "退款冲销", "支付宝交易关闭(银行卡原扣)")
                continue
            if amt == 0.0 or "哈啰骑行卡" in pm or ("支付宝小荷包" in cp and owner_name and owner_name in cp):
                continue
            pt = check_passthrough(ctx)
            if pt:
                s_amt = +amt if dirc == "收入" else -amt
                add_row(dt, "支付宝", pm, cp, desc, s_amt, cat, st, "内部互转与退款", "过账与周转", pt[0], pt[1])
                continue
            if dirc == "不计收支":
                if "收益发放" in desc:
                    add_row(dt, "支付宝", pm, cp, desc, +amt, cat, st, "真实收入", "利息与返现", "余额宝收益")
                elif "蚂蚁财富" in cp:
                    if "卖出至余额宝" in desc or "转出至余额宝" in desc:
                        add_row(dt, "支付宝", pm, cp, desc, +amt, cat, st, "投资理财流转", "投资赎回/转出", "蚂蚁财富基金赎回")
                    elif "买入" in desc:
                        add_row(dt, "支付宝", pm, cp, desc, -amt, cat, st, "投资理财流转", "投资申购/转入", "蚂蚁财富基金买入")
                elif st == "退款成功":
                    ro = check_refund_override(ctx)
                    if ro:
                        add_row(dt, "支付宝", pm, cp, desc, +amt, cat, st, "真实支出", ro[0], ro[1], "退款冲减原支出")
                    else:
                        # Check if paired with a paid 交易关闭 row of same amount
                        closed_pool = ali[(ali["status"] == "交易关闭") & (ali["direction"] == "支出") & (~ali["pay_method"].astype(str).isin(["", "nan", "None"]))]
                        has_closed = len(closed_pool[(closed_pool["amount"] - amt).abs() <= 0.02]) > 0
                        if has_closed:
                            add_row(dt, "支付宝", pm, cp, desc, +amt, cat, st, "内部互转与退款", "退款冲销", "支付宝交易关闭(退款)")
                        else:
                            c1, c2 = default_classify_expense(cp, desc, cat, "支付宝", custom_expense_rules, expense_overrides, ctx)
                            add_row(dt, "支付宝", pm, cp, desc, +amt, cat, st, "真实支出", c1, c2, "退款冲减原支出")
                continue
            if dirc == "收入":
                hit = check_income_or_aa(ctx)
                if hit:
                    add_row(dt, "支付宝", pm, cp, desc, +amt, cat, st, hit[0], hit[1], hit[2])
                elif any(k in f"{cp} {desc}" for k in ("报销", "还款")):
                    add_row(dt, "支付宝", pm, cp, desc, +amt, cat, st, "AA与往来冲减", "餐饮美食", "报销/还款/AA回款")
                else:
                    add_row(dt, "支付宝", pm, cp, desc, +amt, cat, st, "真实收入", "其他收入", "支付宝其他收入")
                continue
            if dirc == "支出":
                ov_hit = None
                for ov in expense_overrides:
                    if row_matches(ov.get("match"), ctx):
                        ov_hit = (ov["cat_l1"], ov["cat_l2"])
                        break
                if ov_hit:
                    add_row(dt, "支付宝", pm, cp, desc, -amt, cat, st, "真实支出", ov_hit[0], ov_hit[1])
                elif "支付宝小荷包" in cp:
                    add_row(dt, "支付宝", pm, cp, desc, -amt, cat, st, "真实支出", "恋爱社交与人情", "伴侣共同储蓄/小荷包")
                elif cat == "转账红包":
                    add_row(dt, "支付宝", pm, cp, desc, -amt, cat, st, "真实支出", "恋爱社交与人情", "同学转账与社交红包")
                else:
                    c1, c2 = default_classify_expense(cp, desc, cat, "支付宝", custom_expense_rules, None, ctx)
                    add_row(dt, "支付宝", pm, cp, desc, -amt, cat, st, "真实支出", c1, c2)

        for _, r in ali_yeb_closed.iterrows():
            add_row(r["dt"], "支付宝", r["pay_method"], r["counterparty"], r["desc"], -float(r["amount"]), r["raw_type"], r["status"], "内部互转与退款", "退款冲销", "支付宝交易关闭(余额宝原扣)")

    # C. Unmatched Bank rows
    for aid, bf in bank_frames.items():
        mb = matched_by_bank[aid]
        disp = banks[aid]["meta"]["display_label"]
        for i, r in bf.iterrows():
            if i in mb:
                continue
            dt, rt, cp, desc, ch, amt = (
                r["dt"], str(r["raw_type"]), str(r["counterparty"]),
                str(r["desc"]), str(r["channel"]), float(r["amount"]),
            )
            ctx = {"source": aid, "source_kind": "bank", "dt": dt, "raw_type": rt, "counterparty": cp, "desc": desc, "direction": "收入" if amt > 0 else "支出", "amt": amt, "pay_method": disp}

            pt = check_passthrough(ctx)
            if pt:
                add_row(dt, disp, disp, cp, f"{rt}-{desc}".strip("-"), amt, rt, ch, "内部互转与退款", "过账与周转", pt[0], pt[1])
                continue
            # Own-account internal transfer (between user's own bank cards)
            if owner_name and cp == owner_name and any(k in rt for k in ("转账", "跨行转账", "行内转账")):
                add_row(dt, disp, disp, cp, f"{rt}-{desc}".strip("-"), amt, rt, ch, "内部互转与退款", "内部互转", "本人银行卡互转")
                continue
            # ATM Cash Deposits / Withdrawals
            if any(k in rt for k in ("自助存款", "现金存入", "ATM存", "无卡存款")):
                add_row(dt, disp, disp, "ATM自助存款", "线下现金存入", amt, rt, ch, "线下现金存入", "现金存入", "ATM自助存款")
                continue
            if any(k in rt for k in ("ATM取", "自助取款", "现金支取")):
                add_row(dt, disp, disp, "ATM取现", "线下现金取出", amt, rt, ch, "线下现金存入", "现金取出", "ATM取现")
                continue
            # Bank cashback/rebate adjustment (both positive rebate and negative clawback)
            if "rebate" in cp.lower():
                add_row(dt, disp, disp, cp, desc or "银行卡返现/调整", amt, rt, ch, "真实收入", "利息与返现", "银行卡/跨境返现")
                continue
            # Configured income or AA rules
            if amt > 0:
                hit = check_income_or_aa(ctx)
                if hit:
                    add_row(dt, disp, disp, cp, desc or rt, amt, rt, ch, hit[0], hit[1], hit[2])
                    continue
            # Investment rules (config + built-in)
            inv_hit = None
            comb = f"{rt} {cp} {desc}"
            for invr in investment_rules:
                if row_matches(invr.get("match"), ctx):
                    pmap = invr.get("platform_map", {})
                    plat = next((v for k, v in pmap.items() if k in comb), invr.get("default_platform", "基金/证券理财"))
                    inv_hit = plat
                    break
            if inv_hit is None:
                if any(k in rt for k in ("申购", "基金理财", "基金购买", "金融付款", "公募基金", "银证")) or (any(k in cp for k in ("基金", "证券")) and any(k in rt for k in ("入账", "转账", "银证", "快捷支付", "申购", "赎回"))):
                    for kw, pn in (("嘉实", "嘉实基金"), ("易方达", "易方达基金"), ("中银", "中银基金"), ("华夏", "华夏基金"), ("广发", "广发基金"), ("南方", "南方基金"), ("蚂蚁", "蚂蚁财富基金"), ("证券", f"{cp[:6]}(银证转账)")):
                        if kw in comb:
                            inv_hit = pn
                            break
                    if inv_hit is None:
                        inv_hit = f"{disp}渠道基金" if "基金购买" in rt else "其他基金理财"
            if inv_hit is not None:
                c1 = "投资申购/转入" if amt < 0 else "投资赎回/转出"
                add_row(dt, disp, disp, cp, f"{rt}-{desc}".strip("-"), amt, rt, ch, "投资理财流转", c1, inv_hit)
                continue
            # Built-in bank income patterns
            if amt > 0:
                if any(k in rt for k in ("退款", "退货")):
                    ro = check_refund_override(ctx)
                    c1, c2 = ro if ro else default_classify_expense(cp, desc, rt, disp, custom_expense_rules, expense_overrides, ctx)
                    add_row(dt, disp, disp, cp, f"退款-{rt}-{desc}".strip("-"), amt, rt, ch, "真实支出", c1, c2, "银行直连消费退款冲减")
                    continue
                if "助学金" in rt or "助学金" in desc:
                    add_row(dt, disp, disp, cp, desc or rt, amt, rt, ch, "真实收入", "奖助学金", "国家研究生助学金")
                elif "奖学金" in rt or "奖学金" in desc:
                    add_row(dt, disp, disp, cp, desc or rt, amt, rt, ch, "真实收入", "奖助学金", "学业奖学金")
                elif any(k in f"{rt} {desc}" for k in ("工资", "代发薪", "薪资", "奖金")):
                    add_row(dt, disp, disp, cp, desc or rt, amt, rt, ch, "真实收入", "主业薪资", "工资与奖金")
                elif any(k in rt for k in ("结息", "利息")):
                    add_row(dt, disp, disp, cp or disp, "活期结息", amt, rt, ch, "真实收入", "利息与返现", "银行存款利息")
                elif "rebate" in cp.lower() or "返现" in comb:
                    add_row(dt, disp, disp, cp, desc or "银行卡返现", amt, rt, ch, "真实收入", "利息与返现", "银行卡/跨境返现")
                else:
                    # Could be positive refund without 退款 keyword (e.g., cross-border card refund)
                    ro = check_refund_override(ctx)
                    if ro:
                        add_row(dt, disp, disp, cp, f"退款-{rt}-{desc}".strip("-"), amt, rt, ch, "真实支出", ro[0], ro[1], "银行直连退款冲减")
                    else:
                        add_row(dt, disp, disp, cp, desc or rt, amt, rt, ch, "真实收入", "其他收入", f"{disp}其他入账")
                continue
            # Bank outflow expense
            c1, c2 = default_classify_expense(cp, desc, rt, disp, custom_expense_rules, expense_overrides, ctx)
            add_row(dt, disp, disp, cp, f"{rt}-{desc}".strip("-"), amt, rt, ch, "真实支出", c1, c2)

    df = pd.DataFrame(rows).sort_values("dt").reset_index(drop=True)
    df["dt_ts"] = pd.to_datetime(df["dt"])

    # In partial-bank mode, detect one-sided own-bank transfers (counterpart bank card was NOT imported)
    own_mask = (df["flow_type"] == "内部互转与退款") & (df["cat_l2"] == "本人银行卡互转")
    own_idxs = df[own_mask].index.tolist()
    if own_idxs:
        paired_own = set()
        for ii in own_idxs:
            if ii in paired_own:
                continue
            a1 = float(df.loc[ii, "signed_amt"])
            t1 = df.loc[ii, "dt_ts"]
            s1 = df.loc[ii, "source"]
            for jj in own_idxs:
                if jj <= ii or jj in paired_own:
                    continue
                if df.loc[jj, "source"] != s1 and abs(float(df.loc[jj, "signed_amt"]) + a1) <= 0.02 and abs((df.loc[jj, "dt_ts"] - t1).total_seconds()) <= 72 * 3600:
                    paired_own.update([ii, jj])
                    break
        for ii in own_idxs:
            if ii not in paired_own:
                df.loc[ii, "flow_type"] = "跨账户外部划转"
                df.loc[ii, "cat_l1"] = "本人未导入账户划转"
                df.loc[ii, "cat_l2"] = "转出至未导入本人卡" if float(df.loc[ii, "signed_amt"]) < 0 else "自未导入本人卡转入"

    # HARD RECONCILIATION CHECK
    ledger_sum = round(float(df["signed_amt"].sum()), 2)
    discrepancy = round(ledger_sum - target_liquid_delta, 2)
    internal_sum = round(float(df[df["flow_type"] == "内部互转与退款"]["signed_amt"].sum()), 2)
    print(f"================ HARD RECONCILIATION CHECK ================")
    print(f"Master Ledger rows:         {len(df)}")
    print(f"Master Ledger signed_amt:   {ledger_sum:+10.2f}")
    print(f"Target Liquid Cash Delta:   {target_liquid_delta:+10.2f}")
    print(f"RECONCILIATION DISCREPANCY: {discrepancy:+10.2f}")
    print(f"Internal/Refund net sum:    {internal_sum:+10.2f} (should be 0.00)")

    if abs(discrepancy) >= 0.02 and not allow_unreconciled:
        err_lines = [
            f"RECONCILIATION FAILED! discrepancy={discrepancy:+.2f}, internal_sum={internal_sum:+.2f}",
            "Account deltas:",
        ]
        for a in account_summaries:
            err_lines.append(f"  {a['label']}: delta={a['delta']:+.2f}")
        if abs(internal_sum) >= 0.01:
            err_lines.append("\nNon-zero Internal/Refund subcategories:")
            grp = df[df["flow_type"] == "内部互转与退款"].groupby(["cat_l1", "cat_l2"])["signed_amt"].agg(["count", "sum"])
            err_lines.append(grp.to_string())
        (out_dir / "reconcile_error.txt").write_text("\n".join(err_lines), encoding="utf-8")
        raise SystemExit("\n".join(err_lines))

    # Save master ledger
    df.drop(columns=["dt_ts"]).to_csv(out_dir / "master_ledger.csv", index=False, encoding="utf-8-sig")

    # Split views
    inc = df[df["flow_type"] == "真实收入"].copy()
    exp = df[df["flow_type"] == "真实支出"].copy()
    exp["spend"] = -exp["signed_amt"]
    aa = df[df["flow_type"] == "AA与往来冲减"].copy()
    inv = df[df["flow_type"] == "投资理财流转"].copy()
    cash_dep = df[df["flow_type"] == "线下现金存入"].copy()
    ext_tr = df[df["flow_type"] == "跨账户外部划转"].copy()

    # 1-to-1 Refund Netting (active_tx)
    exp_net = exp.copy()
    exp_net["net_spend"] = exp_net["spend"]
    exp_net["is_refund_row"] = exp_net["spend"] < 0
    neg_rows = exp_net[exp_net["spend"] < 0]
    unmatched_refunds = []
    for n_idx, nr in neg_rows.iterrows():
        ref_amt = abs(float(nr["spend"]))
        cands = exp_net[
            (exp_net["net_spend"] > 0) & (~exp_net["is_refund_row"])
            & (exp_net["cat_l2"] == nr["cat_l2"]) & (exp_net["source"] == nr["source"])
            & (exp_net["dt_ts"] >= nr["dt_ts"] - pd.Timedelta(days=35))
            & (exp_net["dt_ts"] <= nr["dt_ts"] + pd.Timedelta(days=2))
        ]
        exact = cands[(cands["net_spend"] - ref_amt).abs() <= 0.02]
        if len(exact) > 0:
            best_i = exact.index[-1]
            exp_net.loc[best_i, "net_spend"] = round(exp_net.loc[best_i, "net_spend"] - ref_amt, 2)
            exp_net.loc[n_idx, "net_spend"] = 0.0
        else:
            partial = cands[cands["net_spend"] >= ref_amt - 0.01].copy()
            if len(partial) > 0:
                cp_n = str(nr["counterparty"])[:4]
                partial["cp_hit"] = partial["counterparty"].astype(str).apply(lambda s: 1 if cp_n and cp_n in s else 0)
                partial = partial.sort_values(["cp_hit", "dt_ts"], ascending=[False, False])
                best_i = partial.index[0]
                exp_net.loc[best_i, "net_spend"] = round(exp_net.loc[best_i, "net_spend"] - ref_amt, 2)
                exp_net.loc[n_idx, "net_spend"] = 0.0
            else:
                # Fallback: same cat_l2 across any source within 35d
                cands_any = exp_net[
                    (exp_net["net_spend"] >= ref_amt - 0.01) & (~exp_net["is_refund_row"])
                    & (exp_net["cat_l2"] == nr["cat_l2"])
                    & (exp_net["dt_ts"] >= nr["dt_ts"] - pd.Timedelta(days=35))
                    & (exp_net["dt_ts"] <= nr["dt_ts"] + pd.Timedelta(days=2))
                ]
                if len(cands_any) > 0:
                    best_i = cands_any.index[-1]
                    exp_net.loc[best_i, "net_spend"] = round(exp_net.loc[best_i, "net_spend"] - ref_amt, 2)
                    exp_net.loc[n_idx, "net_spend"] = 0.0
                else:
                    unmatched_refunds.append({
                        "idx": int(n_idx), "date": nr["date"], "source": nr["source"],
                        "counterparty": nr["counterparty"], "desc": nr["desc"],
                        "cat_l1": nr["cat_l1"], "cat_l2": nr["cat_l2"], "amt": ref_amt,
                    })

    active_tx = exp_net[exp_net["net_spend"] > 0.005].copy()
    active_tx.drop(columns=["dt_ts"]).to_csv(out_dir / "active_tx.csv", index=False, encoding="utf-8-sig")

    # Core Aggregates
    total_inc = round(float(inc["signed_amt"].sum()), 2)
    gross_exp = round(float(exp["spend"].sum()), 2)
    total_aa = round(float(aa["signed_amt"].sum()), 2)
    net_exp = round(gross_exp - total_aa, 2)
    op_surplus = round(total_inc - net_exp, 2)
    savings_rate = round((op_surplus / total_inc * 100.0) if total_inc > 0 else 0.0, 1)
    offline_cash = round(float(cash_dep["signed_amt"].sum()), 2)
    ext_tr_net = round(float(ext_tr["signed_amt"].sum()), 2)
    inv_net_out = round(float(-inv["signed_amt"].sum()), 2)
    wealth_acc = round(op_surplus + offline_cash, 2)

    inc_grp_cfg = meta_cfg.get("income_groups", {})
    prim_label = inc_grp_cfg.get("primary_label", "固定规律收入")
    prim_cats = set(inc_grp_cfg.get("primary_cats", ["家庭支持", "主业薪资"]))
    sec_label = inc_grp_cfg.get("secondary_label", "自筹/浮动收入")
    inc_primary = round(float(inc[inc["cat_l1"].isin(prim_cats)]["signed_amt"].sum()), 2)
    inc_secondary = round(total_inc - inc_primary, 2)

    # Monthly array
    all_months = sorted(df["month"].unique())
    month_notes = cfg.get("insights", {}).get("month_notes", {})
    monthly_list = []
    for m in all_months:
        m_ip = round(float(inc[(inc["month"] == m) & (inc["cat_l1"].isin(prim_cats))]["signed_amt"].sum()), 2)
        m_is = round(float(inc[(inc["month"] == m) & (~inc["cat_l1"].isin(prim_cats))]["signed_amt"].sum()), 2)
        m_inc = round(m_ip + m_is, 2)
        m_gr = round(float(exp[exp["month"] == m]["spend"].sum()), 2)
        m_aa = round(float(aa[aa["month"] == m]["signed_amt"].sum()), 2)
        m_net = round(m_gr - m_aa, 2)
        m_surp = round(m_inc - m_net, 2)
        m_inv = round(float(-inv[inv["month"] == m]["signed_amt"].sum()), 2)
        m_cash = round(float(cash_dep[cash_dep["month"] == m]["signed_amt"].sum()), 2)
        monthly_list.append({
            "month": m,
            "m": f"{int(m[5:7]):02d}月",
            "inc_primary": m_ip,
            "inc_secondary": m_is,
            "inc": m_inc,
            "gross": m_gr,
            "aa": m_aa,
            "net": m_net,
            "surp": m_surp,
            "inv": m_inv,
            "cash": m_cash,
            "note": month_notes.get(m, ""),
        })

    # Categories L1 -> L2 (with exact AA netting on L1 and mapped L2)
    aa_l1_map = aa.groupby("cat_l1")["signed_amt"].sum().to_dict()
    aa_l2_target_map = cfg.get("aa_l2_offset_targets", {
        "餐饮美食": "外卖与校外正餐",
        "恋爱社交与人情": "伴侣转账与红包",
    })
    categories_list = []
    color_palette = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)", "var(--chart-6)", "var(--primary)", "var(--chart-2)", "var(--muted-foreground)", "var(--muted-foreground)"]
    l1_order = (exp.groupby("cat_l1")["spend"].sum() - pd.Series(aa_l1_map).reindex(exp["cat_l1"].unique(), fill_value=0)).sort_values(ascending=False)
    for idx, c1 in enumerate(l1_order.index):
        sub_e = exp[exp["cat_l1"] == c1]
        gr = round(float(sub_e["spend"].sum()), 2)
        aa_v = round(float(aa_l1_map.get(c1, 0.0)), 2)
        nv = round(gr - aa_v, 2)
        l2_grp = sub_e.groupby("cat_l2")["spend"].sum().sort_values(ascending=False)
        subs = []
        target_l2 = aa_l2_target_map.get(c1)
        aa_applied = False
        for c2, v2 in l2_grp.items():
            v2_net = round(float(v2), 2)
            label2 = c2
            if aa_v > 0 and not aa_applied and (c2 == target_l2 or (target_l2 not in l2_grp.index and len(subs) == 0)):
                v2_net = round(v2_net - aa_v, 2)
                label2 = f"{c2}（已冲减AA ¥{aa_v:,.0f}）"
                aa_applied = True
            subs.append({"n": label2, "raw_l2": c2, "v": v2_net})
        subs.sort(key=lambda x: x["v"], reverse=True)
        # Ensure exact cent sum match
        diff_sub = round(nv - sum(s["v"] for s in subs), 2)
        if abs(diff_sub) > 0.001 and subs:
            subs[0]["v"] = round(subs[0]["v"] + diff_sub, 2)
        categories_list.append({
            "name": c1,
            "count": int(len(sub_e)),
            "gross": gr,
            "aa": aa_v,
            "net": nv,
            "pct": round(nv / net_exp * 100.0, 2) if net_exp > 0 else 0.0,
            "color": color_palette[idx % len(color_palette)],
            "subs": subs,
        })

    # Three-tier split
    tier_cfg = cfg.get("tier_mapping", DEFAULT_TIER_MAP)
    l2_to_tier = {}
    for tname, l2_list in tier_cfg.items():
        for l2n in l2_list:
            l2_to_tier[l2n] = tname
    tier_totals = {"基础刚需": 0.0, "成长与健康投资": 0.0, "弹性享受与社交": 0.0}
    for c in categories_list:
        for s in c["subs"]:
            tname = l2_to_tier.get(s["raw_l2"], "弹性享受与社交")
            tier_totals[tname] = round(tier_totals[tname] + s["v"], 2)
    tier_desc = cfg.get("insights", {}).get("tier_descriptions", {})
    need_cov = round((inc_secondary / tier_totals["基础刚需"] * 100.0) if tier_totals["基础刚需"] > 0 else 0.0, 1)
    three_tiers = [
        {
            "name": "基础刚需支出", "amount": tier_totals["基础刚需"],
            "pct": round(tier_totals["基础刚需"] / net_exp * 100.0, 1) if net_exp > 0 else 0.0,
            "color": "var(--chart-1)",
            "desc": tier_desc.get("基础刚需") or (f"{sec_label} ¥{inc_secondary:,.0f} 覆盖基础刚需 {need_cov:.1f}%" if life_stage == "student" else "餐饮正餐、日常通勤、通讯居住、医疗护理等底线刚需"),
        },
        {
            "name": "成长与健康投资", "amount": tier_totals["成长与健康投资"],
            "pct": round(tier_totals["成长与健康投资"] / net_exp * 100.0, 1) if net_exp > 0 else 0.0,
            "color": "var(--chart-2)",
            "desc": tier_desc.get("成长与健康投资") or "健身运动、AI/数字订阅、数码生产力硬件与技能学习",
        },
        {
            "name": "弹性享受与社交", "amount": tier_totals["弹性享受与社交"],
            "pct": round(tier_totals["弹性享受与社交"] / net_exp * 100.0, 1) if net_exp > 0 else 0.0,
            "color": "var(--chart-4)",
            "desc": tier_desc.get("弹性享受与社交") or "旅行酒店、休闲娱乐、服饰购物、社交礼物、奶茶零食",
        },
    ]

    # Income items
    income_items = []
    for (c1, c2), grp in inc.groupby(["cat_l1", "cat_l2"]):
        v = round(float(grp["signed_amt"].sum()), 2)
        tag = prim_label[:4] if c1 in prim_cats else sec_label[:4]
        color = "var(--chart-4)" if c1 in prim_cats else "var(--chart-2)"
        income_items.append({
            "name": f"{c2}（{len(grp)} 笔）", "cat_l1": c1, "cat_l2": c2,
            "tag": tag, "count": int(len(grp)), "v": v,
            "pct": round(v / total_inc * 100.0, 1) if total_inc > 0 else 0.0,
            "color": color,
        })
    income_items.sort(key=lambda x: x["v"], reverse=True)

    # Ticket Size Distribution (STRICTLY REFUND-NETTED active_tx!)
    bins = [0, 10, 20, 50, 100, 300, 1000, 10000000]
    labels = ["≤10 元", "10–20 元", "20–50 元", "50–100 元", "100–300 元", "300–1000 元", ">1000 元"]
    active_tx["bucket"] = pd.cut(active_tx["net_spend"], bins=bins, labels=labels)
    btab = active_tx.groupby("bucket", observed=False)["net_spend"].agg(["count", "sum"])
    tickets_list = []
    tot_act_cnt = max(1, len(active_tx))
    tot_act_sum = max(0.01, float(active_tx["net_spend"].sum()))
    for lbl in labels:
        c = int(btab.loc[lbl, "count"])
        s = round(float(btab.loc[lbl, "sum"]), 2)
        tickets_list.append({
            "k": lbl, "count": c, "sum": s,
            "cnt_pct": round(c / tot_act_cnt * 100.0, 1),
            "sum_pct": round(s / tot_act_sum * 100.0, 1),
        })

    # Time Slots (STRICTLY REFUND-NETTED active_tx!)
    active_tx["hour"] = active_tx["dt_ts"].dt.hour
    slot_order = [
        ("早间 06–11", lambda h: 6 <= h < 11, "var(--chart-2)"),
        ("午间 11–14", lambda h: 11 <= h < 14, "var(--chart-1)"),
        ("下午 14–17", lambda h: 14 <= h < 17, "var(--chart-3)"),
        ("晚间 17–21", lambda h: 17 <= h < 21, "var(--primary)"),
        ("夜间 21–24", lambda h: 21 <= h < 24, "var(--chart-4)"),
        ("深夜 00–06", lambda h: 0 <= h < 6, "var(--error)"),
    ]
    slots_list = []
    for slbl, fn, col in slot_order:
        sub = active_tx[active_tx["hour"].apply(fn)]
        c = int(len(sub))
        s = round(float(sub["net_spend"].sum()), 2)
        slots_list.append({
            "k": slbl, "count": c, "sum": s,
            "avg": round(s / c, 2) if c > 0 else 0.0, "color": col,
        })

    # Top 12 Brand-Normalized Merchants (active_tx, excluding peer transfers)
    peer_l2s = {"伴侣转账与红包", "同学转账与社交红包", "同学群收款(聚餐/宿舍AA)", "亲友往来"}
    non_tr = active_tx[~active_tx["cat_l2"].isin(peer_l2s)].copy()
    non_tr["brand"] = non_tr.apply(lambda r: normalize_brand(r, brand_rules), axis=1)
    m_grp = non_tr.groupby("brand")["net_spend"].agg(["count", "sum"]).sort_values("sum", ascending=False).head(12)
    top_merchants = [
        {"name": b, "count": int(r["count"]), "sum": round(float(r["sum"]), 2), "avg": round(float(r["sum"]) / max(1, int(r["count"])), 2)}
        for b, r in m_grp.iterrows()
    ]

    # Investment Summary by platform
    inv_table = []
    if len(inv):
        for plat, grp in inv.groupby("cat_l2"):
            buys = grp[grp["signed_amt"] < 0]
            sells = grp[grp["signed_amt"] > 0]
            b_sum = round(float(-buys["signed_amt"].sum()), 2)
            s_sum = round(float(sells["signed_amt"].sum()), 2)
            inv_table.append({
                "platform": plat,
                "buy_count": int(len(buys)), "buy": b_sum,
                "sell_count": int(len(sells)), "sell": s_sum,
                "net": round(b_sum - s_sum, 2),
            })
        inv_table.sort(key=lambda x: x["net"], reverse=True)

    # Waterfall bridge
    waterfall = [
        {"label": "电子收入", "val": total_inc, "start": 0.0, "end": total_inc, "color": "var(--success)", "txt": f"+{round(total_inc):,}"},
        {"label": "个人净支出", "val": -net_exp, "start": total_inc, "end": op_surplus, "color": "var(--error)", "txt": f"-{round(net_exp):,}"},
        {"label": "收支结余", "val": op_surplus, "start": 0.0, "end": op_surplus, "color": "var(--warning)", "txt": f"{'+' if op_surplus >= 0 else ''}{round(op_surplus):,}"},
    ]
    cur_lvl = op_surplus
    if abs(offline_cash) > 0.01:
        nxt = round(cur_lvl + offline_cash, 2)
        waterfall.append({"label": "线下存取现", "val": offline_cash, "start": cur_lvl, "end": nxt, "color": "var(--chart-2)", "txt": f"{'+' if offline_cash >= 0 else ''}{round(offline_cash):,}"})
        cur_lvl = nxt
    if abs(ext_tr_net) > 0.01:
        nxt = round(cur_lvl + ext_tr_net, 2)
        waterfall.append({"label": "外部本人卡", "val": ext_tr_net, "start": cur_lvl, "end": nxt, "color": "var(--chart-5)", "txt": f"{'+' if ext_tr_net >= 0 else ''}{round(ext_tr_net):,}"})
        cur_lvl = nxt
    if abs(inv_net_out) > 0.01:
        nxt = round(cur_lvl - inv_net_out, 2)
        waterfall.append({"label": "理财净投入", "val": -inv_net_out, "start": cur_lvl, "end": nxt, "color": "var(--primary)", "txt": f"{'-' if inv_net_out >= 0 else '+'}{round(abs(inv_net_out)):,}"})
        cur_lvl = nxt
    waterfall.append({"label": "现金净变动", "val": target_liquid_delta, "start": 0.0, "end": target_liquid_delta, "color": "var(--chart-3)", "txt": f"{'+' if target_liquid_delta >= 0 else ''}{round(target_liquid_delta):,}"})

    # Days span
    days_span = max(1, (pd.to_datetime(end_date) - pd.to_datetime(start_date)).days + 1)

    reconc_obj = {
        "total_income": total_inc,
        "income_primary": inc_primary,
        "income_secondary": inc_secondary,
        "income_secondary_pct": round(inc_secondary / total_inc * 100.0, 1) if total_inc > 0 else 0.0,
        "gross_expense": gross_exp,
        "aa_offset": total_aa,
        "net_expense": net_exp,
        "monthly_avg_net_expense": round(net_exp / max(1, len(monthly_list)), 2),
        "daily_avg_net_expense": round(net_exp / days_span, 2),
        "operating_surplus": op_surplus,
        "savings_rate_pct": savings_rate,
        "offline_cash_net": offline_cash,
        "external_transfer_net": ext_tr_net,
        "total_wealth_accumulation": wealth_acc,
        "net_investment_outflow": inv_net_out,
        "liquid_cash_delta": target_liquid_delta,
        "discrepancy": discrepancy,
        "active_tx_count": int(len(active_tx)),
        "active_tx_sum": round(float(active_tx["net_spend"].sum()), 2),
        "unmatched_refunds": unmatched_refunds,
        "accounts": account_summaries,
    }

    insights_cfg = cfg.get("insights", {})
    health_score = insights_cfg.get("health_score") or compute_auto_health_score(reconc_obj, three_tiers, inv_table, life_stage)
    audits = insights_cfg.get("audits") or build_default_audits(active_tx, exp, inv_table, monthly_list)
    simulator = insights_cfg.get("simulator") or build_default_simulator(reconc_obj, categories_list, life_stage)

    # Data scope notice for wallet-only or partial-bank datasets
    if data_scope == "wallet_only":
        cards_txt = "、".join(unprovided_cards[:5]) + (" 等" if len(unprovided_cards) > 5 else "")
        data_scope_notice = (
            f"口径提示（纯支付平台模式）：本次仅导入微信/支付宝流水，已完整计入通过平台绑定银行卡支付的全部消费"
            + (f"（涉及未导入流水的银行卡：{cards_txt}）" if cards_txt else "")
            + "；不含银行端直连收入（如工资/奖助学金）、银行端直连消费/理财及银行卡期初期末余额。若账面出现较大赤字，通常源于主要收入入账在未导入的银行卡中。"
        )
    elif data_scope == "partial_bank":
        cards_txt = "、".join(unprovided_cards[:5]) + (" 等" if len(unprovided_cards) > 5 else "")
        data_scope_notice = (
            f"口径提示（部分银行卡模式）：除已导入银行卡外，微信/支付宝账单还涉及未导入流水的银行卡（{cards_txt}）；"
            "经支付平台由这些卡扣款的消费已完整纳入统计，但这些卡上的银行直连收入、理财与余额未计入本次范围。"
        )
    else:
        data_scope_notice = ""

    summary = {
        "meta": {
            "period_label": meta_cfg.get("period_label", f"{start_date}至{end_date}"),
            "start_date": start_date,
            "end_date": end_date,
            "days_span": days_span,
            "title": meta_cfg.get("title", "个人财务分析看板"),
            "subtitle": meta_cfg.get("subtitle", "多账户穿透审计 · 收支结构复盘 · 预算规划"),
            "life_stage": life_stage,
            "age": meta_cfg.get("age"),
            "data_scope": data_scope,
            "unprovided_cards": unprovided_cards,
            "data_scope_notice": data_scope_notice,
            "account_count": len(account_summaries),
            "raw_total_rows": raw_total_rows,
            "master_rows": int(len(df)),
            "income_primary_label": prim_label,
            "income_secondary_label": sec_label,
            "overview_waterfall_note": insights_cfg.get("overview_waterfall_note", "说明：已剔除跨渠道重复记账、内部互转与全额退款；投资本金流转单列核算，不计入日常消费。"),
            "monthly_headline_note": insights_cfg.get("monthly_headline_note", "点击任意月份柱条可下钻查看当月收支结构与特征备注。"),
        },
        "reconciliation": reconc_obj,
        "waterfall": waterfall,
        "three_tiers": three_tiers,
        "monthly": monthly_list,
        "categories": categories_list,
        "income_items": income_items,
        "tickets": tickets_list,
        "time_slots": slots_list,
        "top_merchants": top_merchants,
        "investments": inv_table,
        "health_score": health_score,
        "audits": audits,
        "simulator": simulator,
    }

    summary_path = out_dir / "analysis_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")

    # Write Audit Report
    other_pct = next((c["pct"] for c in categories_list if c["name"] == "其他消费"), 0.0)
    aud_lines = [
        "================ AUDIT REPORT ================",
        f"Reconciliation discrepancy: {discrepancy:+.2f} (target 0.00)",
        f"Unmatched refunds:          {len(unmatched_refunds)} {unmatched_refunds}",
        f"Active net-of-refund tx:    {len(active_tx)} rows, sum={active_tx['net_spend'].sum():.2f} vs gross_exp={gross_exp:.2f}",
        f"Other consumption share:    {other_pct:.2f}% (guideline: < 5.0%, ideal < 3.0%)",
        "\n--- L1 CATEGORY SUMMARY (NET) ---",
    ]
    for c in categories_list:
        aud_lines.append(f"  {c['name']:<12s} | cnt={c['count']:4d} | gross={c['gross']:9.2f} | aa={c['aa']:8.2f} | net={c['net']:9.2f} ({c['pct']:5.2f}%)")
    aud_lines.append("\n--- TOP 25 UNCATEGORIZED (其他消费) ITEMS ---")
    oth = exp[exp["cat_l1"] == "其他消费"]
    if len(oth):
        aud_lines.append(oth.groupby(["source", "counterparty"])["spend"].agg(["count", "sum"]).sort_values("sum", ascending=False).head(25).round(2).to_string())
    aud_lines.append("\n--- HIGH-SENSITIVITY CATEGORY AUDIT SAMPLES ---")
    for sc2 in ("城际出行与酒店", "电竞酒店", "数码硬件与配件", "AI工具与云端订阅", "健康与医疗", "伴侣礼物与约会"):
        sub = active_tx[active_tx["cat_l2"] == sc2].sort_values("net_spend", ascending=False)
        if len(sub):
            aud_lines.append(f"\n  [{sc2}] count={len(sub)}, sum={sub['net_spend'].sum():.2f}")
            for _, r in sub.head(20).iterrows():
                aud_lines.append(f"    {r['date']} | {r['source']:<6s} | {r['net_spend']:8.2f} | {r['counterparty'][:22]} | {r['desc'][:36]}")
    aud_lines.append("\n--- TOP 20 SINGLE TRANSACTIONS (REFUND-NETTED) ---")
    for _, r in active_tx.sort_values("net_spend", ascending=False).head(20).iterrows():
        aud_lines.append(f"  {r['date']} | {r['source']:<6s} | {r['net_spend']:8.2f} | {r['cat_l1']}/{r['cat_l2']} | {r['counterparty'][:20]} | {r['desc'][:30]}")
    aud_lines.append("\n--- TOP 12 BRAND-NORMALIZED MERCHANTS ---")
    for m in top_merchants:
        aud_lines.append(f"  {m['name']:<26s} | cnt={m['count']:4d} | sum={m['sum']:9.2f} | avg={m['avg']:7.2f}")

    (out_dir / "audit_report.txt").write_text("\n".join(aud_lines), encoding="utf-8")
    print(f"Saved master_ledger.csv, active_tx.csv, audit_report.txt, and {summary_path}")
    print(f"Audit snapshot: unmatched_refunds={len(unmatched_refunds)}, other_pct={other_pct:.2f}%")


def main():
    parser = argparse.ArgumentParser(description="Multi-channel financial reconciliation & audit engine.")
    parser.add_argument("--raw-dir", required=True, help="Directory containing extract_manifest.json and raw CSVs.")
    parser.add_argument("--out-dir", required=True, help="Output directory for working files and analysis_summary.json.")
    parser.add_argument("--mode", choices=["explore", "build"], required=True)
    parser.add_argument("--config", help="Path to run_config.json (required for --mode build).")
    parser.add_argument("--start-date", help="Optional start date YYYY-MM-DD (explore mode).")
    parser.add_argument("--end-date", help="Optional end date YYYY-MM-DD (explore mode).")
    parser.add_argument("--allow-unreconciled", action="store_true", help="Do not exit non-zero on discrepancy (debug only).")
    args = parser.parse_args()

    if args.mode == "explore":
        run_explore(args.raw_dir, args.out_dir, args.start_date, args.end_date)
    else:
        if not args.config:
            raise SystemExit("--config is required for --mode build")
        run_build(args.raw_dir, args.config, args.out_dir, args.allow_unreconciled)


if __name__ == "__main__":
    main()
