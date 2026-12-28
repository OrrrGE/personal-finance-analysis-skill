# 个人财务分析 Skill（Personal Finance Analysis Skill）

> 面向 **Antigravity / Claude Code / Codex / OpenCode** 等 AI Coding Agent 的端到端个人财务流水整理、跨渠道零误差对账与交互式可视化看板技能。

将散落在**微信支付、支付宝、工商银行、中国银行**等等常见银行账户中的原始账单（PDF / Excel / CSV）与可选个人信息（年龄、所处人生阶段、城市/财务目标等）转化为两份经精确到分校验的成品：

1. **专业多表 Excel 整理总账**（`<周期>个人财务整理总账.xlsx`）：5 张规范排版工作表（年度总览与对账校验、月度收支趋势、收支分类汇总、投资理财流转、统一清洗明细总账）。
2. **完全离线可迁移的 5-Tab 交互式 Finance Dashboard**（`<周期>_finance_dashboard.html`）：**零外部 CDN / 字体 / 网络依赖**，原生 CSS + 内联 SVG + 原生 JS，内置浅色/深色主题切换，发送给他人后断网亦可在任意电脑或手机浏览器直接打开并流畅交互。

---

## 核心特性

- **三种数据覆盖模式自适应（v1.1 新增）**：
  - **全量多账户模式**（银行卡 + 微信 + 支付宝）：跨渠道三阶段去重 + 银行期末余额与直连收支全景；
  - **部分银行卡模式**（仅提供部分银行卡，例如跳过加密卡）：已导入卡自动去重，未导入卡经平台消费保留统计，对未导入本人卡的单边划转自动识别闭环；
  - **纯支付平台模式**（仅提供微信和/或支付宝，无任何银行卡流水）：完整计入平台内余额与绑卡支付消费，自动将向未导入银行卡的提现/充值按内部划转闭环处理，同样通过 `¥0.00` 校验，并在 Excel 与看板顶部自动展示透明口径提示。
- **多渠道零误差解析**：
  - 内置 **支付宝 CSV**（`gb18030`/UTF-8 自动探测）、**微信支付 XLSX/CSV**、**工商银行电子流水 PDF**（`PyMuPDF` 旋转方向向量去倾斜水印 + 逐页笔数/发生额校验）、**中国银行流水 PDF**（高速表提取 + 逆序对齐 + 自动修正“冲正”符号翻转）抽取器；
  - 所有含余额列的银行账单强制执行**逐笔余额连续性 0 断点校验**；遇加密 PDF 遵循安全原则不破解，先并行解析其余文件再提示用户输入密码。
- **跨渠道三阶段二分匹配去重 & `¥0.00` 硬勾稽**：
  - 自动剥离绑卡快捷支付重复记账、合并付款拆单、微信零钱提现手续费、支付宝组合支付（银行卡+余额宝）、交易关闭双边配对、平台分账服务费及短时等额过账；
  - 严格区分 **真实收入 / 真实支出 / AA与往来冲减 / 投资理财流转 / 内部互转与退款 / 线下现金存取**，强制校验 `|主账本合计 - 多账户流动现金变动| = ¥0.00` 后方可放行。
- **审计前置，根除常见账单误判**：
  - 全量负支出与银行退款 **1 对 1 溯源原单并净额化**（单笔分布、时段分析、深夜客单价预警与品牌排行均严格剔除已退款“幽灵订单”）；
  - 内置 8 大关键词误判防雷规则（如淘宝单号含 `12306`、商品含“酒店枕套”、电竞房含“无线鼠标”、医疗护理液/补剂在原账单错分等），并将“其他消费”压缩至 `< 5%`。
- **可选个人画像自适应**：
  - 支持传入年龄、人生阶段（在校学生/硕博、职场新人、成家房贷/育儿、自由职业/创业、通用默认）与财务目标，自动适配收入独立度口径、三层消费结构（基础刚需 / 成长与健康投资 / 弹性享受与社交）、财务健康评分、4 张数据驱动专项穿透卡与交互式未来预算模拟器。
- **单一数据源（SSOT）+ 8 项自动化验收**：
  - Excel 与 HTML Dashboard 由同一份 `analysis_summary.json` 驱动渲染，交付前强制运行 `verify_deliverables.py` 验证账本勾稽、Excel 汇总、HTML 内嵌 JSON 与**零外链可迁移性** 100% 通过。

---

## 工作流程

