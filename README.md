[English](README.md) | [简体中文](README_ZH.md)

# TradingView-Dark Trade-by-Trade Review Handbook — Prompt Template

A reusable **prompt template** for building a dark, TradingView-style **trade-by-trade review handbook**. It comes with a **zero-dependency Python demo** and a sample **vector PDF**.

Give an AI coding assistant (Claude Code, Codex, Cursor, …) your trade log and OHLCV candles. It writes a stdlib-only Python script that renders a landscape A4 **vector PDF + HTML** handbook with:

- an overview cover page with KPI cards (net PnL, WR, PF, Sharpe, max drawdown, active days)
- an equity curve, a drawdown band and a daily PnL **calendar heatmap**
- a structure breakdown: PnL by setup, PnL by exit type, an **MFE-capture scatter** and a ranked table of losing trades
- a **clickable table of contents** grouped by strategy
- one page per trade with **buy/sell arrows** pinned to their exact candles, a **picture-in-picture entry close-up**, a **position PnL% curve** with MFE/MAE and a trailing stop, a higher-timeframe macro chart, and **post-exit validation** cards

It works for US stocks, China A-shares, futures, crypto and options. To use it, replace the `【用户配置区】` (user config) block at the top of the prompt.

> The prompt text and the generated pages are in Chinese. Any capable assistant can follow the prompt and can also translate the labels.

## Preview

| Cover | Equity & Calendar | Anatomy |
|---|---|---|
| ![](previews/p01_cover.png) | ![](previews/p02_equity_cal.png) | ![](previews/p03_anatomy.png) |
| **Long win** | **Short win** | **Stop-loss** |
| ![](previews/p05_long_win.png) | ![](previews/p06_short_win.png) | ![](previews/p07_loss_sl.png) |

## Repository layout

```
.
├── README_PROMPT.md                  # The master prompt (Chinese): config slots, palette, 8 chart rules, page specs, JSON data contract
├── demo_trade_review_handbook.py     # Minimal runnable generator, pure Python stdlib, 100% synthetic data
├── demo_trade_review_handbook.html   # Sample output (open in any browser)
├── demo_trade_review_handbook.pdf    # Sample output: 7-page vector PDF
├── previews/                         # 2x PNG page previews
├── README.md / README_ZH.md
└── .gitignore
```

### Core components

| Component | Description |
|---|---|
| **Master prompt** (`README_PROMPT.md`) | 6 config slots (market & timezone, trade data, candle data, setup groups, overlays, output mode). Also defines the TradingView dark palette and its color semantics, 8 "anti-ugly" chart rules, the page architecture (P.01 cover → P.02 equity/calendar → P.03 anatomy → P.04 TOC → per-trade pages), a normalized JSON input contract and a two-stage workflow (render sample PNGs first, then the full book). |
| **Design tokens** (`PAL` in the script) | Background `#131722`, up `#26A69A`, down `#EF5350`, KEY gold, VWAP orange, ZONE blue-violet, MSB cyan, sweep amber, trailing stop pink. |
| **Synthetic data builder** | `build_demo_dataset()` generates 1m bars, 5m macro bars, volume profiles and PnL curves for 3 fully charted trades and a set of summary trades. |
| **Layout solvers** | `resolve_axis_pills()` stops right-axis labels from overlapping. `place_locked_x_arrows()` keeps arrows on their candle's x position and only moves them vertically. `place_inline_sweep_label()` places sweep labels. The PiP close-up goes in the chart corner with the fewest collisions. |
| **Renderers** | Inline SVG for the cover, equity/calendar, anatomy, TOC and trade pages, plus the HTML/CSS shell (`@page 297mm×210mm`, 1122×794 px pages). |
| **Exporter** | `find_headless_browser()` and `--print-to-pdf` for a vector PDF; `--qa-pngs` for 2x PNG previews. |

## Requirements & quick start

- **Python 3.10+** (uses `X | None` type hints), with **no third-party packages**.
- Optional: **Google Chrome / Microsoft Edge / Chromium**, used for PDF/PNG export. Without one, the script writes only the HTML; open it in a browser and use Print → Save as PDF.

```bash
python demo_trade_review_handbook.py                  # HTML + PDF next to the script
python demo_trade_review_handbook.py --qa-pngs        # also export 2x PNG per page
python demo_trade_review_handbook.py --html-only      # skip the browser step
python demo_trade_review_handbook.py --out-dir ./demo_out
```

> **Windows note:** browser auto-detection checks the standard macOS app paths and `google-chrome` / `chromium` / `microsoft-edge` on `PATH`. On Windows, add Chrome's or Edge's folder to `PATH`, or use `--html-only` and print from the browser.

### Using the prompt with your own data

1. Export your trades (broker CSV, backtest JSON or a manual table) and the matching OHLCV candles: an execution timeframe such as 1m/5m plus a macro timeframe such as 5m/15m/1h.
2. Copy the prompt from `README_PROMPT.md` and fill in the 6 config slots.
3. Have the assistant render **2–3 sample pages first** (a winning long, a winning short and a loss) and check them. Once they look right, render the full PDF.

## Disclaimer

All market data and trades in the demo are **synthetic**. This is a visualization and journaling tool, not investment advice.

## Credits

- **Original author:** `chase300`, a member of the **Alpha夜航社** community. It was first posted in the `#学习资料` channel as 《逐笔交易复盘手册 Prompt 模版》 (Trade-by-Trade Review Handbook Prompt Template) on 2026/11/27.
- **Curated & archived by:** `yy` ([gongxy810](https://github.com/gongxy810)), who also wrote the bilingual (EN/ZH) documentation.

All rights to the original prompt and demo belong to the original author. If you share them, please keep this attribution.
