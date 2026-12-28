---
name: personal-finance-analysis
description: >-
  端到端个人财务流水整理、跨渠道零误差对账与可视化分析技能。输入个人财务流水文件（微信支付、支付宝、工商银行/中国银行及常见银行流水 PDF/Excel/CSV）与可选个人信息（年龄、所处人生阶段、城市/财务目标等），输出专业排版的多表 Excel 整理总账与完全离线可迁移的 5-Tab 交互式 Finance Dashboard（HTML）。Use this skill whenever the user asks for personal finance analysis, annual/monthly spending review, bank/WeChat/Alipay statement reconciliation, expense categorization, or generating a personal finance Excel workbook and interactive HTML Finance Dashboard（如“个人财务分析”“年度账单分析”“财务流水整理”“微信支付宝银行卡对账”“做一份财务看板”等）.
---

# 个人财务分析与对账看板（Personal Finance Analysis）

本技能将多渠道个人财务流水转化为**精确到分（¥0.00 勾稽误差）的统一总账**，并结合用户可选的年龄与人生阶段画像，交付两份核心成果：
1. **多表 Excel 整理总账**（`<周期>个人财务整理总账.xlsx`）
2. **完全离线可迁移的交互式 Finance Dashboard**（`<周期>_finance_dashboard.html`，零外部 CDN/字体依赖，发送给他人后任意浏览器直接打开正常渲染）

> 所有脚本与参考文档路径均相对于本 `SKILL.md` 所在目录（记为 `<SKILL_DIR>`）。本技能不绑定特定 Agent 平台，适用于 Antigravity、Claude Code、Codex 等所有支持 Shell/Python 的 Coding Agent。

## 目录索引（按需加载）

| 文件 | 用途 | 加载时机 |
| :--- | :--- | :--- |
| `references/life_stage_profiles.md` | 人生阶段自适应配置库（学生/职场/成家房贷/自由职业/通用默认） | 阶段 0、阶段 5 |
| `references/reconciliation_playbook.md` | 多渠道对账、三阶段去重、过账识别、差额排查手册 | 阶段 2、阶段 3 |
| `references/taxonomy_and_audit.md` | 默认 L1/L2 分类词表、关键词防雷清单、退款净额化与品牌归并规范 | 阶段 4 |
| `references/dashboard_and_report_spec.md` | `run_config.json` 与 `analysis_summary.json` 数据契约、Excel/HTML 规范 | 阶段 3、阶段 5、阶段 6 |
| `scripts/inspect_statements.py` | 扫描流水目录、检测编码/PDF 加密与 Python 环境依赖 | 阶段 1 |
| `scripts/extract_statements.py` | 支付宝/微信/工行 PDF/中行 PDF/通用表格结构化抽取 + 0 断点校验 | 阶段 2 |
| `scripts/reconcile_and_audit.py` | `explore` 诊断探查 & `build` 去重勾稽/分类/退款净额化/JSON 导出 | 阶段 3、阶段 4、阶段 5 |
| `scripts/export_excel.py` | 根据主账本与 JSON 生成专业 5 表 Excel 整理总账 | 阶段 6 |
| `scripts/render_dashboard.py` | 根据 JSON 生成零外链、完全离线可迁移的 5-Tab HTML 看板 | 阶段 6 |
| `scripts/verify_deliverables.py` | 8 项自动化验收断言（勾稽、Excel、HTML 内嵌数据、零外链检查） | 阶段 6 |

---

## 硬性红线（Non-Negotiable Rules）