```mermaid
flowchart TD
    S0["阶段 0: 输入流水路径 + 可选个人画像 (年龄/人生阶段/目标)"]
    S1["阶段 1: inspect_statements.py 探查文件/编码/加密状态并输出分析计划"]
    S2["阶段 2: extract_statements.py 多渠道结构化抽取 + 余额连续性 0 断点校验"]
    S3["阶段 3: reconcile_and_audit.py explore 诊断 -> build 去重与 ¥0.00 硬勾稽"]
    S4["阶段 4: 分类校准、1 对 1 退款净额化与高敏类目防误判前置审计"]
    S5["阶段 5: 画像自适应洞察、专项穿透与模拟器装配 -> analysis_summary.json"]
    S6["阶段 6: export_excel.py + render_dashboard.py + verify_deliverables.py 8 项验收"]

    S0 --> S1 --> S2 --> S3 --> S4 --> S5 --> S6
```

---

## 环境依赖

需要 Python 3.9+ 及以下依赖包：

```bash
pip install -r requirements.txt
```

核心依赖：`pandas`、`openpyxl`、`PyMuPDF (fitz)`、`pdfplumber`（可选兜底）。

---

## 快速安装（支持多 Agent）

### 方式一：使用一键安装脚本（推荐）

**Windows (PowerShell)：**
```powershell
git clone https://github.com/OrrrGE/personal-finance-analysis-skill.git
cd personal-finance-analysis-skill
# 默认同时安装到 Antigravity、Claude Code、Codex 与 ~/.agents/skills
.\install.ps1
# 也可仅指定单个平台：.\install.ps1 -Target claude
```

**macOS / Linux：**
```bash
git clone https://github.com/OrrrGE/personal-finance-analysis-skill.git
cd personal-finance-analysis-skill
bash install.sh            # 默认安装到所有主流 Agent 全局目录
# 或指定目标：bash install.sh claude
```

### 方式二：手动复制目录

将本仓库中的 `skills/personal-finance-analysis` 目录复制到对应 Agent 的全局 Skills 目录即可：

| AI Agent | 全局 Skills 目录 |
| :--- | :--- |
| **Antigravity** | `~/.gemini/config/skills/personal-finance-analysis` |
| **Claude Code** | `~/.claude/skills/personal-finance-analysis` |
| **Codex** | `~/.codex/skills/personal-finance-analysis` |
| **Universal (`.agents`)** | `~/.agents/skills/personal-finance-analysis` |

---

## 使用示例

安装完成后，在任意支持该 Skill 的 Agent 中直接对话即可触发：

> 「帮我分析 `D:\账单\2026年度财务` 里的个人财务流水，目前 24 岁研二在读，请输出整理后的 Excel 总账和 Finance Dashboard。」

> 「这里有我 2026 年的微信、支付宝和银行卡流水（路径：`~/Documents/finance_2026`），目前 27 岁在一线城市工作租房，帮我做年度个人财务对账与可视化分析。」

> 「帮我整理当前目录的财务流水并生成 Excel 总账与财务看板。」（不提供个人信息时自动启用通用稳健画像）

---

## 仓库目录结构

```text
.
├── README.md
├── LICENSE
├── requirements.txt
├── install.ps1
├── install.sh
└── skills/
    └── personal-finance-analysis/
        ├── SKILL.md                             # 主技能说明书与 6 阶段 SOP
        ├── references/
        │   ├── life_stage_profiles.md           # 人生阶段自适应配置库
        │   ├── reconciliation_playbook.md       # 多渠道对账、去重与差错排查手册
        │   ├── taxonomy_and_audit.md            # 默认分类词表、防误判清单与审计标准
        │   └── dashboard_and_report_spec.md     # JSON 数据契约、Excel 与离线 HTML 规范
        └── scripts/
            ├── inspect_statements.py            # 阶段 1：目录与加密探查
            ├── extract_statements.py            # 阶段 2：多渠道零断点抽取
            ├── reconcile_and_audit.py           # 阶段 3–5：去重、¥0.00 勾稽、审计与 JSON 构建
            ├── export_excel.py                  # 阶段 6a：5 表 Excel 总账导出
            ├── render_dashboard.py              # 阶段 6b：零外链离线 5-Tab Dashboard 渲染
            └── verify_deliverables.py           # 阶段 6c：8 项自动化一致性与可迁移性验收
```

---

## 隐私与安全说明

- 本技能所有解析、对账与渲染脚本**全部在本地离线运行**，生成的 HTML 看板零外部网络请求，不会上传任何个人财务数据。
- 仓库内已配置严格的 `.gitignore` 规则，默认忽略 `.pdf` / `.xlsx` / `.csv` 原始账单及含密码的临时配置文件，防止二次开发时误提交个人敏感流水。

## License

[MIT License](./LICENSE)
