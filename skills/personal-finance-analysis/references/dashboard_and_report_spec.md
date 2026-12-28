# 数据契约、Excel 与离线 Finance Dashboard 规范

本技能通过两份 JSON 文件解耦“业务逻辑判断”与“确定性工程核算/渲染”：
1. **`run_config.json`**：每次分析时由 Agent 结合探查结果与用户画像动态编写的配置（存放于临时目录，绝不写入 Skill 目录）。
2. **`analysis_summary.json`**：由 `scripts/reconcile_and_audit.py --mode build` 唯一生成的单一数据源（SSOT），直接驱动 `export_excel.py`、`render_dashboard.py` 与 `verify_deliverables.py`。

---

## 一、`run_config.json` 配置结构（脱敏示例）

```json
{
  "meta": {
    "period_label": "2026年度",
    "start_date": "2026-01-01",
    "end_date": "2026-12-28",
    "title": "2026 年度个人财务分析看板",
    "subtitle": "全年收支全景复盘 · 多账户穿透审计 · 下阶段预算规划",
    "owner_name": "张三",
    "life_stage": "student",
    "age": 24,
    "income_groups": {
      "primary_label": "家庭支持",
      "primary_cats": ["家庭支持"],
      "secondary_label": "自筹收入(奖助/科研/兼职)"
    }
  },
  "accounts": {
    "bank_cards": [
      {"account_id": "ICBC_1234", "label": "工商银行储蓄卡 (1234)", "tail": "1234", "role": "奖助/定投主卡"},
      {"account_id": "BOC_5678", "label": "中国银行主卡 (5678)", "tail": "5678", "role": "日常消费/劳务卡"}
    ],
    "split_payments": [
      {
        "source": "alipay",
        "date_prefix": "2026-01-29",
        "pm_contains": "储蓄卡(5678)&余额宝",
        "nominal_amt": 74.00,
        "wallet_amt": 6.48,
        "note": "银行卡+余额宝组合支付拆单"
      }
    ]
  },
  "passthrough_rules": [
    {
      "label": "同分钟等额过账",
      "cat_l2": "同日过账/借款/押金",
      "match": {"source": "wechat", "counterparty_contains": "某同学", "date_prefix": "2026-07-02", "amt": 3000.0}
    },
    {
      "label": "ATM存现后立刻等额转出(疑似代存过账)",
      "cat_l2": "疑似代存过账",
      "match": {"source": "bank", "raw_type_contains": "自助存款", "date_prefix": "2026-01-21", "amt": 4100.0}
    }
  ],
  "income_rules": [
    {"match": {"source": "wechat", "counterparty_regex": "^(爸|妈)"}, "cat_l1": "家庭支持", "cat_l2_by_amt": {"2000.0": "父母月度生活费"}, "cat_l2": "父母额外资助与红包"},
    {"match": {"source": "bank", "raw_type_contains": "工资"}, "cat_l1": "主业薪资", "cat_l2": "月度工资"}
  ],
  "aa_rules": [
    {"match": {"source": "wechat", "counterparty_contains": "某伴侣"}, "cat_l1": "恋爱社交与人情", "cat_l2": "伴侣回转与红包冲减"},
    {"match": {"source": "wechat", "raw_type_exact": "群收款"}, "cat_l1": "餐饮美食", "cat_l2": "同学群收款/AA回款"}
  ],
  "investment_rules": [
    {"match": {"counterparty_regex": "基金|证券|蚂蚁财富"}, "platform_map": {"嘉实": "嘉实基金", "易方达": "易方达基金", "蚂蚁": "蚂蚁财富"}}
  ],
  "expense_overrides": [
    {"match": {"desc_contains": "枕套"}, "cat_l1": "日用与校园生活", "cat_l2": "宿舍家居改善"},
    {"match": {"source": "BOC_5678", "date_prefix": "2026-01-01", "amt": -9.90, "counterparty_exact": "抖音支付"}, "cat_l1": "餐饮美食", "cat_l2": "咖啡奶茶与甜品"}
  ],
  "refund_overrides": [
    {"match": {"source": "BOC_5678", "date_prefix": "2026-06-06", "amt": 39.90}, "cat_l1": "餐饮美食", "cat_l2": "外卖与校外正餐"}
  ],
  "custom_expense_rules": [],
  "brand_rules": [
    {"match_regex": "瑞幸|luckin", "brand": "瑞幸咖啡"}
  ],
  "tier_mapping": {
    "基础刚需": ["校内食堂与日常简餐", "外卖与校外正餐", "本地交通通勤", "通讯话费", "校园服务与杂项", "医疗健康与护理", "宿舍家居改善", "洗护美妆与理发", "学业与校园缴费", "手续费与杂项", "房租与物业水电", "食材生鲜买菜"],
    "成长与健康投资": ["健身运动", "AI工具与云端订阅", "数码硬件与配件", "职业技能与培训"]
  },
  "insights": {
    "health_score": {"total": 75, "dimensions": []},
    "month_notes": {"2026-01": "当月特征简述"},
    "overview_waterfall_note": "资金流向口径补充说明",
    "tier_descriptions": {"基础刚需": "", "成长与健康投资": "", "弹性享受与社交": ""},
    "monthly_headline_note": "月度收支趋势核心总结",
    "audits": [],
    "simulator": {}
  }
}
```

> 说明：阶段 3 首次运行 `--mode build` 时，`insights` 可以留空（脚本会自动生成合理的默认健康分、默认专项与默认模拟器以便快速预览）；待阶段 4 审计全清零后，再在阶段 5 填入针对该用户数据的精细 `insights`（`month_notes`, `audits`, `simulator`, `health_score`）重跑一次 `--mode build` 即可锁定最终 `analysis_summary.json`。