1. **绝不破解加密 PDF**：检测到加密 PDF 时，先验证空密码；若确需打开密码，先并行解析其余未加密文件，一次性向用户询问密码或确认跳过。
2. **原始银行流水 0 断点校验**：凡含余额列的银行流水，必须通过逐页笔数/发生额核对及逐笔余额连续性校验（`0` 断点），自动修正并记录“冲正”等符号翻转行后方可进入下一步。
3. **五类资金严格剥离 + `¥0.00` 硬勾稽**：必须区分 `真实收入`、`真实支出`、`AA与往来冲减`、`投资理财流转`、`内部互转与退款`（及可选 `线下现金存取`）。未满足 `|主账本净现金流 - 多账户流动现金变动| < 0.02` 时，**禁止输出最终产物**。
4. **审计前置，不把误判留给用户**：
   - 全量负支出/银行退款必须 `1 对 1` 溯源配对原订单并净额化（`active_tx`），所有单笔金额分桶、全天时段分布、深夜客单价、品牌商户排行均严格基于 `active_tx` 计算。
   - 必须复核“其他消费”与高敏易混类目（酒店/旅行/数码/医疗/娱乐），将“其他消费”占比压缩至 **`< 5%`**（理想 `< 3%`）。
   - 任何跨类目合并统计（例如“某细分娱乐 + 常规住宿”）必须显式拆列公式，杜绝口径歧义。
5. **单一数据源（SSOT）+ 严格交付范围**：
   - Excel 与 Finance Dashboard HTML 必须由同一份经检验的 `analysis_summary.json` 驱动生成，禁止手工抄数。
   - 默认**仅交付 Excel 总账与交互式 Finance Dashboard HTML**（写入用户指定目录或当前工作区），不默认生成冗长 Markdown 长报告（除非用户明确要求）；在对话回复中提供精炼结论、对账验证状态与 2–3 个待确认口径项即可。
   - Dashboard HTML **严禁包含任何外部 `<script src="http...">`、`<link href="http...">`、外部字体或在线 CDN**，保证发送给他人后断网亦可完美打开渲染。
   - 若运行在支持 Artifact 侧边栏预览的环境（如 Antigravity），可将生成的同一份离线 HTML 同步写入 Artifact 目录以支持即时预览，但本地工作区副本必须完整保留。
6. **交付前必须通过自动化验收**：运行 `scripts/verify_deliverables.py` 确认 8 项检查全部 `PASS`，并清理临时中间目录或按需保留在工作区外的临时目录中。

---

## 六阶段标准执行流程（SOP）

### 阶段 0：接收输入与画像归一化
1. 明确用户的**输入流水路径**（目录或文件列表）与**目标输出目录**（默认为流水所在目录或当前工作区）。支持三种数据覆盖模式（由脚本自动识别）：
   - **全量多账户模式**（银行卡 + 微信 + 支付宝）：最完整口径，含银行余额与银行直连收支；
   - **部分银行卡模式**（仅导入部分银行卡 + 微信/支付宝，如跳过某张加密卡）：对已导入银行卡执行跨渠道去重，对未导入银行卡经支付平台的消费自动纳入统计并给出透明口径提示；
   - **纯支付平台模式**（仅提供微信和/或支付宝，无任何银行流水）：完整纳入平台内余额与绑卡消费，自动将向未导入银行卡的提现/充值按内部划转闭环处理，仍通过 `¥0.00` 校验，并在 Excel 与看板顶部自动展示缺失银行直连收支与余额的口径提示。
2. 提取用户提供的**可选个人信息**（年龄、所处人生阶段、城市/生活形态、特殊场景或关注目标、统计周期、现有投资/负债底数）。若用户未提供，无需强制追问，直接采用通用默认画像，并在结果中注明。
3. 读取 `references/life_stage_profiles.md`，确定该画像对应的收入分组标签、支出扩展维度、健康评分权重、专项审计方向与模拟器预设目标。

### 阶段 1：目录探查与制定分析计划
1. 运行目录探查脚本：
   ```bash
   python -X utf8 "<SKILL_DIR>/scripts/inspect_statements.py" "<INPUT_DIR>" --out "<TMP_DIR>/inspect.json"
   ```
