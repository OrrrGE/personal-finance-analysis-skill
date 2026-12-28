#!/usr/bin/env python3
"""
Stage 6b: Render a 100% self-contained, zero-external-dependency, offline-portable
5-Tab interactive Personal Finance Dashboard HTML from analysis_summary.json.

Portability guarantees:
  - ZERO external <script>, <link>, CDN, or webfont requests
  - Works offline on any OS / browser (Windows/macOS/iOS/Android/WeChat browser)
  - Seamlessly inherits host theme CSS variables if opened inside Antigravity Artifact,
    with full built-in Light/Dark fallback palette and manual theme switcher.
"""
import argparse
import json
from pathlib import Path


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__PAGE_TITLE__</title>
  <style>
    :root {
      --pf-bg: var(--background, #f8fafc);
      --pf-fg: var(--foreground, #0f172a);
      --pf-card: var(--card, #ffffff);
      --pf-secondary: var(--secondary, #f1f5f9);
      --pf-secondary-fg: var(--secondary-foreground, #334155);
      --pf-border: var(--border, #e2e8f0);
      --pf-muted: var(--muted-foreground, #64748b);
      --pf-primary: var(--primary, #2563eb);
      --pf-primary-fg: var(--primary-foreground, #ffffff);
      --pf-success: var(--success, #16a34a);
      --pf-warning: var(--warning, #d97706);
      --pf-error: var(--error, #dc2626);
      --pf-c1: var(--chart-1, #3b82f6);
      --pf-c2: var(--chart-2, #10b981);
      --pf-c3: var(--chart-3, #8b5cf6);
      --pf-c4: var(--chart-4, #f59e0b);
      --pf-c5: var(--chart-5, #ec4899);
      --pf-c6: var(--chart-6, #06b6d4);
      --pf-shadow: 0 1px 2px rgba(15, 23, 42, 0.05);
      --pf-radius: 12px;
      --pf-font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif;
      --pf-font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
    }

    @media (prefers-color-scheme: dark) {
      :root:not([data-theme="light"]) {
        --pf-bg: var(--background, #0b1120);
        --pf-fg: var(--foreground, #f1f5f9);
        --pf-card: var(--card, #111827);
        --pf-secondary: var(--secondary, #1e293b);
        --pf-secondary-fg: var(--secondary-foreground, #cbd5e1);
        --pf-border: var(--border, #263349);
        --pf-muted: var(--muted-foreground, #94a3b8);
        --pf-primary: var(--primary, #60a5fa);
        --pf-primary-fg: var(--primary-foreground, #0b1120);
        --pf-success: var(--success, #4ade80);
        --pf-warning: var(--warning, #fbbf24);
        --pf-error: var(--error, #f87171);
        --pf-c1: var(--chart-1, #60a5fa);
        --pf-c2: var(--chart-2, #34d399);
        --pf-c3: var(--chart-3, #a78bfa);
        --pf-c4: var(--chart-4, #fbbf24);
        --pf-c5: var(--chart-5, #f472b6);
        --pf-c6: var(--chart-6, #22d3ee);
        --pf-shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
      }
    }

    html[data-theme="light"] {
      --pf-bg: #f8fafc;
      --pf-fg: #0f172a;
      --pf-card: #ffffff;
      --pf-secondary: #f1f5f9;
      --pf-secondary-fg: #334155;
      --pf-border: #e2e8f0;
      --pf-muted: #64748b;
      --pf-primary: #2563eb;
      --pf-primary-fg: #ffffff;
      --pf-success: #16a34a;
      --pf-warning: #d97706;
      --pf-error: #dc2626;
      --pf-c1: #3b82f6;
      --pf-c2: #10b981;
      --pf-c3: #8b5cf6;
      --pf-c4: #f59e0b;
      --pf-c5: #ec4899;
      --pf-c6: #06b6d4;
      --pf-shadow: 0 1px 2px rgba(15, 23, 42, 0.05);
    }

    html[data-theme="dark"] {
      --pf-bg: #0b1120;
      --pf-fg: #f1f5f9;
      --pf-card: #111827;
      --pf-secondary: #1e293b;
      --pf-secondary-fg: #cbd5e1;
      --pf-border: #263349;
      --pf-muted: #94a3b8;
      --pf-primary: #60a5fa;
      --pf-primary-fg: #0b1120;
      --pf-success: #4ade80;
      --pf-warning: #fbbf24;
      --pf-error: #f87171;
      --pf-c1: #60a5fa;
      --pf-c2: #34d399;
      --pf-c3: #a78bfa;
      --pf-c4: #fbbf24;
      --pf-c5: #f472b6;
      --pf-c6: #22d3ee;
      --pf-shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
    }

    *, *::before, *::after { box-sizing: border-box; }
    html, body { margin: 0; padding: 0; background: var(--pf-bg); color: var(--pf-fg); font-family: var(--pf-font-sans); font-size: 14px; line-height: 1.5; -webkit-font-smoothing: antialiased; }

    .container { max-width: 1152px; margin: 0 auto; padding: 20px 16px 36px; display: flex; flex-direction: column; gap: 18px; }
    .card { background: var(--pf-card); border: 1px solid var(--pf-border); border-radius: var(--pf-radius); padding: 16px; box-shadow: var(--pf-shadow); }
    .subcard { background: var(--pf-secondary); border-radius: 8px; padding: 10px 12px; }
    .mono { font-family: var(--pf-font-mono); font-variant-numeric: tabular-nums; }
    .muted { color: var(--pf-muted); }
    .txt-xs { font-size: 12px; }
    .txt-sm { font-size: 13px; }
    .txt-base { font-size: 15px; }
    .txt-lg { font-size: 18px; }
    .txt-xl { font-size: 22px; }
    .fw-500 { font-weight: 500; }
    .fw-600 { font-weight: 600; }
    .fw-700 { font-weight: 700; }
    .c-primary { color: var(--pf-primary); }
    .c-success { color: var(--pf-success); }
    .c-warning { color: var(--pf-warning); }
    .c-error { color: var(--pf-error); }

    .header { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; padding-bottom: 16px; border-bottom: 1px solid var(--pf-border); }
    .header h1 { margin: 4px 0 2px; font-size: 22px; font-weight: 700; letter-spacing: -0.015em; }
    .header p { margin: 0; font-size: 13px; color: var(--pf-muted); }
    .badge-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12px; color: var(--pf-muted); }
    .pill { display: inline-flex; align-items: center; padding: 2px 9px; border-radius: 999px; background: var(--pf-secondary); color: var(--pf-secondary-fg); font-weight: 500; }
    .pill-ok { background: transparent; border: 1px solid var(--pf-border); color: var(--pf-success); font-weight: 600; }
    .header-right { display: flex; align-items: center; gap: 8px; }
    .score-box { display: inline-flex; align-items: baseline; gap: 6px; padding: 6px 12px; border-radius: 10px; background: var(--pf-card); border: 1px solid var(--pf-border); font-size: 12px; }
    .theme-btn { padding: 7px 11px; border-radius: 10px; border: 1px solid var(--pf-border); background: var(--pf-card); color: var(--pf-fg); font-size: 12px; font-weight: 500; cursor: pointer; transition: opacity 0.15s; }
    .theme-btn:hover { opacity: 0.82; }

    .tabs { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 4px; -webkit-overflow-scrolling: touch; }
    .tab-btn { flex-shrink: 0; padding: 8px 14px; border-radius: 9px; border: 1px solid var(--pf-border); background: var(--pf-card); color: var(--pf-fg); font-size: 13px; font-weight: 500; cursor: pointer; transition: all 0.15s ease; }
    .tab-btn:hover { background: var(--pf-secondary); }
    .tab-btn[aria-selected="true"] { background: var(--pf-primary); color: var(--pf-primary-fg); border-color: var(--pf-primary); }
    .tab-panel { display: flex; flex-direction: column; gap: 16px; }
    .tab-panel.hidden { display: none; }

    .grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
    .grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
    .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
    .grid-2-1 { display: grid; grid-template-columns: 2fr 1fr; gap: 14px; }
    .grid-5-auto { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; }

    .flex-between { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
    .stack-sm { display: flex; flex-direction: column; gap: 8px; }
    .stack-md { display: flex; flex-direction: column; gap: 12px; }
    .stack-lg { display: flex; flex-direction: column; gap: 16px; }
    .divider-top { padding-top: 12px; border-top: 1px solid var(--pf-border); }

    .kpi-val { font-size: 22px; font-weight: 700; margin: 4px 0; }
    .progress-track { width: 100%; height: 9px; border-radius: 999px; background: var(--pf-secondary); overflow: hidden; }
    .progress-track.sm { height: 7px; }
    .progress-track.lg { height: 12px; }
    .progress-fill { height: 100%; border-radius: 999px; transition: width 0.2s ease; }

    .cat-row { padding: 9px 10px; border-radius: 9px; border: 1px solid transparent; cursor: pointer; transition: all 0.14s ease; }
    .cat-row:hover { background: var(--pf-secondary); }
    .cat-row.active { background: var(--pf-secondary); border-color: var(--pf-primary); }
    .cat-row .progress-track { background: var(--pf-bg); }

    .legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 12px; color: var(--pf-muted); }
    .legend-item { display: inline-flex; align-items: center; gap: 6px; }
    .swatch { width: 11px; height: 11px; border-radius: 3px; display: inline-block; }
    .swatch-line { width: 14px; height: 3px; border-radius: 2px; display: inline-block; }

    .chart-wrap { width: 100%; overflow-x: auto; }
    .bar-hover { transition: opacity 0.14s ease; }
    .bar-hover:hover { opacity: 0.82; }

    table.data-table { width: 100%; border-collapse: collapse; font-size: 12px; text-align: left; }
    table.data-table th { padding: 7px 6px; color: var(--pf-muted); font-weight: 600; border-bottom: 1px solid var(--pf-border); white-space: nowrap; }
    table.data-table td { padding: 7px 6px; border-bottom: 1px solid var(--pf-border); }
    table.data-table tr:last-child td { border-bottom: none; }
    .text-right { text-align: right; }

    .slider-item { display: flex; flex-direction: column; gap: 6px; font-size: 12px; }
    input[type="range"] { width: 100%; accent-color: var(--pf-primary); cursor: pointer; height: 6px; }
    .btn-secondary { padding: 5px 11px; border-radius: 7px; border: 1px solid var(--pf-border); background: var(--pf-secondary); color: var(--pf-fg); font-size: 12px; cursor: pointer; }
    .btn-secondary:hover { opacity: 0.85; }

    .tag-chip { display: inline-block; padding: 1px 6px; border-radius: 4px; background: var(--pf-secondary); color: var(--pf-muted); font-size: 11px; margin-right: 6px; }
    .notice-banner { padding: 11px 14px; border-radius: 10px; border: 1px solid var(--pf-warning); background: var(--pf-secondary); font-size: 12px; color: var(--pf-fg); line-height: 1.55; }
    .footer { text-align: center; font-size: 11px; color: var(--pf-muted); padding-top: 8px; border-top: 1px solid var(--pf-border); }

    @media (max-width: 960px) {
      .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .grid-2-1, .grid-2 { grid-template-columns: 1fr; }
      .grid-5-auto { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 600px) {
      .container { padding: 14px 12px 28px; }
      .grid-3 { grid-template-columns: 1fr; }
      .kpi-val { font-size: 19px; }
      .header h1 { font-size: 19px; }
    }
  </style>
</head>
<body>
  <div class="container">
    <header class="header">
      <div>
        <div class="badge-row" id="hdr-badges"></div>
        <h1 id="hdr-title">个人财务分析看板</h1>
        <p id="hdr-subtitle"></p>
      </div>
      <div class="header-right">
        <div class="score-box">
          <span class="muted">财务健康评分</span>
          <span id="hdr-score" class="mono fw-700 txt-lg c-primary">--</span>
          <span class="muted">/100</span>
        </div>
        <button id="theme-toggle" class="theme-btn" type="button" title="切换浅色/深色主题">切换主题</button>
      </div>
    </header>

    <nav class="tabs" role="tablist">
      <button class="tab-btn" role="tab" aria-selected="true" data-tab="overview">1. 总览与勾稽</button>
      <button class="tab-btn" role="tab" aria-selected="false" data-tab="monthly">2. 月度与行为节律</button>
      <button class="tab-btn" role="tab" aria-selected="false" data-tab="structure">3. 收支结构下钻</button>
      <button class="tab-btn" role="tab" aria-selected="false" data-tab="audits">4. 专项穿透审计</button>
      <button class="tab-btn" role="tab" aria-selected="false" data-tab="simulator">5. 未来预算模拟器</button>
    </nav>

    <!-- TAB 1: OVERVIEW -->
    <section id="tab-overview" class="tab-panel">
      <div id="scope-banner" class="notice-banner hidden"></div>
      <div class="grid-4" id="kpi-grid"></div>
      <div class="grid-2-1">
        <div class="card stack-md">
          <div class="flex-between">
            <span class="fw-600">资金流向勾稽桥（元）</span>
            <span id="wf-err-label" class="txt-xs muted">账实差额 = ¥0.00</span>
          </div>
          <div id="waterfall-chart" class="chart-wrap"></div>
          <p id="wf-note" class="txt-xs muted" style="margin:0;"></p>
          <div id="health-dims" class="grid-4 divider-top" style="gap:8px;"></div>
        </div>
        <div class="card stack-md">
          <span class="fw-600">三层消费结构 &amp; 账户变动</span>
          <div id="three-tiers" class="stack-md"></div>
          <div class="divider-top stack-sm txt-xs">
            <div class="fw-600">多账户流动现金变动</div>
            <div id="account-list" class="stack-sm"></div>
          </div>
        </div>
      </div>
    </section>

    <!-- TAB 2: MONTHLY & BEHAVIOR -->
    <section id="tab-monthly" class="tab-panel hidden">
      <div class="card stack-md">
        <div class="flex-between">
          <div>
            <div class="fw-600">月度真实收入 vs 个人净支出（点击柱条查看当月详情）</div>
            <div id="monthly-headline" class="txt-xs muted" style="margin-top:2px;"></div>
          </div>
          <div class="legend">
            <span class="legend-item"><span class="swatch" style="background:var(--pf-c2)"></span>真实收入</span>
            <span class="legend-item"><span class="swatch" style="background:var(--pf-c1)"></span>个人净支出</span>
            <span class="legend-item"><span class="swatch-line" style="background:var(--pf-c4)"></span>净结余线</span>
          </div>
        </div>
        <div id="monthly-chart" class="chart-wrap"></div>
        <div id="month-detail-box" class="subcard grid-5-auto txt-xs"></div>
      </div>
      <div class="grid-2">
        <div class="card stack-md">
          <div id="ticket-title" class="fw-600">单笔消费金额分布（净额化有效支出）</div>
          <div id="ticket-chart" class="stack-sm txt-xs"></div>
          <p id="ticket-insight" class="txt-xs muted" style="margin:0;"></p>
        </div>
        <div class="card stack-md">
          <div class="fw-600">全天消费时段与深夜客单价预警（已剔除全部退款）</div>
          <div id="slot-chart" class="stack-sm txt-xs"></div>
          <p id="slot-insight" class="txt-xs muted" style="margin:0;"></p>
        </div>
      </div>
    </section>

    <!-- TAB 3: STRUCTURE & MERCHANTS -->
    <section id="tab-structure" class="tab-panel hidden">
      <div class="grid-2-1">
        <div class="card stack-md">
          <div class="flex-between">
            <span class="fw-600">支出各一级类目（点击任意类目查看二级拆解）</span>
            <span id="cat-net-total" class="txt-xs muted mono"></span>
          </div>
          <div id="cat-bars" class="stack-sm"></div>
        </div>
        <div class="card stack-md">
          <div id="drill-title" class="fw-600">二级明细拆解</div>
          <div id="drill-body" class="stack-md txt-xs"></div>
        </div>
      </div>
      <div class="grid-2">
        <div class="card stack-md">
          <div id="inc-title" class="fw-600">电子收入来源结构</div>
          <div id="income-bars" class="stack-sm txt-xs"></div>
        </div>
        <div class="card stack-md">
          <div class="fw-600">品牌归并后 Top 12 消费商户（净额化，不含亲友转账）</div>
          <div class="chart-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>商户/平台</th>
                  <th class="text-right">笔数</th>
                  <th class="text-right">金额(元)</th>
                  <th class="text-right">笔均</th>
                </tr>
              </thead>
              <tbody id="merchant-tbody" class="mono"></tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <!-- TAB 4: SPECIAL AUDITS -->
    <section id="tab-audits" class="tab-panel hidden">
      <div id="audits-grid" class="grid-2"></div>
    </section>

    <!-- TAB 5: SIMULATOR -->
    <section id="tab-simulator" class="tab-panel hidden">
      <div class="grid-2-1">
        <div class="card stack-lg">
          <div class="flex-between">
            <div>
              <div id="sim-title" class="fw-600">未来预算与储蓄模拟器</div>
              <div id="sim-subtitle" class="txt-xs muted" style="margin-top:2px;"></div>
            </div>
            <button id="sim-reset" class="btn-secondary" type="button">恢复推荐方案</button>
          </div>
          <div id="sim-sliders" class="grid-2"></div>
        </div>
        <div class="card stack-md" style="justify-content:space-between;">
          <div class="stack-md">
            <div class="fw-600">模拟结果实时预测</div>
            <div class="grid-2" style="gap:10px;">
              <div class="subcard">
                <div class="txt-xs muted">预计年总收入</div>
                <div id="out-inc" class="mono fw-700 txt-base c-success" style="margin-top:2px;">--</div>
              </div>
              <div class="subcard">
                <div class="txt-xs muted">预计月均净支出</div>
                <div id="out-mexp" class="mono fw-700 txt-base" style="margin-top:2px;">--</div>
              </div>
              <div class="subcard">
                <div class="txt-xs muted">预计年度净结余</div>
                <div id="out-surp" class="mono fw-700 txt-base c-primary" style="margin-top:2px;">--</div>
              </div>
              <div class="subcard">
                <div class="txt-xs muted">预计纯收支储蓄率</div>
                <div id="out-rate" class="mono fw-700 txt-base c-primary" style="margin-top:2px;">--</div>
              </div>
            </div>
            <div class="stack-sm" style="padding-top:4px;">
              <div class="flex-between txt-xs">
                <span id="sim-goal-label">目标储备金</span>
                <span id="out-pct" class="mono fw-600">--</span>
              </div>
              <div class="progress-track lg">
                <div id="out-bar" class="progress-fill" style="width:0%; background:var(--pf-success);"></div>
              </div>
              <p id="out-advice" class="txt-xs muted" style="margin:4px 0 0;"></p>
            </div>
          </div>
          <div id="sim-footnote" class="txt-xs muted divider-top"></div>
        </div>
      </div>
    </section>

    <footer class="footer">
      本看板为 100% 离线自包含静态网页（零外链依赖），所有数据均经多账户交叉去重与精确到分勾稽校验。
    </footer>
  </div>

  <script id="dashboard-data" type="application/json">__DASHBOARD_JSON__</script>
  <script>
    const DATA = JSON.parse(document.getElementById('dashboard-data').textContent);

    function esc(s) {
      return String(s == null ? '' : s)
        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }
    function fmtMoney(v, dec = 2) {
      return '¥' + Number(v).toLocaleString('zh-CN', { minimumFractionDigits: dec, maximumFractionDigits: dec });
    }
    function fmtSigned(v, dec = 2) {
      const n = Number(v);
      return (n >= 0 ? '+' : '-') + fmtMoney(Math.abs(n), dec);
    }
    function mapColor(c) {
      const m = {
        'var(--chart-1)': 'var(--pf-c1)', 'var(--chart-2)': 'var(--pf-c2)',
        'var(--chart-3)': 'var(--pf-c3)', 'var(--chart-4)': 'var(--pf-c4)',
        'var(--chart-5)': 'var(--pf-c5)', 'var(--chart-6)': 'var(--pf-c6)',
        'var(--primary)': 'var(--pf-primary)', 'var(--success)': 'var(--pf-success)',
        'var(--warning)': 'var(--pf-warning)', 'var(--error)': 'var(--pf-error)',
        'var(--muted-foreground)': 'var(--pf-muted)',
      };
      return m[c] || c || 'var(--pf-c1)';
    }
    function toneClass(tone) {
      return { primary: 'c-primary', success: 'c-success', warning: 'c-warning', error: 'c-error' }[tone] || '';
    }

    // Theme Switcher
    const themeBtn = document.getElementById('theme-toggle');
    function updateThemeBtn() {
      const cur = document.documentElement.getAttribute('data-theme');
      const isDark = cur ? cur === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
      themeBtn.textContent = isDark ? '切换浅色' : '切换深色';
    }
    themeBtn.addEventListener('click', () => {
      const cur = document.documentElement.getAttribute('data-theme');
      const isDark = cur ? cur === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
      document.documentElement.setAttribute('data-theme', isDark ? 'light' : 'dark');
      updateThemeBtn();
    });
    updateThemeBtn();

    // Tab Switching
    document.querySelectorAll('.tab-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const target = btn.dataset.tab;
        document.querySelectorAll('.tab-btn').forEach(b => b.setAttribute('aria-selected', b === btn ? 'true' : 'false'));
        document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('hidden', p.id !== 'tab-' + target));
      });
    });

    // Header
    function renderHeader() {
      const m = DATA.meta, r = DATA.reconciliation;
      document.getElementById('hdr-badges').innerHTML = `
        <span class="pill">${esc(m.start_date)} 至 ${esc(m.end_date)}</span>
        <span>${m.account_count} 账户 ${Number(m.raw_total_rows).toLocaleString()} 笔原始流水 · 去重后 ${Number(m.master_rows).toLocaleString()} 笔</span>
        <span class="pill pill-ok">勾稽误差 ${fmtMoney(Math.abs(r.discrepancy), 2)}</span>
      `;
      document.getElementById('hdr-title').textContent = m.title;
      document.getElementById('hdr-subtitle').textContent = m.subtitle;
      document.getElementById('hdr-score').textContent = DATA.health_score.total;
    }

    // Tab 1: Overview
    function renderOverview() {
      const m = DATA.meta, r = DATA.reconciliation;
      const sb = document.getElementById('scope-banner');
      if (m.data_scope_notice) {
        sb.textContent = m.data_scope_notice;
        sb.classList.remove('hidden');
      } else {
        sb.classList.add('hidden');
      }
      const srTone = r.savings_rate_pct >= 20 ? 'c-success' : (r.savings_rate_pct >= 0 ? 'c-warning' : 'c-error');
      const srLabel = r.savings_rate_pct >= 25 ? '储蓄优异' : (r.savings_rate_pct >= 10 ? '稳健平衡' : (r.savings_rate_pct >= 0 ? '紧平衡' : '收支赤字'));
      document.getElementById('kpi-grid').innerHTML = `
        <div class="card">
          <div class="txt-xs muted">电子真实总收入</div>
          <div class="kpi-val mono c-success">${fmtMoney(r.total_income)}</div>
          <div class="txt-xs muted">${esc(m.income_secondary_label)}占比 <span class="fw-600" style="color:var(--pf-fg)">${r.income_secondary_pct.toFixed(1)}%</span> (${fmtMoney(r.income_secondary, 0)})</div>
        </div>
        <div class="card">
          <div class="txt-xs muted">个人真实净支出</div>
          <div class="kpi-val mono">${fmtMoney(r.net_expense)}</div>
          <div class="txt-xs muted">月均 ${fmtMoney(r.monthly_avg_net_expense, 0)} · 已扣 AA ${fmtMoney(r.aa_offset, 0)}</div>
        </div>
        <div class="card">
          <div class="txt-xs muted">纯收支经营性结余</div>
          <div class="kpi-val mono ${srTone}">${fmtSigned(r.operating_surplus)}</div>
          <div class="txt-xs muted">纯收支储蓄率 <span class="fw-600 ${srTone}">${r.savings_rate_pct.toFixed(1)}%</span>（${srLabel}）</div>
        </div>
        <div class="card">
          <div class="txt-xs muted">财富净积累${Math.abs(r.offline_cash_net) > 0.01 ? '（含存现）' : ''}</div>
          <div class="kpi-val mono c-primary">${fmtSigned(r.total_wealth_accumulation)}</div>
          <div class="txt-xs muted">净理财 ${fmtMoney(r.net_investment_outflow, 0)} + 活期现金 ${fmtSigned(r.liquid_cash_delta, 0)}</div>
        </div>
      `;

      // Waterfall SVG
      const steps = DATA.waterfall;
      const W = 640, H = 228, padL = 14, padR = 14, padT = 30, padB = 34;
      const allVals = steps.flatMap(s => [s.start, s.end, 0]);
      const minV = Math.min(...allVals);
      const maxV = Math.max(...allVals);
      const span = Math.max(1000, maxV - minV);
      const lo = minV < 0 ? minV - span * 0.1 : 0;
      const hi = maxV + span * 0.12;
      const yOf = v => padT + (hi - v) / (hi - lo) * (H - padT - padB);
      const bw = Math.min(68, Math.floor((W - padL - padR) / steps.length * 0.62));
      const gap = steps.length > 1 ? (W - padL - padR - steps.length * bw) / (steps.length - 1) : 0;

      let svg = `<svg viewBox="0 0 ${W} ${H}" style="width:100%; min-width:460px; height:auto; display:block;">`;
      svg += `<line x1="${padL}" y1="${yOf(0).toFixed(1)}" x2="${W - padR}" y2="${yOf(0).toFixed(1)}" stroke="var(--pf-border)" stroke-width="1.2"/>`;
      steps.forEach((s, i) => {
        const x = padL + i * (bw + gap);
        const yTop = yOf(Math.max(s.start, s.end));
        const yBot = yOf(Math.min(s.start, s.end));
        const h = Math.max(4, yBot - yTop);
        const col = mapColor(s.color);
        svg += `<rect x="${x.toFixed(1)}" y="${yTop.toFixed(1)}" width="${bw}" height="${h.toFixed(1)}" rx="5" fill="${col}" class="bar-hover"/>`;
        svg += `<text x="${(x + bw / 2).toFixed(1)}" y="${(yTop - 7).toFixed(1)}" text-anchor="middle" fill="var(--pf-fg)" font-size="12" font-weight="600" font-family="monospace">${esc(s.txt)}</text>`;
        svg += `<text x="${(x + bw / 2).toFixed(1)}" y="${H - 10}" text-anchor="middle" fill="var(--pf-muted)" font-size="12">${esc(s.label)}</text>`;
        if (i < steps.length - 1 && i !== 2) {
          const nx = padL + (i + 1) * (bw + gap);
          const cy = yOf(s.end);
          svg += `<line x1="${(x + bw).toFixed(1)}" y1="${cy.toFixed(1)}" x2="${nx.toFixed(1)}" y2="${cy.toFixed(1)}" stroke="var(--pf-border)" stroke-dasharray="3,3" stroke-width="1"/>`;
        }
      });
      svg += `</svg>`;
      document.getElementById('waterfall-chart').innerHTML = svg;
      document.getElementById('wf-err-label').textContent = `账实差额 = ${fmtMoney(Math.abs(r.discrepancy), 2)}`;
      document.getElementById('wf-note').textContent = m.overview_waterfall_note || '';

      // Health score dimensions
      const dims = DATA.health_score.dimensions || [];
      document.getElementById('health-dims').innerHTML = dims.map(d => `
        <div class="subcard">
          <div class="flex-between txt-xs"><span class="muted">${esc(d.name)}</span><span class="mono fw-700 c-primary">${d.score}</span></div>
          <div class="txt-xs muted" style="margin-top:4px; line-height:1.35;">${esc(d.comment)}</div>
        </div>
      `).join('');

      // Three Tiers
      document.getElementById('three-tiers').innerHTML = DATA.three_tiers.map(t => `
        <div>
          <div class="flex-between txt-xs" style="margin-bottom:4px;">
            <span>${esc(t.name)}</span>
            <span class="mono fw-600">${fmtMoney(t.amount, 0)} (${t.pct.toFixed(1)}%)</span>
          </div>
          <div class="progress-track"><div class="progress-fill" style="width:${Math.min(100, t.pct)}%; background:${mapColor(t.color)};"></div></div>
          <div class="txt-xs muted" style="margin-top:4px;">${esc(t.desc)}</div>
        </div>
      `).join('');

      // Accounts
      document.getElementById('account-list').innerHTML = r.accounts.map(a => {
        const dc = a.delta >= 0 ? 'c-success' : 'c-error';
        const valHtml = a.close != null
          ? `${fmtMoney(a.close)} <span class="${dc}">(${a.delta >= 0 ? '+' : ''}${a.delta.toFixed(2)})</span>`
          : `<span class="${dc}">净变动 ${a.delta >= 0 ? '+' : ''}${a.delta.toFixed(2)}</span>`;
        return `<div class="flex-between"><span class="muted">${esc(a.label)}</span><span class="mono">${valHtml}</span></div>`;
      }).join('');
    }

    // Tab 2: Monthly & Behavior
    let activeMonth = Math.max(0, DATA.monthly.length - 1);
    function renderMonthly() {
      const md = DATA.monthly;
      document.getElementById('monthly-headline').textContent = DATA.meta.monthly_headline_note || '';
      const W = 760, H = 256, padL = 52, padR = 16, padT = 20, padB = 34;
      const allV = md.flatMap(d => [d.inc, d.net, d.surp, 0]);
      const rawMax = Math.max(...allV, 1000);
      const rawMin = Math.min(...allV, 0);
      const stepG = rawMax > 20000 ? 5000 : (rawMax > 8000 ? 3000 : (rawMax > 4000 ? 2000 : 1000));
      const maxV = Math.ceil(rawMax / stepG) * stepG + stepG * 0.2;
      const minV = rawMin < 0 ? Math.floor(rawMin / stepG) * stepG - stepG * 0.2 : 0;
      const yOf = v => padT + (maxV - v) / (maxV - minV) * (H - padT - padB);
      const y0 = yOf(0);
      const n = Math.max(1, md.length);
      const slotW = (W - padL - padR) / n;
      const bw = Math.min(18, Math.max(8, Math.floor(slotW * 0.28)));

      let svg = `<svg viewBox="0 0 ${W} ${H}" style="width:100%; min-width:540px; height:auto; display:block;">`;
      for (let gv = Math.floor(minV / stepG) * stepG; gv <= maxV; gv += stepG) {
        if (gv < minV || gv > maxV) continue;
        const y = yOf(gv);
        svg += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--pf-border)" stroke-dasharray="${gv === 0 ? '' : '3,3'}" stroke-width="${gv === 0 ? 1.2 : 0.8}"/>`;
        const lbl = gv === 0 ? '0' : (Math.abs(gv) >= 1000 ? (gv / 1000) + 'k' : gv);
        svg += `<text x="${padL - 7}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--pf-muted)" font-size="12" font-family="monospace">${lbl}</text>`;
      }

      const pts = [];
      md.forEach((d, i) => {
        const cx = padL + i * slotW + slotW / 2;
        const hInc = Math.max(0, y0 - yOf(d.inc));
        const hNet = Math.max(0, y0 - yOf(d.net));
        const isSel = i === activeMonth;
        if (isSel) {
          svg += `<rect x="${(padL + i * slotW + 3).toFixed(1)}" y="${padT}" width="${(slotW - 6).toFixed(1)}" height="${H - padT - padB}" rx="6" fill="var(--pf-secondary)" opacity="0.7"/>`;
        }
        svg += `<g style="cursor:pointer;" onclick="selectMonth(${i})">`;
        svg += `<rect x="${(cx - bw - 1.5).toFixed(1)}" y="${yOf(d.inc).toFixed(1)}" width="${bw}" height="${hInc.toFixed(1)}" rx="3" fill="var(--pf-c2)" class="bar-hover"/>`;
        svg += `<rect x="${(cx + 1.5).toFixed(1)}" y="${yOf(d.net).toFixed(1)}" width="${bw}" height="${hNet.toFixed(1)}" rx="3" fill="var(--pf-c1)" class="bar-hover"/>`;
        svg += `<text x="${cx.toFixed(1)}" y="${H - 10}" text-anchor="middle" fill="${isSel ? 'var(--pf-primary)' : 'var(--pf-muted)'}" font-size="12" font-weight="${isSel ? '700' : '400'}">${esc(d.m)}</text>`;
        svg += `</g>`;
        pts.push([cx, yOf(d.surp)]);
      });
      if (pts.length > 1) {
        const pathD = pts.map((p, i) => (i === 0 ? 'M' : 'L') + p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ');
        svg += `<path d="${pathD}" fill="none" stroke="var(--pf-c4)" stroke-width="2.2"/>`;
      }
      pts.forEach((p, i) => {
        svg += `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${i === activeMonth ? 5 : 3.5}" fill="var(--pf-c4)" stroke="var(--pf-card)" stroke-width="1.5" style="cursor:pointer;" onclick="selectMonth(${i})"/>`;
      });
      svg += `</svg>`;
      document.getElementById('monthly-chart').innerHTML = svg;

      const cur = md[activeMonth];
      if (cur) {
        const sc = cur.surp >= 0 ? 'c-success' : 'c-error';
        document.getElementById('month-detail-box').innerHTML = `
          <div><div class="muted">选中月份</div><div class="fw-700 txt-sm" style="margin-top:2px;">${esc(cur.month)}</div></div>
          <div><div class="muted">真实收入 (${esc(DATA.meta.income_primary_label.slice(0,2))}/${esc(DATA.meta.income_secondary_label.slice(0,2))})</div><div class="mono fw-600" style="margin-top:2px;">${fmtMoney(cur.inc)} <span class="muted fw-500">(${Math.round(cur.inc_primary)}/${Math.round(cur.inc_secondary)})</span></div></div>
          <div><div class="muted">个人真实净支出</div><div class="mono fw-600" style="margin-top:2px;">${fmtMoney(cur.net)}</div></div>
          <div><div class="muted">单月收支结余</div><div class="mono fw-700 ${sc}" style="margin-top:2px;">${fmtSigned(cur.surp)}</div></div>
          <div><div class="muted">当月特征/备注</div><div style="margin-top:2px;">${esc(cur.note || '常规收支月份')}</div></div>
        `;
      }
    }
    window.selectMonth = function(i) { activeMonth = i; renderMonthly(); };

    function renderBehavior() {
      const r = DATA.reconciliation;
      const tks = DATA.tickets;
      document.getElementById('ticket-title').textContent = `单笔消费金额分布（${r.active_tx_count.toLocaleString()} 笔净额化有效支出，合计 ${fmtMoney(r.active_tx_sum, 0)}）`;
      const maxTkPct = Math.max(...tks.map(t => t.sum_pct), 10);
      document.getElementById('ticket-chart').innerHTML = tks.map(t => `
        <div>
          <div class="flex-between" style="margin-bottom:3px;">
            <span>${esc(t.k)} <span class="muted">(笔数占比 ${t.cnt_pct.toFixed(1)}%)</span></span>
            <span class="mono fw-600">${fmtMoney(t.sum, 0)} (${t.sum_pct.toFixed(1)}%)</span>
          </div>
          <div class="progress-track sm"><div class="progress-fill" style="width:${(t.sum_pct / maxTkPct * 100).toFixed(1)}%; background:var(--pf-c1);"></div></div>
        </div>
      `).join('');
      const smallCnt = (tks[0]?.cnt_pct || 0) + (tks[1]?.cnt_pct || 0);
      const smallSum = (tks[0]?.sum_pct || 0) + (tks[1]?.sum_pct || 0);
      const bigCnt = (tks[4]?.cnt_pct || 0) + (tks[5]?.cnt_pct || 0) + (tks[6]?.cnt_pct || 0);
      const bigSum = (tks[4]?.sum_pct || 0) + (tks[5]?.sum_pct || 0) + (tks[6]?.sum_pct || 0);
      document.getElementById('ticket-insight').textContent =
        `洞察：≤20 元小额消费占 ${smallCnt.toFixed(1)}% 笔数但仅占 ${smallSum.toFixed(1)}% 金额；≥100 元中大额仅占 ${bigCnt.toFixed(1)}% 笔数，却贡献了 ${bigSum.toFixed(1)}% 的总开支。`;

      const sls = DATA.time_slots;
      const maxSl = Math.max(...sls.map(s => s.sum), 1);
      document.getElementById('slot-chart').innerHTML = sls.map(s => `
        <div>
          <div class="flex-between" style="margin-bottom:3px;">
            <span>${esc(s.k)} <span class="muted">(${s.count}笔 · 笔均 ¥${s.avg.toFixed(1)})</span></span>
            <span class="mono fw-600">${fmtMoney(s.sum, 0)}</span>
          </div>
          <div class="progress-track sm"><div class="progress-fill" style="width:${(s.sum / maxSl * 100).toFixed(1)}%; background:${mapColor(s.color)};"></div></div>
        </div>
      `).join('');
      const mid = sls.find(s => s.k.includes('深夜')) || sls[sls.length - 1];
      const daySlots = sls.filter(s => s !== mid);
      const dayAvg = daySlots.reduce((a, b) => a + b.sum, 0) / Math.max(1, daySlots.reduce((a, b) => a + b.count, 0));
      const ratio = dayAvg > 0 ? (mid.avg / dayAvg).toFixed(1) : '1.0';
      document.getElementById('slot-insight').innerHTML = mid.count > 0
        ? `警示：${esc(mid.k)} 共 ${mid.count} 笔，总计 ${fmtMoney(mid.sum, 0)}，笔均 <span class="fw-600 c-error">¥${mid.avg.toFixed(2)}</span>（为日间笔均 ¥${dayAvg.toFixed(1)} 的 ${ratio} 倍）。`
        : '作息消费非常规律，深夜 00–06 时段几乎无消费记录。';
    }

    // Tab 3: Structure & Merchants
    let activeCat = 0;
    function renderStructure() {
      const cats = DATA.categories;
      const totNet = DATA.reconciliation.net_expense || 1;
      const maxC = Math.max(...cats.map(c => c.net), 1);
      document.getElementById('cat-net-total').textContent = `净支出合计 ${fmtMoney(totNet)}`;
      document.getElementById('cat-bars').innerHTML = cats.map((c, i) => `
        <div class="cat-row ${i === activeCat ? 'active' : ''}" onclick="selectCat(${i})">
          <div class="flex-between txt-xs" style="margin-bottom:5px;">
            <span class="fw-500">${i + 1}. ${esc(c.name)} ${c.aa > 0 ? `<span class="muted">(已冲减AA ${fmtMoney(c.aa, 0)})</span>` : ''}</span>
            <span class="mono fw-600">${fmtMoney(c.net)} <span class="muted fw-500">(${c.pct.toFixed(1)}%)</span></span>
          </div>
          <div class="progress-track sm"><div class="progress-fill" style="width:${Math.max(1, c.net / maxC * 100).toFixed(1)}%; background:${mapColor(c.color)};"></div></div>
        </div>
      `).join('');

      const cur = cats[activeCat];
      if (cur) {
        document.getElementById('drill-title').textContent = `${cur.name} · 二级明细拆解`;
        const maxS = Math.max(...cur.subs.map(s => Math.abs(s.v)), 1);
        document.getElementById('drill-body').innerHTML = cur.subs.map(s => `
          <div>
            <div class="flex-between" style="margin-bottom:4px;">
              <span>${esc(s.n)}</span>
              <span class="mono fw-600" style="flex-shrink:0;">${fmtMoney(s.v)}</span>
            </div>
            <div class="progress-track sm"><div class="progress-fill" style="width:${Math.max(1, Math.abs(s.v) / maxS * 100).toFixed(1)}%; background:${mapColor(cur.color)};"></div></div>
          </div>
        `).join('');
      }
    }
    window.selectCat = function(i) { activeCat = i; renderStructure(); };

    function renderIncomeAndMerchants() {
      const incs = DATA.income_items;
      const maxI = Math.max(...incs.map(i => i.v), 1);
      document.getElementById('inc-title').textContent = `电子收入来源结构（${fmtMoney(DATA.reconciliation.total_income)}）`;
      document.getElementById('income-bars').innerHTML = incs.map(it => `
        <div>
          <div class="flex-between" style="margin-bottom:4px;">
            <span><span class="tag-chip">${esc(it.tag)}</span>${esc(it.name)}</span>
            <span class="mono fw-600">${fmtMoney(it.v)} (${it.pct.toFixed(1)}%)</span>
          </div>
          <div class="progress-track sm"><div class="progress-fill" style="width:${(it.v / maxI * 100).toFixed(1)}%; background:${mapColor(it.color)};"></div></div>
        </div>
      `).join('');

      document.getElementById('merchant-tbody').innerHTML = DATA.top_merchants.map(m => `
        <tr>
          <td style="font-family:var(--pf-font-sans);">${esc(m.name)}</td>
          <td class="text-right">${m.count}</td>
          <td class="text-right fw-600">${Number(m.sum).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
          <td class="text-right muted">${Number(m.avg).toFixed(1)}</td>
        </tr>
      `).join('');
    }

    // Tab 4: Data-Driven Special Audits
    function renderAudits() {
      const grid = document.getElementById('audits-grid');
      grid.innerHTML = (DATA.audits || []).map((card, idx) => {
        const badgeCls = toneClass(card.badge_tone);
        const hdr = `<div class="flex-between"><span class="fw-600">${esc(card.title)}</span><span class="txt-xs mono fw-600 ${badgeCls}">${esc(card.badge || '')}</span></div>`;
        const foot = card.footnote ? `<p class="txt-xs muted" style="margin:0;">${esc(card.footnote)}</p>` : '';

        if (card.type === 'list_card') {
          const body = (card.items || []).map(it => `
            <div class="subcard txt-xs">
              <div class="flex-between fw-600"><span>${esc(it.title)}</span><span class="mono">${fmtMoney(it.amount)}</span></div>
              <div class="muted" style="margin-top:3px;">${esc(it.desc || '')}</div>
            </div>
          `).join('');
          return `<div class="card stack-md">${hdr}<div class="stack-sm">${body}</div>${foot}</div>`;
        }

        if (card.type === 'stacked_bar_formula_card') {
          const rows = card.monthly || [];
          const W = 460, H = 192, padL = 38, padR = 10, padT = 16, padB = 30;
          const rawMax = Math.max(...rows.map(d => (d.a || 0) + (d.b || 0)), 100);
          const step = rawMax > 2000 ? 1000 : (rawMax > 800 ? 300 : (rawMax > 300 ? 150 : 50));
          const maxV = Math.ceil(rawMax / step) * step * 1.1;
          const yOf = v => padT + (1 - v / maxV) * (H - padT - padB);
          const sw = (W - padL - padR) / Math.max(1, rows.length);
          let svg = `<svg viewBox="0 0 ${W} ${H}" style="width:100%; min-width:320px; height:auto; display:block;">`;
          for (let g = 0; g <= maxV; g += step) {
            svg += `<line x1="${padL}" y1="${yOf(g).toFixed(1)}" x2="${W - padR}" y2="${yOf(g).toFixed(1)}" stroke="var(--pf-border)" stroke-dasharray="${g === 0 ? '' : '3,3'}" stroke-width="0.8"/>`;
            svg += `<text x="${padL - 5}" y="${(yOf(g) + 4).toFixed(1)}" text-anchor="end" fill="var(--pf-muted)" font-size="11" font-family="monospace">${g}</text>`;
          }
          rows.forEach((d, i) => {
            const x = padL + i * sw + 4;
            const bw = Math.max(6, sw - 8);
            const yBase = yOf(0);
            const ha = yBase - yOf(d.a || 0);
            const hb = yBase - yOf(d.b || 0);
            if (d.a > 0) svg += `<rect x="${x.toFixed(1)}" y="${(yBase - ha).toFixed(1)}" width="${bw.toFixed(1)}" height="${ha.toFixed(1)}" fill="var(--pf-c4)"/>`;
            if (d.b > 0) svg += `<rect x="${x.toFixed(1)}" y="${(yBase - ha - hb).toFixed(1)}" width="${bw.toFixed(1)}" height="${hb.toFixed(1)}" rx="2" fill="var(--pf-error)"/>`;
            svg += `<text x="${(x + bw / 2).toFixed(1)}" y="${H - 10}" text-anchor="middle" fill="var(--pf-muted)" font-size="11">${esc(d.m)}</text>`;
          });
          svg += `</svg>`;
          const leg = `
            <div class="legend" style="margin-top:4px;">
              <span class="legend-item"><span class="swatch" style="background:var(--pf-c4)"></span>${esc(card.series_a_label)} (${fmtMoney(card.series_a_total, 0)})</span>
              <span class="legend-item"><span class="swatch" style="background:var(--pf-error)"></span>${esc(card.series_b_label)} (${fmtMoney(card.series_b_total, 0)})</span>
            </div>`;
          const fboxes = (card.formula_boxes || []).length ? `
            <div class="grid-3" style="gap:8px;">
              ${card.formula_boxes.map((b, bi) => `
                <div class="subcard txt-xs" style="${bi === card.formula_boxes.length - 1 ? 'border:1px solid var(--pf-border);' : ''}">
                  <div class="muted">${esc(b.label)}</div>
                  <div class="mono fw-700 ${toneClass(b.tone)}" style="margin-top:2px;">${fmtMoney(b.value)}</div>
                </div>
              `).join('')}
            </div>` : '';
          return `<div class="card stack-md">${hdr}<div class="chart-wrap">${svg}${leg}</div>${fboxes}${foot}</div>`;
        }

        if (card.type === 'hbar_card') {
          const items = card.items || [];
          const maxV = Math.max(...items.map(it => it.v), 1);
          const bars = items.map(it => `
            <div class="txt-xs">
              <div class="flex-between" style="margin-bottom:3px;"><span>${esc(it.n)}</span><span class="mono fw-600">${fmtMoney(it.v)}</span></div>
              <div class="progress-track sm"><div class="progress-fill" style="width:${(it.v / maxV * 100).toFixed(1)}%; background:var(--pf-primary);"></div></div>
            </div>
          `).join('');
          return `<div class="card stack-md">${hdr}<div class="stack-sm">${bars}</div>${foot}</div>`;
        }

        if (card.type === 'table_card') {
          const cols = card.columns || [];
          const rows = card.rows || [];
          const thead = cols.map((c, ci) => `<th class="${ci > 0 ? 'text-right' : ''}">${esc(c)}</th>`).join('');
          const tbody = rows.length ? rows.map(r => `
            <tr>${r.map((cell, ci) => {
              if (ci === 0) return `<td style="font-family:var(--pf-font-sans);">${esc(cell)}</td>`;
              const isLast = ci === r.length - 1;
              const num = Number(cell);
              const cls = isLast ? (num > 0 ? 'c-success fw-600' : (num < 0 ? 'c-warning fw-600' : '')) : '';
              const txt = isNaN(num) ? esc(cell) : ((isLast && num > 0 ? '+' : '') + num.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
              return `<td class="text-right ${cls}">${txt}</td>`;
            }).join('')}</tr>
          `).join('') : `<tr><td colspan="${cols.length}" class="muted">本期无相关资金流转记录</td></tr>`;
          return `<div class="card stack-md">${hdr}<div class="chart-wrap"><table class="data-table"><thead><tr>${thead}</tr></thead><tbody class="mono">${tbody}</tbody></table></div>${foot}</div>`;
        }

        return '';
      }).join('');
    }

    // Tab 5: Dynamic Simulator
    function initSimulator() {
      const sim = DATA.simulator;
      if (!sim) return;
      document.getElementById('sim-title').textContent = sim.title || '未来预算与储蓄模拟器';
      document.getElementById('sim-subtitle').textContent = sim.subtitle || '';
      document.getElementById('sim-goal-label').textContent = sim.goal_label || `目标储备金（${fmtMoney(sim.goal_amount, 0)}）`;
      document.getElementById('sim-footnote').textContent = sim.footnote || '';

      const sliders = sim.sliders || [];
      document.getElementById('sim-sliders').innerHTML = sliders.map(sl => `
        <label class="slider-item">
          <div class="flex-between">
            <span>${esc(sl.label)}</span>
            <span id="val-${esc(sl.id)}" class="mono fw-600 ${sl.kind.startsWith('income') ? 'c-success' : 'c-primary'}"></span>
          </div>
          <input id="sl-${esc(sl.id)}" type="range" min="${sl.min}" max="${sl.max}" step="${sl.step}" value="${sl.default}" />
        </label>
      `).join('');

      function formatSliderVal(sl, v) {
        if (sl.kind === 'expense_cut') return `-¥${Number(v).toLocaleString()}${sl.unit || ''}`;
        if (sl.prefix) return `${sl.prefix}${Number(v).toLocaleString()}${sl.unit || ''}`;
        if (sl.unit && sl.unit.includes('次')) return `${v}${sl.unit}`;
        return `¥${Number(v).toLocaleString()}${sl.unit || ''}`;
      }

      function updateSim() {
        let projInc = Number(sim.base_income);
        let projExp = Number(sim.base_net_expense);
        sliders.forEach(sl => {
          const v = Number(document.getElementById('sl-' + sl.id).value);
          document.getElementById('val-' + sl.id).textContent = formatSliderVal(sl, v);
          const mult = Number(sl.multiplier != null ? sl.multiplier : 1);
          const baseA = Number(sl.base_annual || 0);
          if (sl.kind === 'expense_cap') {
            projExp += (v * mult - baseA);
          } else if (sl.kind === 'expense_cut') {
            projExp -= v * mult;
          } else if (sl.kind === 'income_replace') {
            projInc += (v * mult - baseA);
          } else if (sl.kind === 'income_add') {
            projInc += v * mult;
          }
        });
        projExp = Math.max(Number(sim.min_expense_floor || 0), projExp);
        const surp = projInc - projExp;
        const rate = projInc > 0 ? (surp / projInc * 100) : 0;
        const goal = Math.max(1, Number(sim.goal_amount || 10000));
        const pct = Math.max(0, Math.round(surp / goal * 100));

        document.getElementById('out-inc').textContent = fmtMoney(Math.round(projInc), 0);
        document.getElementById('out-mexp').textContent = fmtMoney(Math.round(projExp / 12), 0);
        const surpEl = document.getElementById('out-surp');
        surpEl.textContent = fmtSigned(Math.round(surp), 0);
        surpEl.className = `mono fw-700 txt-base ${surp >= goal * 0.8 ? 'c-success' : (surp >= 0 ? 'c-warning' : 'c-error')}`;
        document.getElementById('out-rate').textContent = `${rate.toFixed(1)}%`;
        document.getElementById('out-pct').textContent = `${pct}%`;

        const bar = document.getElementById('out-bar');
        bar.style.width = `${Math.min(100, pct)}%`;
        bar.style.background = pct >= 100 ? 'var(--pf-success)' : (pct >= 65 ? 'var(--pf-warning)' : 'var(--pf-error)');

        const ths = sim.advice_thresholds || [];
        const hit = ths.find(t => surp >= t.min_surplus) || ths[ths.length - 1];
        document.getElementById('out-advice').textContent = hit ? hit.text : '';
      }

      sliders.forEach(sl => {
        document.getElementById('sl-' + sl.id).addEventListener('input', updateSim);
      });
      document.getElementById('sim-reset').addEventListener('click', () => {
        sliders.forEach(sl => {
          document.getElementById('sl-' + sl.id).value = sl.default;
        });
        updateSim();
      });
      updateSim();
    }

    // Boot
    renderHeader();
    renderOverview();
    renderMonthly();
    renderBehavior();
    renderStructure();
    renderIncomeAndMerchants();
    renderAudits();
    initSimulator();
  </script>
</body>
</html>
"""


def render_dashboard(summary_path, out_path):
    summary = json.loads(Path(summary_path).read_text(encoding="utf-8-sig"))
    title = summary.get("meta", {}).get("title", "个人财务分析看板")
    # Safe JSON embedding inside <script type="application/json">
    safe_json = json.dumps(summary, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__PAGE_TITLE__", title).replace("__DASHBOARD_JSON__", safe_json)

    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(html, encoding="utf-8")
    print(f"Offline-portable Finance Dashboard saved to: {out_p} ({len(html):,} chars)")


def main():
    parser = argparse.ArgumentParser(description="Render offline-portable interactive Finance Dashboard HTML.")
    parser.add_argument("--summary", required=True, help="Path to analysis_summary.json.")
    parser.add_argument("--out", required=True, help="Output .html path.")
    args = parser.parse_args()
    render_dashboard(args.summary, args.out)


if __name__ == "__main__":
    main()
