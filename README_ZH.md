[English](README.md) | [简体中文](README_ZH.md)

# TradingView 暗黑风格 · 逐笔交易复盘手册 Prompt 模版

一套 **TradingView 暗黑风格逐笔交易复盘手册 Prompt 模版**，附**零依赖 Python 最小 Demo** 与**矢量 PDF 示例**。

将成交记录与 K 线数据交给支持代码执行的 AI 助手（Claude Code / Codex / Cursor 等），即可生成横版 A4 **矢量 PDF + HTML** 复盘手册，包含：

- **全景封面**：6 张 KPI 卡（总净收益、胜率、盈利因子、夏普、最大回撤、活跃交易日）+ 多空/时段/分级拆分条 + 策略分组跳转卡
- **资金净值曲线 + EOD 回撤带 + 多月盈亏日历热图**
- **结构解剖**：策略分组净收益、平仓方式盈亏、**MFE 捕获散点**（100% / 70% 捕获线）、亏损单排序表
- **可点击目录**（按策略分组，页码直达，每页可一键返回）
- **逐笔详情页**：**买卖箭头**锁定对应 K 线 X 轴、**局部入场特写**画中画、**持仓盈亏曲线**（MFE/MAE + 移动止损阶梯）、高周期宏观小窗、执行时间轴、入场逻辑，以及**离场后验证** / 执行转化效率 / 交易机理三格增量复盘

适配美股、A股、期货、加密货币、期权，**只需替换 Prompt 开头的【用户配置区】即可使用**。

## 效果预览

| 封面 | 净值与日历 | 结构解剖 |
|---|---|---|
| ![](previews/p01_cover.png) | ![](previews/p02_equity_cal.png) | ![](previews/p03_anatomy.png) |
| **盈利做多** | **盈利做空** | **止损单** |
| ![](previews/p05_long_win.png) | ![](previews/p06_short_win.png) | ![](previews/p07_loss_sl.png) |

## 目录结构

```
.
├── README_PROMPT.md                  # 完整主提示词：配置槽、色板、8 条图表铁律、页面架构、JSON 数据契约
├── demo_trade_review_handbook.py     # 最小可运行生成器（纯标准库，100% 模拟数据）
├── demo_trade_review_handbook.html   # 示例成品 HTML（任意浏览器打开）
├── demo_trade_review_handbook.pdf    # 示例成品：7 页矢量 PDF
├── previews/                         # 各页 2x PNG 预览
├── README.md / README_ZH.md
└── .gitignore
```

### 核心组件

| 组件 | 说明 |
|---|---|
| **主提示词**（`README_PROMPT.md`） | 6 项配置槽（市场/时区、交易记录、K 线数据、策略分组、叠加因子、输出模式），以及 TradingView 暗黑色板与因子语义色、防丑陋 8 条铁律、页面架构（P.01 封面 → P.02 净值日历 → P.03 结构解剖 → P.04 目录 → 逐笔详情页）、标准 JSON 输入契约和"先样张、后全量"的两阶段流程 |
| **设计令牌**（脚本中的 `PAL`） | 背景 `#131722`、涨 `#26A69A`、跌 `#EF5350`、KEY 金、VWAP 橙、ZONE 蓝紫灰、MSB 电青、扫损琥珀、移动止损粉红 |
| **模拟数据构造** | `build_demo_dataset()` 为 3 笔完整图表交易和若干汇总交易生成 1m K 线、5m 宏观 K 线、成交量分布与持仓盈亏曲线 |
| **排版求解器** | `resolve_axis_pills()` 防止右轴标签重叠；`place_locked_x_arrows()` 让箭头锁定 X 轴、只纵向避让；`place_inline_sweep_label()` 摆放针尖扫损标注；画中画特写自动停在冲突最少的角落 |
| **渲染器** | 封面、净值/日历、结构解剖、目录、逐笔页的内联 SVG，以及 HTML/CSS 外壳（`@page 297mm×210mm`，每页 1122×794 px） |
| **导出器** | `find_headless_browser()` + `--print-to-pdf` 导出矢量 PDF；`--qa-pngs` 导出 2x PNG |

## 环境依赖与快速上手

- **Python 3.10+**（使用了 `X | None` 类型注解），**无需任何第三方库**
- 可选：**Chrome / Edge / Chromium**，用于导出 PDF/PNG。没有浏览器时脚本只生成 HTML，可在浏览器中"打印 → 另存为 PDF"

```bash
python demo_trade_review_handbook.py                  # 在脚本目录生成 HTML + PDF
python demo_trade_review_handbook.py --qa-pngs        # 同时导出每页 2x PNG
python demo_trade_review_handbook.py --html-only      # 跳过浏览器导出
python demo_trade_review_handbook.py --out-dir ./demo_out
```

> **Windows 提示**：浏览器自动检测只覆盖 macOS 标准安装路径和 `PATH` 中的 `google-chrome` / `chromium` / `microsoft-edge`。在 Windows 上，请把 Chrome 或 Edge 的安装目录加入 `PATH`，或使用 `--html-only` 后在浏览器中打印。

### 用自己的数据生成手册

1. 准备交易记录（券商 CSV / 回测 JSON / 手工表格），以及对应时段的 OHLCV K 线（执行周期如 1m/5m，宏观周期如 5m/15m/1h）
2. 复制 `README_PROMPT.md` 中的完整提示词，填写 6 项配置槽
3. 让 AI **先渲染 2–3 张样张**（盈利多 / 盈利空 / 亏损单）检查效果，确认无误后再生成全量 PDF

## 免责声明

Demo 中的全部行情与交易均为**模拟合成数据**。本项目仅是可视化与复盘工具，不构成任何投资建议。

## 出处声明（Credits）

- **原作者**：Alpha夜航社 群成员 `chase300`，发布于 `#学习资料` 帖子《逐笔交易复盘手册 Prompt 模版》（2026/11/27）
- **整理归档**：`yy`（[gongxy810](https://github.com/gongxy810)），补充中英双语文档

原始 Prompt 与 Demo 的版权归原作者所有。转载或二次分享请保留出处。