2. 向用户展示简洁清晰的**数据整理与分析计划**（识别到的渠道与日期区间、去重与剥离口径、结合用户画像定制的分析维度）。
3. 若 `inspect.json` 报告有**需要打开密码的 PDF**：
   - 先并行执行阶段 2 解析所有未加密文件；
   - 向用户一次性询问密码（或确认是否跳过该账户），拿到密码后再补全解析。
4. 若缺失核心 Python 依赖（`pandas`, `openpyxl`, `PyMuPDF/fitz`），向用户说明并按环境安装或采用可用替代方案。

### 阶段 2：多渠道结构化抽取与 0 断点校验
1. 运行抽取脚本（含密码时建议通过临时 JSON 文件传参，跑完即删，避免命令历史留存明文密码）：
   ```bash
   python -X utf8 "<SKILL_DIR>/scripts/extract_statements.py" --input-dir "<INPUT_DIR>" --out-dir "<TMP_DIR>/raw" [--passwords-json "<TMP_DIR>/pwds.json"]
   ```
2. 核对 `<TMP_DIR>/raw/extract_manifest.json`：
   - 检查所有银行卡的 `continuity_breaks == 0`、`bad_pages == 0`，留意 `sign_fixes`（如中行冲正符号修正）。
   - 若出现 `status == "NEEDS_CUSTOM_ADAPTER"`（如招行、建行、农行、信用卡等非内置格式），查看脚本输出的首页文本几何采样，编写临时适配器将其转为标准银行 CSV（含 `dt`, `amount`, `balance`, `counterparty`, `desc`, `raw_type`, `channel` 字段）并强制通过余额连续性 `0` 断点校验后注册进 `extract_manifest.json`。

### 阶段 3：语义探查、跨渠道去重与 ¥0.00 硬勾稽
1. 阅读 `references/reconciliation_playbook.md` 与 `references/dashboard_and_report_spec.md`。
2. 先运行 `explore` 模式生成一站式穿透诊断报告：
   ```bash
   python -X utf8 "<SKILL_DIR>/scripts/reconcile_and_audit.py" --raw-dir "<TMP_DIR>/raw" --out-dir "<TMP_DIR>/work" --mode explore [--start-date YYYY-MM-DD --end-date YYYY-MM-DD]
   ```
3. 精读 `<TMP_DIR>/work/explore_report.txt`，识别并归纳：
   - 本人姓名与各账户卡尾号、统计时间起止边界；
   - 收入对手方（如父母/家人、工资单位、学校/奖助学金、副业/兼职/客户等）；
   - 伴侣/亲友/同学的 AA 往来与报销回款；
   - 自动探测出的疑似过账/周转对（同分钟等额互转、酒店押金退回、短期借款归还、ATM 存现后立刻等额转出）；
   - 投资理财渠道（基金、券商银证、理财产品、余额宝/蚂蚁财富等）及线下 ATM 存取现；
   - 银行直连退款、部分退款、组合支付（如银行卡+余额宝）等边界记录。
4. 编写临时 `<TMP_DIR>/run_config.json`（具体字段见 `references/dashboard_and_report_spec.md`），运行 `build` 模式：
   ```bash
   python -X utf8 "<SKILL_DIR>/scripts/reconcile_and_audit.py" --raw-dir "<TMP_DIR>/raw" --config "<TMP_DIR>/run_config.json" --out-dir "<TMP_DIR>/work" --mode build
   ```
5. **硬勾稽闸门**：若脚本报勾稽差额不为 `0.00`，按 `references/reconciliation_playbook.md` 排错清单定位（组合支付拆单、交易关闭重复退款、平台分账服务费、零钱通/余额宝内转），修正 `run_config.json` 重跑，直到勾稽差额严格等于 **`¥0.00`**。