---

## 二、`analysis_summary.json` 核心契约

`reconcile_and_audit.py --mode build` 输出的 `analysis_summary.json` 包含以下顶层键：
- `meta`：周期、起止日期、天数、标题/副标题、原始总笔数、去重后主账本笔数、账户数、人生阶段、收入二分组名称。
- `reconciliation`：`total_income`, `gross_expense`, `aa_offset`, `net_expense`, `operating_surplus`, `savings_rate_pct`, `offline_cash_net`, `total_wealth_accumulation`, `net_investment_outflow`, `liquid_cash_delta`, `discrepancy`（必须 `== 0.00`）, `accounts`（各账户期初/期末/变动与角色）。
- `waterfall`：6 步资金流向勾稽桥数组（驱动 Tab 1 SVG 瀑布图）。
- `three_tiers`：3 层消费结构（`基础刚需` / `成长与健康投资` / `弹性享受与社交`）的金额、占比、说明，以及自筹/主业覆盖率。
- `monthly`：12 个月（或周期内各月）的 `month`, `label`, `inc_primary`, `inc_secondary`, `inc`, `gross`, `aa`, `net`, `surp`, `inv`, `cash`, `note`。
- `categories`：一级类目按净支出降序排列，每项含 `name`, `count`, `gross`, `aa`, `net`, `pct`, `color_idx`, `subs`（二级拆解数组，且 `sum(subs.v) == net` 精确到分）。
- `income_items`：收入二级构成数组（按金额降序，含 `name`, `tag`, `count`, `v`, `pct`）。
- `tickets`：基于 `active_tx`（净额化有效支出）的 7 档单笔金额分布（`<=10元`, `10-20元`, `20-50元`, `50-100元`, `100-300元`, `300-1000元`, `>1000元`），含笔数、笔数占比、金额、金额占比。
- `time_slots`：基于 `active_tx` 的全天 6 时段分布（`早间 06–11`, `午间 11–14`, `下午 14–17`, `晚间 17–21`, `夜间 21–24`, `深夜 00–06`），含笔数、金额、笔均。
- `top_merchants`：基于 `active_tx` 且剔除亲友转账的品牌归并 Top 12 商户（`name`, `count`, `sum`, `avg`）。
- `investments`：按渠道汇总的买入笔数/金额、赎回笔数/金额、净投入及总计。
- `health_score`：总分（0–100）及 4 维度分项评语。
- `audits`：Tab 4 的 4 张专项穿透卡片配置（支持 `list_card` / `stacked_bar_formula_card` / `hbar_card` / `table_card`）。
- `simulator`：Tab 5 交互式预算模拟器的基准收支、目标金名称与数值、滑块定义数组与 4 档动态诊断文案。

---

## 三、Excel 整理总账 5 表规范（`export_excel.py`）

输出文件名建议：`<PERIOD>个人财务整理总账.xlsx`（放置于用户工作区或指定输出目录）。
- 视觉样式：表头深海军蓝底白字（`#1E3A5F`）、微软雅黑 10pt、细灰边框（`#D1D5DB`）、合计行浅蓝底加粗（`#EBF1F6`）、千分位金额 `#,##0.00`、百分比 `0.0%`、首行冻结（`freeze_panes = "A2"`）、启用列筛选（`auto_filter`）。
- 5 张标准工作表：
  1. `年度总览与对账校验`（若非整年自动命名为 `周期总览与对账校验`）
  2. `月度收支趋势`
  3. `收支分类汇总`
  4. `投资理财流转`
  5. `统一清洗明细总账`

---

## 四、完全离线可迁移 Finance Dashboard HTML 规范（`render_dashboard.py`）

为确保该 HTML **在本地浏览器打开正常，且发送给任何他人（含断网、国内网络、微信/手机/Mac/Windows 浏览器）均 100% 正常渲染**，必须严格满足：
1. **零外部资源**：
   - 不引用任何 `<script src="http...">`（含 `gstatic.com`、`jsdelivr`、`unpkg` 等）；
   - 不引用任何 `<link rel="stylesheet" href="http...">` 或在线字体；
   - 全部样式用原生现代 CSS 内联于 `<style>`，全部图表用原生内联 SVG + Vanilla JS 渲染。
2. **双模式主题兼容**：
   - 优先读取宿主注入的语义变量（如 Antigravity 的 `--background`, `--foreground`, `--card`, `--border`, `--primary`, `--chart-1..6`），同时提供完整的浅色/深色 Fallback 调色板；
   - 自动响应系统 `prefers-color-scheme: dark`，并在页头内置一键「浅色 / 深色」主题切换按钮。
3. **5-Tab 交互架构**：
   - `1. 总览与勾稽`：KPI 四卡 + SVG 资金流向勾稽桥 + 三层结构进度条 + 各账户变动 + 财务健康评分拆解；
   - `2. 月度与行为节律`：可点击下钻的月度收支柱状+结余折线图 + 选中月详情栏 + 净额化单笔分布 + 全天 6 时段与深夜预警；
   - `3. 收支结构下钻`：可点击任意 L1 类目查看 L2 二级明细 + 收入结构 + 品牌归并 Top 12 商户表；
   - `4. 专项穿透审计`：4 张数据驱动专项卡（支持清单、双系列堆叠月度趋势+三列口径公式卡、横条图、表格）；
   - `5. 未来预算模拟器`：动态滑块 + 实时预测 KPI + 目标进度条 + 一键重置推荐方案。
4. **可审计数据注入**：
   - 全部动态数据封装在单一 `<script id="dashboard-data" type="application/json">...</script>` 块中，既防 XSS/语法转义错乱，也便于 `verify_deliverables.py` 直接 `json.loads()` 做精确到分的自动化校验！