### 阶段 4：分类校准与前置审计
1. 阅读 `references/taxonomy_and_audit.md`，审查 `<TMP_DIR>/work/audit_report.txt`：
   - **未配对退款检查**：确保 `unmatched_refunds == 0`；凡自动配对不确信或跨类错冲的银行退款，在 `run_config.json` 的 `refund_overrides` 中明确指定归属类目。
   - **“其他消费”压缩**：查看 Top 未归类商户清单，将可识别商户补充进 `run_config.json` 的 `expense_overrides` / `custom_expense_rules`，把“其他消费”压至 `< 5%`（理想 `< 3%`）。
   - **关键词误判排查**：逐一扫视 `audit_report.txt` 列出的高敏类目明细（酒店与城际出行、数码硬件、健康医疗、休闲娱乐、大额 Top 20），剔除子串假阳性。
   - **品牌归并校准**：查看 `Top 20` 商户表，在 `brand_rules` 中合并跨渠道同品牌马甲并拆分平台内不同场景。
2. 更新 `run_config.json` 并重新运行 `reconcile_and_audit.py --mode build`，直至审计清单零异常。

### 阶段 5：画像自适应深度洞察与专项/模拟器装配
基于经审计的 `master_ledger.csv` 与 `active_tx.csv` 统计结果，对照 `references/life_stage_profiles.md` 与 `references/dashboard_and_report_spec.md`，在 `run_config.json` 中补全业务洞察层配置并重跑一次 `--mode build` 生成最终 `analysis_summary.json`：
1. **月度亮点备注**：为每个月填充精炼的当月异动说明（大额购置、节日/奖助/奖金、旅行、自律低谷月等）。
2. **4 张数据驱动的专项穿透卡片**（`audits`）：从真实数据中自动提炼 4 个最有价值的洞察（如：隐形拿铁因子、跨渠道最大弹性支出趋势+三列口径公式拆分、周期性数字/AI 订阅审计、投资理财/信贷流转诊断）。所有卡片金额均优先直接引用脚本计算的精确汇总，不手算。
3. **财务健康评分（0–100）**：结合人生阶段权重计算总分与四维度评语。
4. **未来预算与储蓄模拟器**（`simulator`）：按人生阶段设定 4–6 个可调滑块（绑定当年真实基数）、储备金目标与分级建议文案。

### 阶段 6：一键渲染交付物与自动化全量验收
1. 生成专业 5 表 Excel 整理总账：
   ```bash
   python -X utf8 "<SKILL_DIR>/scripts/export_excel.py" --ledger "<TMP_DIR>/work/master_ledger.csv" --summary "<TMP_DIR>/work/analysis_summary.json" --out "<OUTPUT_DIR>/<PERIOD>个人财务整理总账.xlsx"
   ```
2. 生成完全离线可迁移的交互式 Finance Dashboard HTML：
   ```bash
   python -X utf8 "<SKILL_DIR>/scripts/render_dashboard.py" --summary "<TMP_DIR>/work/analysis_summary.json" --out "<OUTPUT_DIR>/<PERIOD>_finance_dashboard.html"
   ```
   *(若运行在 Antigravity 等支持 Artifact 预览的环境，可将同一份 HTML 同步保存至 Artifact 目录以便侧边栏直接交互查看。)*
3. 运行强制自动化验收：
   ```bash
   python -X utf8 "<SKILL_DIR>/scripts/verify_deliverables.py" --summary "<TMP_DIR>/work/analysis_summary.json" --ledger "<TMP_DIR>/work/master_ledger.csv" --excel "<OUTPUT_DIR>/<PERIOD>个人财务整理总账.xlsx" --html "<OUTPUT_DIR>/<PERIOD>_finance_dashboard.html"
   ```
   确认输出 `ALL DELIVERABLE ASSERTIONS PASSED 100%!`（含零外链可迁移性校验通过）。
4. 删除包含明文密码的临时文件（如 `pwds.json`），在对话中向用户交付两份文件路径，简明汇报：
   - 核心财务全景指标与 `¥0.00` 勾稽校验结果；
   - 3–4 条最关键的画像定制洞察与优化抓手；
   - 2–3 个需要用户补充确认的口径或净资产问题（如线下存现性质、现有基金/证券/负债总市值、下一阶段大项计划）。
