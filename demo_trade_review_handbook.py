#!/usr/bin/env python3
"""Universal TradingView-Dark Trade-by-Trade Review Handbook — Minimal Standalone Demo.

Pure Python stdlib (zero third-party dependencies). Generates:
  1. Standalone vector SVG + HTML/CSS handbook (viewable in any browser)
  2. Crisp vector landscape A4 PDF via headless Chrome / Edge (optional auto-detect)
  3. High-DPI (2x) PNG page previews for quick visual QA

All market data and trades in this demo are 100% synthetic placeholder examples.
Usage:
    python3 demo_trade_review_handbook.py
    python3 demo_trade_review_handbook.py --out-dir ./demo_out --qa-pngs
"""
from __future__ import annotations

import argparse
import calendar
from collections import Counter, defaultdict
import html
import math
from pathlib import Path
import random
import shutil
import subprocess
from typing import Any

# =============================================================================
# 1. Design Tokens — TradingView Dark Minimalist System
# =============================================================================

PAL = {
    "bg": "#131722",
    "panel": "#1E222D",
    "panel2": "#181C27",
    "border": "#2A2E39",
    "grid": "#202534",
    "text": "#D1D4DC",
    "sub": "#868D9E",
    "muted": "#5D667A",
    "up": "#26A69A",
    "down": "#EF5350",
    "gold": "#FFD54F",
    "amber": "#FFB74D",
    "sweep": "#FFCA28",
    "vwap": "#FF9800",
    "cyan": "#00BCD4",
    "msb": "#00E5FF",
    "zone_edge": "#7986CB",
    "zone_fill": "rgba(121,134,203,0.18)",
    "zone_txt": "#9FA8DA",
    "violet": "#CE93D8",
    "trail": "#F06292",
    "blue": "#2962FF",
    "va_fill": "rgba(41,98,255,0.08)",
    "poc": "#78909C",
    "vp_pos": "rgba(0,188,212,0.26)",
    "vp_tip": "#00BCD4",
}

SETUP_ORDER = [
    ("BREAKOUT_RETEST_L", "突破回踩 · 做多", "放量突破关键阻力后回踩企稳顺势做多"),
    ("FAILED_BREAK_S", "阻力假突破 · 做空", "扫损前高流动性后跌回结构位顺势做空"),
    ("TREND_PULLBACK_L", "趋势回踩 · 做多", "多头趋势中回踩 VWAP 与供需区低吸做多"),
]
SETUP_META = {k: (title, desc) for k, title, desc in SETUP_ORDER}


def esc(s: Any) -> str:
    return html.escape(str(s if s is not None else ""))


def fmt_px(v: Any) -> str:
    if v is None:
        return "--"
    x = float(v)
    return f"{x:.1f}" if abs(x) >= 1000 else f"{x:.2f}"


def fmt_usd(v: Any, signed: bool = True) -> str:
    if v is None:
        return "--"
    x = float(v)
    return f"{'+' if x >= 0 else '-'}${abs(x):,.2f}" if signed else f"${abs(x):,.2f}"


def fmt_pct(v: Any, signed: bool = True, dec: int = 1) -> str:
    if v is None:
        return "--"
    x = float(v)
    return f"{'+' if x >= 0 else '-'}{abs(x):.{dec}f}%" if signed else f"{x:.{dec}f}%"


def hm_to_min(hm: str) -> int:
    h, m = hm.split(":")[:2]
    return int(h) * 60 + int(m)


def min_to_hm(total_m: int) -> str:
    return f"{total_m // 60:02d}:{total_m % 60:02d}"


# =============================================================================
# 2. Deterministic Synthetic Data Builder (100% Fictional Demo Data)
# =============================================================================

def _generate_day_1m_bars(
    seed: int,
    anchors: list[tuple[int, float]],
    base_vol: float = 120_000.0,
    noise_scale: float = 0.0009,
    wick_overrides: dict[int, tuple[float | None, float | None, float]] | None = None,
) -> list[dict[str, Any]]:
    """Generate 390 realistic 1m OHLCV bars (09:30..15:59) following piecewise anchors."""
    rng = random.Random(seed)
    wick_overrides = wick_overrides or {}
    anchors = sorted(anchors, key=lambda x: x[0])

    def target_at(idx: int) -> float:
        if idx <= anchors[0][0]:
            return anchors[0][1]
        if idx >= anchors[-1][0]:
            return anchors[-1][1]
        for (i0, p0), (i1, p1) in zip(anchors, anchors[1:]):
            if i0 <= idx <= i1:
                t = (idx - i0) / max(1, i1 - i0)
                return p0 + (p1 - p0) * t
        return anchors[-1][1]

    bars: list[dict[str, Any]] = []
    prev_c = anchors[0][1]
    cum_pv = 0.0
    cum_v = 0.0
    start_m = 9 * 60 + 30

    for i in range(390):
        tgt = target_at(i)
        o = prev_c
        # Pull gently toward piecewise anchor with small realistic candle variance
        drift = (tgt - o) * 0.72
        jitter = rng.gauss(0.0, tgt * noise_scale)
        c = round(o + drift + jitter, 2)
        if i in {a[0] for a in anchors}:
            c = round(tgt, 2)

        body_hi = max(o, c)
        body_lo = min(o, c)
        w_up = abs(rng.gauss(0.0, tgt * noise_scale * 0.7))
        w_dn = abs(rng.gauss(0.0, tgt * noise_scale * 0.7))
        h = round(body_hi + w_up, 2)
        l = round(body_lo - w_dn, 2)

        vol_mult = 1.0 + 0.9 * math.exp(-i / 28.0) + 0.6 * math.exp(-(389 - i) / 25.0)
        vol = int(base_vol * vol_mult * rng.uniform(0.55, 1.55))

        if i in wick_overrides:
            ov_h, ov_l, ov_v = wick_overrides[i]
            if ov_h is not None:
                h = round(max(body_hi, ov_h), 2)
            if ov_l is not None:
                l = round(min(body_lo, ov_l), 2)
            vol = int(vol * ov_v)

        tp = (h + l + c) / 3.0
        cum_pv += tp * vol
        cum_v += vol
        vwap = round(cum_pv / max(cum_v, 1.0), 2)

        bars.append({
            "t": min_to_hm(start_m + i),
            "o": round(o, 2),
            "h": round(h, 2),
            "l": round(l, 2),
            "c": round(c, 2),
            "v": vol,
            "vwap": vwap,
        })
        prev_c = c
    return bars


def _aggregate_5m(bars_1m: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i in range(0, len(bars_1m), 5):
        chunk = bars_1m[i : i + 5]
        if not chunk:
            continue
        out.append({
            "t_start": chunk[0]["t"],
            "t_end": chunk[-1]["t"],
            "o": chunk[0]["o"],
            "h": max(b["h"] for b in chunk),
            "l": min(b["l"] for b in chunk),
            "c": chunk[-1]["c"],
            "v": sum(b["v"] for b in chunk),
            "vwap": chunk[-1]["vwap"],
        })
    return out


def _build_volume_profile(bars_1m: list[dict[str, Any]], bins: int = 24) -> list[dict[str, float]]:
    lo = min(b["l"] for b in bars_1m)
    hi = max(b["h"] for b in bars_1m)
    step = max((hi - lo) / bins, 0.05)
    buckets = [0.0] * bins
    for b in bars_1m:
        mid = 0.5 * (b["h"] + b["l"])
        idx = min(bins - 1, max(0, int((mid - lo) / step)))
        buckets[idx] += b["v"]
    return [{"price": round(lo + (i + 0.5) * step, 2), "vol": v} for i, v in enumerate(buckets)]


def _build_pnl_curve(
    bars_1m: list[dict[str, Any]],
    entry_i: int,
    exit_i: int,
    entry_px: float,
    sl_px: float,
    side: str,
    leverage: float = 1.0,
    trail_steps: list[tuple[int, float]] | None = None,
) -> tuple[list[dict[str, Any]], float, float, str]:
    """Compute minute-by-minute ROI% and R-multiple curve during hold window."""
    risk = max(abs(entry_px - sl_px), 0.01)
    is_long = side == "LONG"
    trail_steps = sorted(trail_steps or [], key=lambda x: x[0])

    curve: list[dict[str, Any]] = []
    mfe_pct = -999.0
    mae_pct = 999.0
    mfe_t = bars_1m[entry_i]["t"]

    for idx in range(entry_i, exit_i + 1):
        b = bars_1m[idx]
        px = b["c"]
        signed_move = (px - entry_px) if is_long else (entry_px - px)
        roi_pct = (signed_move / entry_px) * 100.0 * leverage
        r_mult = signed_move / risk

        # Current active trailing stop price (if any)
        cur_stop = sl_px
        for s_idx, s_px in trail_steps:
            if idx >= s_idx:
                cur_stop = s_px
        stop_move = (cur_stop - entry_px) if is_long else (entry_px - cur_stop)
        trail_roi = (stop_move / entry_px) * 100.0 * leverage if trail_steps and idx >= trail_steps[0][0] else None

        if roi_pct > mfe_pct:
            mfe_pct = roi_pct
            mfe_t = b["t"]
        mae_pct = min(mae_pct, roi_pct)
        curve.append({
            "t": b["t"],
            "roi_pct": round(roi_pct, 2),
            "r_mult": round(r_mult, 2),
            "stop_px": round(cur_stop, 2),
            "trail_roi_pct": round(trail_roi, 2) if trail_roi is not None else None,
        })
    return curve, round(mfe_pct, 1), round(min(0.0, mae_pct), 1), mfe_t


def build_demo_dataset() -> dict[str, Any]:
    """Build a coherent 18-trade synthetic 3-month portfolio + 3 rich full-chart trades."""

    # --- Showcase Trade #1: AAPL Breakout Retest Long (Winner + Partial + Trailing Stop) ---
    aapl_1m = _generate_day_1m_bars(
        seed=101,
        anchors=[
            (0, 218.80), (14, 217.65), (26, 217.95), (34, 217.30),
            (39, 217.55), (41, 218.25), (43, 218.55),  # 10:13 entry
            (54, 220.40), (62, 221.35), (68, 222.55),  # TP1 @ 10:32, peak @ 10:38
            (72, 222.25), (82, 220.15), (96, 220.60),  # exit @ 10:42, pullback after!
            (150, 221.10), (240, 220.40), (330, 221.60), (389, 221.25),
        ],
        base_vol=180_000,
        noise_scale=0.00055,
        wick_overrides={
            38: (None, 217.02, 2.3),  # 10:08 sweep wick below PDL 217.20
            41: (218.42, 217.48, 1.9),
            68: (222.82, None, 2.2),
            72: (222.45, 221.85, 1.7),
        },
    )
    aapl_entry_i, aapl_tp1_i, aapl_exit_i = 43, 62, 72
    aapl_entry_px = aapl_1m[aapl_entry_i]["c"]
    aapl_exit_px = aapl_1m[aapl_exit_i]["c"]
    aapl_sl = 217.05
    aapl_tp1 = 221.20
    aapl_tgt = 223.20
    aapl_trail = [(52, 218.55), (62, 220.45), (68, 221.85)]
    aapl_curve, aapl_mfe, aapl_mae, aapl_mfe_t = _build_pnl_curve(
        aapl_1m, aapl_entry_i, aapl_exit_i, aapl_entry_px, aapl_sl, "LONG", leverage=5.0, trail_steps=aapl_trail
    )
    # 5x synthetic intraday margin/CFD-like ROI scale for crisp visual curve
    aapl_roi = round((aapl_exit_px - aapl_entry_px) / aapl_entry_px * 100.0 * 5.0, 1)
    aapl_qty = 400
    aapl_pnl = round((aapl_exit_px - aapl_entry_px) * aapl_qty - 18.40, 2)
    aapl_r = round((aapl_exit_px - aapl_entry_px) / (aapl_entry_px - aapl_sl), 2)

    t1 = {
        "id": "DEMO-01",
        "has_full_chart": True,
        "day": "2026-01-14",
        "regime_label": "正常波动",
        "symbol": "AAPL",
        "side": "LONG",
        "setup_key": "BREAKOUT_RETEST_L",
        "grade": "A级",
        "instrument_label": "美股日内 · 400股 · 5×保证金",
        "opened_t": aapl_1m[aapl_entry_i]["t"],
        "closed_t": aapl_1m[aapl_exit_i]["t"],
        "hold_min": aapl_exit_i - aapl_entry_i,
        "entry_px": aapl_entry_px,
        "exit_px": aapl_exit_px,
        "spread_bps": 1.2,
        "capital_usd": 17_480.0,
        "net_pnl_usd": aapl_pnl,
        "roi_pct": aapl_roi,
        "gross_r": round(aapl_r + 0.08, 2),
        "net_r": aapl_r,
        "sl_px": aapl_sl,
        "tp1_px": aapl_tp1,
        "tgt_px": aapl_tgt,
        "rr_ratio": round((aapl_tgt - aapl_entry_px) / (aapl_entry_px - aapl_sl), 2),
        "mfe_pct": aapl_mfe,
        "mae_pct": aapl_mae,
        "mfe_t": aapl_mfe_t,
        "capture_pct": round(aapl_roi / max(aapl_mfe, 0.1) * 100.0, 0),
        "exit_reason": "移动止盈",
        "key_level": 217.50,
        "key_label": "KEY",
        "trigger_desc": "在 $217.50 关键支撑【扫低回抽确认】",
        "context_tag": "1m · 09:30–16:00",
        "confluences": [
            ("多头结构区", "pill-blue"),
            ("MSB结构翻多", "pill-cyan"),
            ("未补失衡区", "pill-green"),
            ("扫PDL下影", "pill-gold"),
            ("5m同向共振", "pill-green"),
            ("量能放大1.9×", "pill-cyan"),
        ],
        "ref_levels_str": "RES 222.80 · KEY 217.50 · POC 218.10",
        "phase_str": "首小时后 · 正股 " + f"{aapl_entry_px:.2f}→{aapl_exit_px:.2f}",
        "gates": ["流动性达标", "点差≤3bp", "趋势对齐", f"R:R {round((aapl_tgt - aapl_entry_px) / (aapl_entry_px - aapl_sl), 2)}"],
        "mechanism_text": "早盘跌破前低扫清止损浮筹后迅速收回关键支撑，放量吞没形成结构翻多与未补失衡区牵引；随后沿 VWAP 上方抬高移动止损，在动能衰竭时精准锁利。",
        "partial_fills": [{"t": aapl_1m[aapl_tp1_i]["t"], "label": f"TP1 减半 200股 @ ${aapl_1m[aapl_tp1_i]['c']:.2f}"}],
        "trail_event": {"t": aapl_1m[52]["t"], "label": f"推保本 · 止损→{aapl_entry_px:.2f}"},
        "overlays": {
            "va": (217.40, 220.80, 218.10),
            "ib": (220.95, 217.02),
            "res_level": 222.80,
            "sup_level": 217.50,
            "trigger_window": (aapl_1m[40]["t"], aapl_1m[43]["t"], "Setup Window"),
            "zone_box": {"start_t": aapl_1m[40]["t"], "end_t": aapl_1m[46]["t"], "low": 217.85, "high": 218.35, "label": "ZONE"},
            "msb": {"start_t": aapl_1m[36]["t"], "break_t": aapl_1m[41]["t"], "price": 218.15, "label": "MSB"},
            "sweep": {"t": aapl_1m[38]["t"], "price": 217.20, "side": "LOW", "label": "PDL"},
            "range_box": None,
        },
        "window_1m": aapl_1m[28:100],
        "full_5m": _aggregate_5m(aapl_1m),
        "vp_nodes": _build_volume_profile(aapl_1m[:100]),
        "pnl_curve": aapl_curve,
    }

    # --- Showcase Trade #2: AMZN Failed Breakout Short (Winner + Range + Sweep PDH) ---
    amzn_1m = _generate_day_1m_bars(
        seed=202,
        anchors=[
            (0, 191.40), (20, 192.30), (35, 192.45), (48, 192.60),
            (53, 193.30), (55, 192.65), (57, 192.35),  # 10:27 short entry
            (66, 190.80), (75, 189.85), (81, 189.40),  # exit @ 10:51
            (92, 190.05), (108, 189.95),
            (180, 189.20), (260, 188.90), (340, 189.50), (389, 189.30),
        ],
        base_vol=150_000,
        noise_scale=0.00055,
        wick_overrides={
            53: (193.62, None, 2.5),  # 10:23 upper sweep wick above PDH 193.35
            56: (192.95, 192.20, 1.8),
            80: (None, 189.18, 2.0),
        },
    )
    amzn_entry_i, amzn_exit_i = 57, 81
    amzn_entry_px = amzn_1m[amzn_entry_i]["c"]
    amzn_exit_px = amzn_1m[amzn_exit_i]["c"]
    amzn_sl = 193.68
    amzn_tp1 = 190.65
    amzn_tgt = 189.10
    amzn_trail = [(66, 192.35), (75, 190.60)]
    amzn_curve, amzn_mfe, amzn_mae, amzn_mfe_t = _build_pnl_curve(
        amzn_1m, amzn_entry_i, amzn_exit_i, amzn_entry_px, amzn_sl, "SHORT", leverage=5.0, trail_steps=amzn_trail
    )
    amzn_roi = round((amzn_entry_px - amzn_exit_px) / amzn_entry_px * 100.0 * 5.0, 1)
    amzn_qty = 450
    amzn_pnl = round((amzn_entry_px - amzn_exit_px) * amzn_qty - 19.20, 2)
    amzn_r = round((amzn_entry_px - amzn_exit_px) / (amzn_sl - amzn_entry_px), 2)

    t2 = {
        "id": "DEMO-02",
        "has_full_chart": True,
        "day": "2026-02-06",
        "regime_label": "高波轮动",
        "symbol": "AMZN",
        "side": "SHORT",
        "setup_key": "FAILED_BREAK_S",
        "grade": "A级",
        "instrument_label": "美股日内 · 450股 · 5×保证金",
        "opened_t": amzn_1m[amzn_entry_i]["t"],
        "closed_t": amzn_1m[amzn_exit_i]["t"],
        "hold_min": amzn_exit_i - amzn_entry_i,
        "entry_px": amzn_entry_px,
        "exit_px": amzn_exit_px,
        "spread_bps": 1.4,
        "capital_usd": 17_310.0,
        "net_pnl_usd": amzn_pnl,
        "roi_pct": amzn_roi,
        "gross_r": round(amzn_r + 0.06, 2),
        "net_r": amzn_r,
        "sl_px": amzn_sl,
        "tp1_px": amzn_tp1,
        "tgt_px": amzn_tgt,
        "rr_ratio": round((amzn_entry_px - amzn_tgt) / (amzn_sl - amzn_entry_px), 2),
        "mfe_pct": amzn_mfe,
        "mae_pct": amzn_mae,
        "mfe_t": amzn_mfe_t,
        "capture_pct": round(amzn_roi / max(amzn_mfe, 0.1) * 100.0, 0),
        "exit_reason": "目标位止盈",
        "key_level": 192.90,
        "key_label": "KEY",
        "trigger_desc": "在 $192.90 阻力位【假突破回落】",
        "context_tag": "1m · 09:30–16:00",
        "confluences": [
            ("震荡上沿受阻", "pill-blue"),
            ("扫PDH上影", "pill-gold"),
            ("箱体下破", "pill-gold"),
            ("MSB结构翻空", "pill-cyan"),
            ("失衡区压制", "pill-green"),
            ("5m同向共振", "pill-green"),
        ],
        "ref_levels_str": "PDH 193.35 · KEY 192.90 · POC 192.20",
        "phase_str": "首小时后 · 正股 " + f"{amzn_entry_px:.2f}→{amzn_exit_px:.2f}",
        "gates": ["流动性达标", "点差≤3bp", "偏离度合理", f"R:R {round((amzn_entry_px - amzn_tgt) / (amzn_sl - amzn_entry_px), 2)}"],
        "mechanism_text": "盘整箱体上沿刺破前高后缺乏承接、留下长上影，跌回阻力下方并击穿结构颈线引发多头止损踩踏；价格跌破 VWAP 加速回落至下方目标区兑现。",
        "partial_fills": [],
        "trail_event": {"t": amzn_1m[66]["t"], "label": f"推保本 · 止损→{amzn_entry_px:.2f}"},
        "overlays": {
            "va": (190.80, 192.95, 192.20),
            "ib": (193.62, 190.45),
            "res_level": 193.35,
            "sup_level": 189.40,
            "trigger_window": (amzn_1m[54]["t"], amzn_1m[57]["t"], "Setup Window"),
            "zone_box": {"start_t": amzn_1m[54]["t"], "end_t": amzn_1m[60]["t"], "low": 192.45, "high": 192.95, "label": "ZONE"},
            "msb": {"start_t": amzn_1m[49]["t"], "break_t": amzn_1m[56]["t"], "price": 192.48, "label": "MSB"},
            "sweep": {"t": amzn_1m[53]["t"], "price": 193.35, "side": "HIGH", "label": "PDH"},
            "range_box": {"start_t": amzn_1m[35]["t"], "end_t": amzn_1m[51]["t"], "low": 192.05, "high": 192.75, "label": "RANGE"},
        },
        "window_1m": amzn_1m[33:106],
        "full_5m": _aggregate_5m(amzn_1m),
        "vp_nodes": _build_volume_profile(amzn_1m[:106]),
        "pnl_curve": amzn_curve,
    }

    # --- Showcase Trade #3: NFLX Trend Pullback Long (Clean Stop-Loss + Risk Avoidance) ---
    nflx_1m = _generate_day_1m_bars(
        seed=303,
        anchors=[
            (0, 682.0), (15, 686.2), (30, 688.5), (44, 686.0),
            (50, 686.6),  # 10:20 entry
            (53, 687.4), (58, 684.8), (62, 683.4),  # 10:32 stop hit
            (74, 679.2), (88, 678.5),  # drops sharply after SL -> 止损避险!
            (160, 677.8), (250, 679.5), (340, 678.0), (389, 678.4),
        ],
        base_vol=90_000,
        noise_scale=0.0006,
        wick_overrides={
            48: (None, 685.10, 1.7),
            62: (None, 683.10, 2.2),
        },
    )
    nflx_entry_i, nflx_exit_i = 50, 62
    nflx_entry_px = nflx_1m[nflx_entry_i]["c"]
    nflx_exit_px = nflx_1m[nflx_exit_i]["c"]
    nflx_sl = 683.55
    nflx_tp1 = 690.50
    nflx_tgt = 694.20
    nflx_curve, nflx_mfe, nflx_mae, nflx_mfe_t = _build_pnl_curve(
        nflx_1m, nflx_entry_i, nflx_exit_i, nflx_entry_px, nflx_sl, "LONG", leverage=5.0
    )
    nflx_roi = round((nflx_exit_px - nflx_entry_px) / nflx_entry_px * 100.0 * 5.0, 1)
    nflx_qty = 100
    nflx_pnl = round((nflx_exit_px - nflx_entry_px) * nflx_qty - 14.50, 2)
    nflx_r = round((nflx_exit_px - nflx_entry_px) / (nflx_entry_px - nflx_sl), 2)

    t3 = {
        "id": "DEMO-03",
        "has_full_chart": True,
        "day": "2026-03-11",
        "regime_label": "正常波动",
        "symbol": "NFLX",
        "side": "LONG",
        "setup_key": "TREND_PULLBACK_L",
        "grade": "B级",
        "instrument_label": "美股日内 · 100股 · 5×保证金",
        "opened_t": nflx_1m[nflx_entry_i]["t"],
        "closed_t": nflx_1m[nflx_exit_i]["t"],
        "hold_min": nflx_exit_i - nflx_entry_i,
        "entry_px": nflx_entry_px,
        "exit_px": nflx_exit_px,
        "spread_bps": 2.1,
        "capital_usd": 13_732.0,
        "net_pnl_usd": nflx_pnl,
        "roi_pct": nflx_roi,
        "gross_r": round(nflx_r + 0.05, 2),
        "net_r": nflx_r,
        "sl_px": nflx_sl,
        "tp1_px": nflx_tp1,
        "tgt_px": nflx_tgt,
        "rr_ratio": round((nflx_tgt - nflx_entry_px) / (nflx_entry_px - nflx_sl), 2),
        "mfe_pct": max(0.0, nflx_mfe),
        "mae_pct": nflx_mae,
        "mfe_t": nflx_mfe_t,
        "capture_pct": None,
        "exit_reason": "硬止损",
        "key_level": 685.80,
        "key_label": "KEY",
        "trigger_desc": "在 $685.80 回踩位【企稳试多】",
        "context_tag": "1m · 09:30–16:00",
        "confluences": [
            ("早盘多头趋势", "pill-blue"),
            ("回踩VWAP附近", "pill-cyan"),
            ("失衡区支撑", "pill-green"),
        ],
        "ref_levels_str": "RES 688.80 · KEY 685.80 · POC 684.90",
        "phase_str": "首小时后 · 正股 " + f"{nflx_entry_px:.2f}→{nflx_exit_px:.2f}",
        "gates": ["流动性达标", "点差≤3bp", f"R:R {round((nflx_tgt - nflx_entry_px) / (nflx_entry_px - nflx_sl), 2)}"],
        "mechanism_text": "早盘冲高后回踩 VWAP 尝试承接，但二次反弹未能收回前高且量能衰减，随后跌破关键低点触发硬止损；纪律离场成功回避后续单边下挫。",
        "partial_fills": [],
        "trail_event": None,
        "overlays": {
            "va": (683.80, 688.10, 684.90),
            "ib": (688.90, 681.90),
            "res_level": 688.80,
            "sup_level": 685.80,
            "trigger_window": (nflx_1m[48]["t"], nflx_1m[50]["t"], "Setup Window"),
            "zone_box": {"start_t": nflx_1m[47]["t"], "end_t": nflx_1m[53]["t"], "low": 685.35, "high": 686.25, "label": "ZONE"},
            "msb": None,
            "sweep": None,
            "range_box": None,
        },
        "window_1m": nflx_1m[32:90],
        "full_5m": _aggregate_5m(nflx_1m),
        "vp_nodes": _build_volume_profile(nflx_1m[:90]),
        "pnl_curve": nflx_curve,
    }

    # --- 15 Additional Lightweight Summary Trades (Synthetic Portfolio Context) ---
    summary_specs = [
        ("2026-01-07", "NVDA", "LONG", "BREAKOUT_RETEST_L", "A级", "10:05", "10:41", 36, "移动止盈", 890.40, 4.8, 6.2, -0.8),
        ("2026-01-09", "AVGO", "SHORT", "FAILED_BREAK_S", "A级", "10:18", "10:52", 34, "目标位止盈", 715.20, 4.1, 4.6, -0.5),
        ("2026-01-16", "MSFT", "LONG", "TREND_PULLBACK_L", "B级", "11:10", "11:28", 18, "硬止损", -295.60, -1.9, 0.4, -2.0),
        ("2026-01-22", "AAPL", "LONG", "BREAKOUT_RETEST_L", "B级", "09:58", "10:36", 38, "TP1全平", 642.80, 3.6, 4.3, -0.4),
        ("2026-01-28", "CRM", "SHORT", "FAILED_BREAK_S", "B级", "13:20", "13:55", 35, "移动止盈", 528.00, 3.1, 4.4, -0.7),
        ("2026-02-03", "NVDA", "LONG", "TREND_PULLBACK_L", "A级", "10:12", "10:58", 46, "移动止盈", 1120.50, 6.4, 7.8, -0.9),
        ("2026-02-11", "MSFT", "SHORT", "FAILED_BREAK_S", "A级", "10:40", "10:56", 16, "硬止损", -312.40, -2.1, 0.2, -2.1),
        ("2026-02-18", "AVGO", "LONG", "BREAKOUT_RETEST_L", "A级", "10:08", "11:02", 54, "目标位止盈", 965.00, 5.5, 6.0, -0.6),
        ("2026-02-24", "AMZN", "LONG", "TREND_PULLBACK_L", "B级", "14:05", "14:44", 39, "保本平仓", 48.20, 0.3, 2.5, -0.6),
        ("2026-02-26", "NFLX", "SHORT", "FAILED_BREAK_S", "A级", "10:14", "10:47", 33, "移动止盈", 834.60, 4.9, 5.9, -0.7),
        ("2026-03-04", "NVDA", "LONG", "BREAKOUT_RETEST_L", "A级", "09:55", "10:49", 54, "移动止盈", 1245.80, 7.1, 8.3, -0.5),
        ("2026-03-06", "CRM", "LONG", "TREND_PULLBACK_L", "B级", "11:05", "11:21", 16, "结构止损", -248.00, -1.6, 0.6, -1.7),
        ("2026-03-17", "AAPL", "SHORT", "FAILED_BREAK_S", "B级", "10:25", "11:12", 47, "TP1全平", 690.50, 4.0, 5.1, -0.4),
        ("2026-03-20", "AVGO", "LONG", "TREND_PULLBACK_L", "A级", "10:30", "11:18", 48, "移动止盈", 782.40, 4.5, 5.6, -0.8),
        ("2026-03-25", "MSFT", "SHORT", "FAILED_BREAK_S", "B级", "13:45", "14:04", 19, "结构止损", -218.50, -1.4, 0.5, -1.5),
    ]
    extra_trades = []
    for idx, (day, sym, side, skey, grade, ot, ct, hm, exr, pnl, roi, mfe, mae) in enumerate(summary_specs, 4):
        extra_trades.append({
            "id": f"DEMO-{idx:02d}",
            "has_full_chart": False,
            "day": day,
            "symbol": sym,
            "side": side,
            "setup_key": skey,
            "grade": grade,
            "instrument_label": "美股日内 · 5×保证金（组合统计项）",
            "opened_t": ot,
            "closed_t": ct,
            "hold_min": hm,
            "net_pnl_usd": pnl,
            "roi_pct": roi,
            "mfe_pct": mfe,
            "mae_pct": mae,
            "exit_reason": exr,
        })

    all_trades = [t1, t2, t3] + extra_trades

    # Build complete Mon-Fri trading day calendar for 2026-01..2026-03
    pnl_by_day: dict[str, float] = defaultdict(float)
    cnt_by_day: dict[str, int] = Counter()
    for t in all_trades:
        pnl_by_day[t["day"]] += t["net_pnl_usd"]
        cnt_by_day[t["day"]] += 1

    daily_records: list[dict[str, Any]] = []
    holidays = {"2026-01-01", "2026-01-19", "2026-02-16"}
    for mo in (1, 2, 3):
        _, ndays = calendar.monthrange(2026, mo)
        for d in range(1, ndays + 1):
            if calendar.weekday(2026, mo, d) >= 5:
                continue
            iso = f"2026-{mo:02d}-{d:02d}"
            if iso in holidays:
                continue
            daily_records.append({
                "day": iso,
                "pnl": round(pnl_by_day.get(iso, 0.0), 2),
                "n": cnt_by_day.get(iso, 0),
            })

    return {
        "title": "TradingView 暗黑风格 · 逐笔交易复盘手册（最小演示 Demo）",
        "subtitle": "2026-01-02 .. 2026-03-31 · 通用日内价格行为演示策略 · 100% 模拟合成数据（18笔组合统计 + 3笔完整逐笔详图）",
        "trades": all_trades,
        "daily": daily_records,
    }


# =============================================================================
# 3. Collision & Placement Solvers (Clean Zero-Overlap Geometry)
# =============================================================================

def _rect_overlap(ax0: float, ay0: float, ax1: float, ay1: float, bx0: float, by0: float, bx1: float, by1: float) -> float:
    return max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(0.0, min(ay1, by1) - max(ay0, by0))


def resolve_axis_pills(items: list[dict[str, Any]], y_min: float, y_max: float, min_gap: float = 15.0) -> list[dict[str, Any]]:
    ordered = sorted(items, key=lambda d: (-d.get("priority", 1), d["y"]))
    placed: list[dict[str, Any]] = []
    for it in ordered:
        ty = max(y_min, min(y_max, float(it["y"])))
        best_y = None
        for step in range(40):
            for sign in ((0,) if step == 0 else (1, -1)):
                cand = ty + sign * step * (min_gap * 0.5)
                if y_min <= cand <= y_max and all(abs(cand - p["placed_y"]) >= min_gap for p in placed):
                    best_y = cand
                    break
            if best_y is not None:
                break
        if best_y is not None:
            placed.append({**it, "placed_y": best_y})
    return sorted(placed, key=lambda d: d["placed_y"])


def place_locked_x_arrows(
    raw: list[dict[str, Any]],
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    obstacles: list[tuple[float, float, float, float]],
) -> list[dict[str, Any]]:
    """Lock marker X strictly to exact minute candlestick center (dx=0), searching vertically only."""
    placed: list[dict[str, Any]] = []
    for m in sorted(raw, key=lambda d: -d.get("priority", 1)):
        pw, ph = float(m["w"]), float(m["h"])
        hit_w = float(m.get("hit_w", 14.0))
        cx = max(x_min + pw * 0.5 + 2.0, min(x_max - pw * 0.5 - 2.0, float(m["cx"])))
        anchor_y = float(m["anchor_y"])
        prefer_below = m.get("dir", "below") == "below"

        cand_bx = cx - pw * 0.5
        hit_bx = cx - hit_w * 0.5
        near_obs = [ob for ob in obstacles if ob[2] >= hit_bx - 0.5 and ob[0] <= hit_bx + hit_w + 0.5]
        gaps = (4.0, 9.0, 15.0, 22.0, 30.0, 40.0, 52.0)
        cands_y = (
            [(anchor_y + g, False) for g in gaps] + [(anchor_y - ph - g, True) for g in gaps]
            if prefer_below else
            [(anchor_y - ph - g, True) for g in gaps] + [(anchor_y + g, False) for g in gaps]
        )

        best: tuple[float, float] | None = None
        best_fb: tuple[float, float, float] | None = None
        for by, is_above in cands_y:
            if by < y_min + 2.0 or by + ph > y_max - 2.0:
                continue
            if any(
                not (cand_bx + pw + 2.0 < p["bx"] or cand_bx > p["bx"] + p["w"] + 2.0 or by + ph + 2.0 < p["by"] or by > p["by"] + p["h"] + 2.0)
                for p in placed
            ):
                continue
            ov = sum(_rect_overlap(hit_bx - 0.5, by - 0.5, hit_bx + hit_w + 0.5, by + ph + 0.5, *ob) for ob in near_obs)
            flipped = (prefer_below and is_above) or ((not prefer_below) and (not is_above))
            cost = abs((by + ph * 0.5) - anchor_y) + (40.0 if flipped else 0.0)
            if ov <= 0.01:
                if best is None or cost < best[0]:
                    best = (cost, by)
            elif best_fb is None or (ov, cost) < (best_fb[0], best_fb[1]):
                best_fb = (ov, cost, by)

        if best is not None:
            f_by = best[1]
        elif best_fb is not None:
            f_by = best_fb[2]
        else:
            f_by = max(y_min + 2.0, min(y_max - ph - 2.0, anchor_y + (5.0 if prefer_below else -ph - 5.0)))
        placed.append({**m, "cx": cx, "bx": cand_bx, "by": f_by})
    return placed


def place_inline_sweep_label(
    lbl: str,
    sx0: float,
    wick_x: float,
    sy: float,
    is_low: bool,
    plot_l: float,
    plot_r: float,
    top_m: float,
    bot_m: float,
    obstacles: list[tuple[float, float, float, float]],
) -> tuple[float, float, str]:
    w = max(30.0, len(lbl) * 5.8 + 4.0)
    h = 11.0
    by = min(bot_m - h - 1.0, sy + 2.5) if is_low else max(top_m + 1.0, sy - h - 2.5)
    cands = [
        (max(plot_l + 4.0, wick_x - 6.0 - w), "end"),
        (max(plot_l + 4.0, sx0), "start"),
        (min(plot_r - 64.0 - w, wick_x + 6.0), "start"),
    ]
    best = None
    for idx_c, (bx0, anc) in enumerate(cands):
        bx0 = max(plot_l + 4.0, min(plot_r - 64.0 - w, bx0))
        ax = (bx0 + w) if anc == "end" else bx0
        ov = sum(_rect_overlap(bx0 - 1.5, by - 1.0, bx0 + w + 1.5, by + h + 1.0, *ob) for ob in obstacles)
        score = (ov, abs((bx0 + w * 0.5) - wick_x) * 0.05 + idx_c * 0.8)
        if best is None or score < best[0]:
            best = (score, ax, by + 9.0, anc)
    assert best is not None
    return best[1], best[2], best[3]


# =============================================================================
# 4. Vector SVG Chart Renderers (Main 1m + PiP Loupe + Sub-Pane + 5m Ribbon + Minimap)
# =============================================================================

def render_trade_charts(tr: dict[str, Any]) -> tuple[str, str, str]:
    bars = tr["window_1m"]
    ov = tr["overlays"]
    W, H_MAIN, H_SUB, H_RIB = 804, 489, 144, 40
    plot_l, plot_r = 8.0, 722.0
    plot_w = plot_r - plot_l
    top_m, bot_m = 22.0, H_MAIN - 8.0
    ch = bot_m - top_m

    n = len(bars)
    idx_by_t = {b["t"]: i for i, b in enumerate(bars)}
    step_x = plot_w / max(n, 1)
    body_w = max(2.2, min(11.0, step_x * 0.68))

    def x_i(i: float) -> float:
        return plot_l + (i + 0.5) * step_x

    def find_i(t: str | None) -> int | None:
        if not t:
            return None
        if t in idx_by_t:
            return idx_by_t[t]
        tm = hm_to_min(t)
        return min(range(n), key=lambda k: abs(hm_to_min(bars[k]["t"]) - tm))

    entry_i = find_i(tr["opened_t"])
    exit_i = find_i(tr["closed_t"])
    assert entry_i is not None and exit_i is not None
    entry_x, exit_x = x_i(entry_i), x_i(exit_i)

    # Bounded price domain so distant targets never squash candlesticks
    raw_lo = min(b["l"] for b in bars)
    raw_hi = max(b["h"] for b in bars)
    mid_px = 0.5 * (raw_lo + raw_hi)
    near_band = max((raw_hi - raw_lo) * 1.4, mid_px * 0.015)

    def inc_px(px: Any, force: bool = False) -> None:
        nonlocal raw_lo, raw_hi
        if isinstance(px, (int, float)) and px > 0 and (force or abs(px - mid_px) <= near_band):
            raw_lo, raw_hi = min(raw_lo, float(px)), max(raw_hi, float(px))

    for px in (tr["entry_px"], tr["exit_px"], tr["sl_px"], tr["key_level"]):
        inc_px(px, force=True)
    for px in (tr["tp1_px"], tr["tgt_px"], ov.get("res_level"), ov.get("sup_level")):
        inc_px(px, force=False)
    if ov.get("sweep"):
        inc_px(ov["sweep"]["price"], force=True)

    pad = max((raw_hi - raw_lo) * 0.11, mid_px * 0.0012)
    lo, hi = raw_lo - pad, raw_hi + pad
    span = max(hi - lo, 0.01)

    def y_of(px: float) -> float:
        return top_m + (hi - px) / span * ch

    svg = [
        f'<svg width="{W}" height="{H_MAIN}" viewBox="0 0 {W} {H_MAIN}" xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H_MAIN}" fill="{PAL["bg"]}"/>',
        f'<defs><clipPath id="pc"><rect x="{plot_l}" y="{top_m - 6}" width="{plot_w}" height="{ch + 12}"/></clipPath></defs>',
        f'<rect x="{plot_r}" y="0" width="{W - plot_r}" height="{H_MAIN}" fill="{PAL["panel2"]}"/>',
        f'<line x1="{plot_r + 0.5}" y1="0" x2="{plot_r + 0.5}" y2="{H_MAIN}" stroke="{PAL["border"]}" stroke-width="1"/>',
    ]

    grid_ticks = []
    for gi in range(5):
        gy = round(top_m + ch * gi / 4.0, 1) + 0.5
        svg.append(f'<line x1="{plot_l}" y1="{gy}" x2="{plot_r}" y2="{gy}" stroke="{PAL["grid"]}" stroke-width="1"/>')
        grid_ticks.append((gy, hi - span * gi / 4.0))

    stride = max(1, round(74 / max(step_x, 1)))
    time_ticks: list[tuple[float, str]] = []
    for i in range(n):
        if i % stride == 0 or i == n - 1:
            if i == n - 1 and n > 4 and (n - 1) % stride < stride * 0.45:
                continue
            vx = round(x_i(i), 1) + 0.5
            svg.append(f'<line x1="{vx}" y1="{top_m - 4}" x2="{vx}" y2="{bot_m}" stroke="{PAL["grid"]}" stroke-width="1"/>')
            if vx <= plot_r - 28:
                time_ticks.append((vx, bars[i]["t"]))

    # Quiet top-left TradingView watermark title
    svg.append(
        f'<text x="{plot_l + 4:.1f}" y="14.0" fill="#848E9C" font-size="9.5" font-weight="600" '
        f'font-family="-apple-system,PingFang SC,SF Mono,sans-serif">{esc(tr["symbol"])} · 1m  '
        f'<tspan fill="#6E768A" font-family="SF Mono,monospace">{tr["opened_t"]}→{tr["closed_t"]}</tspan></text>'
    )

    svg.append('<g clip-path="url(#pc)">')
    axis_tags: list[dict[str, Any]] = []
    static_boxes: list[tuple[float, float, float, float]] = [(plot_l, 0.0, plot_l + 178.0, 22.0)]

    def add_hlevel(px: Any, col: str, dash: str, width: float, alpha: float, tag: str, fg: str = "#0B0E14", prio: int = 2) -> None:
        if not isinstance(px, (int, float)) or px < lo or px > hi:
            return
        ry = round(y_of(float(px)), 1) + 0.5
        da = f' stroke-dasharray="{dash}"' if dash else ""
        svg.append(f'<line x1="{plot_l}" y1="{ry}" x2="{plot_r}" y2="{ry}" stroke="{col}" stroke-width="{width}" stroke-opacity="{alpha}"{da}/>')
        if tag:
            axis_tags.append({"y": ry, "price": float(px), "label": tag, "bg": col, "fg": fg, "priority": prio})

    # 1. Value Area & POC & IBH/IBL
    va = ov.get("va")
    if va:
        val_p, vah_p, poc_p = va
        yt, yb = max(top_m, y_of(min(hi, vah_p))), min(bot_m, y_of(max(lo, val_p)))
        if yb > yt:
            svg.append(f'<rect x="{plot_l}" y="{yt:.1f}" width="{plot_w}" height="{yb - yt:.1f}" fill="{PAL["va_fill"]}"/>')
        add_hlevel(poc_p, PAL["poc"], "3,3", 1.0, 0.55, "POC", "#0B0E14", 2)
    ib = ov.get("ib")
    if ib:
        for lbl_ib, ibv in (("IBH", ib[0]), ("IBL", ib[1])):
            if lo <= ibv <= hi:
                ry = round(y_of(ibv), 1) + 0.5
                svg.append(f'<line x1="{plot_l}" y1="{ry}" x2="{plot_r}" y2="{ry}" stroke="#4A5164" stroke-width="0.9" stroke-dasharray="2,4"/>')
                svg.append(f'<text x="{plot_l + 4}" y="{ry - 3}" fill="#6E768A" font-size="8.8" font-family="SF Mono,monospace">{lbl_ib} {fmt_px(ibv)}</text>')
                static_boxes.append((plot_l + 2.0, ry - 13.0, plot_l + 72.0, ry + 1.0))

    # 2. Trigger Window Band (borderless quiet inline label)
    tw = ov.get("trigger_window")
    tw_idxs: list[int] = []
    if tw:
        i0, i1 = find_i(tw[0]), find_i(tw[1])
        if i0 is not None and i1 is not None:
            tw_idxs = list(range(i0, i1 + 1))
            rx0, rx1 = x_i(i0) - step_x * 0.5, x_i(i1) + step_x * 0.5
            svg.append(f'<rect x="{rx0:.1f}" y="{top_m}" width="{max(6, rx1 - rx0):.1f}" height="{ch}" fill="rgba(255,213,79,0.06)" stroke="rgba(255,213,79,0.25)" stroke-width="0.7" stroke-dasharray="3,3"/>')
            svg.append(f'<text x="{rx0 + 4:.1f}" y="{top_m + 10.5}" fill="#C9B05A" font-size="8.5" font-weight="600" font-family="SF Mono,monospace">{esc(tw[2])}</text>')
            static_boxes.append((rx0 + 2.0, top_m, rx0 + 78.0, top_m + 13.0))

    # 3. Consolidation Range Box (amber dashed, borderless inline text)
    rbox = ov.get("range_box")
    if rbox:
        ri0, ri1 = find_i(rbox["start_t"]), find_i(rbox["end_t"])
        if ri0 is not None and ri1 is not None:
            cx0, cx1 = x_i(ri0) - step_x * 0.45, x_i(ri1) + step_x * 0.45
            cy0, cy1 = max(top_m, y_of(rbox["high"])), min(bot_m, y_of(rbox["low"]))
            svg.append(f'<rect x="{cx0:.1f}" y="{cy0:.1f}" width="{cx1 - cx0:.1f}" height="{cy1 - cy0:.1f}" fill="rgba(255,183,77,0.08)" stroke="{PAL["amber"]}" stroke-width="1.2" stroke-dasharray="4,3" rx="2"/>')
            ty_r = (cy1 + 10.5) if (cy1 + 14 < bot_m) else max(top_m + 10.5, cy0 + 10.5)
            svg.append(f'<text x="{cx0 + 3:.1f}" y="{ty_r:.1f}" fill="{PAL["amber"]}" font-size="8.5" font-weight="600" font-family="SF Mono,monospace">{esc(rbox["label"])}</text>')
            static_boxes.append((cx0, cy0 - 2.0, cx1, cy1 + 13.0))

    # 4. Fixed Indigo-Slate Supply/Demand / Imbalance Zone Box (zero red/green clash!)
    zbox = ov.get("zone_box")
    if zbox:
        zi0, zi1 = find_i(zbox["start_t"]), find_i(zbox["end_t"])
        if zi0 is not None and zi1 is not None:
            zx0, zx1 = x_i(zi0) - step_x * 0.35, x_i(zi1) + step_x * 0.35
            zy0, zy1 = max(top_m, y_of(min(hi, zbox["high"]))), min(bot_m, y_of(max(lo, zbox["low"])))
            if zy1 > zy0:
                zw = max(18, zx1 - zx0)
                svg.append(f'<rect x="{zx0:.1f}" y="{zy0:.1f}" width="{zw:.1f}" height="{max(5, zy1 - zy0):.1f}" fill="{PAL["zone_fill"]}" stroke="{PAL["zone_edge"]}" stroke-width="1.0" stroke-opacity="0.82"/>')
                svg.append(f'<text x="{zx0 + zw - 3:.1f}" y="{min(bot_m - 3, zy0 + 9.5):.1f}" text-anchor="end" fill="{PAL["zone_txt"]}" font-size="8.5" font-weight="600" font-family="SF Mono,monospace">{esc(zbox["label"])}</text>')

    # 5. TradingView Position Risk/Reward Box
    box_x0, box_x1 = entry_x, max(entry_x + 28.0, exit_x)
    ye = y_of(tr["entry_px"])
    y_sl = max(top_m, min(bot_m, y_of(tr["sl_px"])))
    y_tgt = max(top_m, min(bot_m, y_of(tr["tgt_px"])))
    svg.append(f'<rect x="{box_x0:.1f}" y="{min(ye, y_tgt):.1f}" width="{box_x1 - box_x0:.1f}" height="{abs(y_tgt - ye):.1f}" fill="rgba(38,166,154,0.10)"/>')
    svg.append(f'<rect x="{box_x0:.1f}" y="{min(ye, y_sl):.1f}" width="{box_x1 - box_x0:.1f}" height="{abs(y_sl - ye):.1f}" fill="rgba(239,83,80,0.12)"/>')
    if tr["tp1_px"] and lo <= tr["tp1_px"] <= hi:
        ytp1 = round(y_of(tr["tp1_px"]), 1) + 0.5
        svg.append(f'<line x1="{box_x0:.1f}" y1="{ytp1}" x2="{box_x1:.1f}" y2="{ytp1}" stroke="{PAL["up"]}" stroke-width="1.0" stroke-dasharray="3,2.5" stroke-opacity="0.75"/>')
        axis_tags.append({"y": ytp1, "price": tr["tp1_px"], "label": "TP1", "bg": "#1B433F", "fg": PAL["up"], "priority": 2})

    # 6. Right-Edge Volume Profile Histogram (generic Market Profile replacement)
    vp = tr.get("vp_nodes") or []
    vis_vp = [nd for nd in vp if lo <= nd["price"] <= hi]
    max_vp = max((nd["vol"] for nd in vis_vp), default=0.0)
    if max_vp > 0:
        bh_vp = max(4.0, min(10.0, ch / max(len(vis_vp) * 1.4, 18.0)))
        for nd in vis_vp:
            ratio = nd["vol"] / max_vp
            if ratio < 0.08:
                continue
            bw_vp = max(4.0, 52.0 * ratio)
            ny = y_of(nd["price"]) - bh_vp * 0.5
            svg.append(f'<rect x="{plot_r - bw_vp:.1f}" y="{ny:.1f}" width="{bw_vp:.1f}" height="{bh_vp:.1f}" fill="{PAL["vp_pos"]}"/>')
            svg.append(f'<rect x="{plot_r - 2.2:.1f}" y="{ny:.1f}" width="2.2" height="{bh_vp:.1f}" fill="{PAL["vp_tip"]}"/>')

    # Horizontal key levels
    if ov.get("res_level") and abs(ov["res_level"] - tr["key_level"]) > 1e-3:
        add_hlevel(ov["res_level"], PAL["cyan"], "5,4", 1.0, 0.55, "RES", "#0B0E14", 3)
    add_hlevel(tr["key_level"], PAL["gold"], "6,3", 1.5, 0.9, tr["key_label"], "#0B0E14", 9)
    add_hlevel(tr["entry_px"], "#90CAF9", "2,3", 1.0, 0.55, "IN", "#0B0E14", 8)
    add_hlevel(tr["sl_px"], PAL["down"], "4,3", 1.15, 0.8, "SL", "#FFFFFF", 7)
    if lo <= tr["tgt_px"] <= hi:
        add_hlevel(tr["tgt_px"], PAL["up"], "4,3", 1.15, 0.75, "TGT", "#0B0E14", 5)

    # 7. Market Structure Break (MSB) Line
    msb = ov.get("msb")
    if msb and lo <= msb["price"] <= hi:
        mi0, mi1 = find_i(msb["start_t"]), find_i(msb["break_t"])
        if mi0 is not None and mi1 is not None:
            mx0, mx1, mdot = x_i(mi0), x_i(min(n - 1, mi1 + 2)), x_i(mi1)
            my = round(y_of(msb["price"]), 1) + 0.5
            svg.append(f'<line x1="{mx0:.1f}" y1="{my}" x2="{mx1:.1f}" y2="{my}" stroke="{PAL["msb"]}" stroke-width="1.8"/>')
            svg.append(f'<polygon points="{mdot:.1f},{my - 4} {mdot + 4:.1f},{my} {mdot:.1f},{my + 4} {mdot - 4:.1f},{my}" fill="{PAL["msb"]}" stroke="{PAL["bg"]}" stroke-width="0.9"/>')
            ly_m = max(top_m + 10, my - 4) if tr["side"] == "LONG" else min(bot_m - 3, my + 10.5)
            svg.append(f'<text x="{mx0:.1f}" y="{ly_m:.1f}" fill="{PAL["msb"]}" font-size="8.5" font-weight="600" font-family="SF Mono,monospace">{esc(msb["label"])}</text>')

    # 8. Liquidity Sweep Dashed Line (cut cleanly through wick)
    sw = ov.get("sweep")
    sw_info = None
    if sw and lo <= sw["price"] <= hi:
        si = find_i(sw["t"])
        if si is not None:
            sx0 = x_i(max(0, si - 9))
            sx1 = min(plot_r - 60.0, max(entry_x, x_i(min(n - 1, si + 2))))
            sy = round(y_of(sw["price"]), 1) + 0.5
            svg.append(f'<line x1="{sx0:.1f}" y1="{sy}" x2="{sx1:.1f}" y2="{sy}" stroke="{PAL["sweep"]}" stroke-width="1.2" stroke-dasharray="3,2.5" stroke-opacity="0.92"/>')
            sw_info = (sw, si, sx0, sy)

    # 9. VWAP Curve
    vw_pts = [f"{x_i(i):.1f},{y_of(b['vwap']):.1f}" for i, b in enumerate(bars) if lo <= b["vwap"] <= hi]
    if len(vw_pts) >= 2:
        svg.append(f'<polyline fill="none" stroke="{PAL["vwap"]}" stroke-width="1.5" points="{" ".join(vw_pts)}"/>')
    last_vw = bars[-1]["vwap"]
    if lo <= last_vw <= hi:
        axis_tags.append({"y": y_of(last_vw), "price": last_vw, "label": "VWAP", "bg": PAL["vwap"], "fg": "#0B0E14", "priority": 3})

    # 10. Trailing Stop Step-Line
    curve = tr["pnl_curve"]
    trail_pts: list[tuple[float, float]] = []
    has_trail = any(abs(pt["stop_px"] - tr["sl_px"]) > 1e-3 for pt in curve)
    if has_trail:
        for pt in curve:
            pi = find_i(pt["t"])
            if pi is None:
                continue
            px_x, px_y = x_i(pi), max(top_m, min(bot_m, y_of(pt["stop_px"])))
            if trail_pts and abs(px_y - trail_pts[-1][1]) > 0.3:
                trail_pts.append((px_x, trail_pts[-1][1]))
            trail_pts.append((px_x, px_y))
        if len(trail_pts) >= 2:
            svg.append(f'<polyline fill="none" stroke="{PAL["trail"]}" stroke-width="1.6" stroke-dasharray="4,2" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in trail_pts)}"/>')

    # 11. 1m Candlesticks
    candle_boxes: list[tuple[float, float, float, float]] = []
    for i, b in enumerate(bars):
        cx = round(x_i(i), 1)
        col = PAL["up"] if b["c"] >= b["o"] else PAL["down"]
        yh, yl, yo, yc = y_of(b["h"]), y_of(b["l"]), y_of(b["o"]), y_of(b["c"])
        svg.append(f'<line x1="{cx}" y1="{yh:.1f}" x2="{cx}" y2="{yl:.1f}" stroke="{col}" stroke-width="1"/>')
        svg.append(f'<rect x="{cx - body_w * 0.5:.1f}" y="{min(yo, yc):.1f}" width="{body_w:.1f}" height="{max(1.5, abs(yc - yo)):.1f}" fill="{col}"/>')
        candle_boxes.append((cx - body_w * 0.5 - 2.0, yh - 3.0, cx + body_w * 0.5 + 2.0, yl + 3.0))

    obstacles = list(candle_boxes) + static_boxes

    # 12. Locked-X Native Vector Stem Arrows (Buy=Green ↑, Sell=Red ↓)
    is_long = tr["side"] == "LONG"
    raw_markers = [{
        "arrow_dir": "up" if is_long else "down",
        "cx": x_i(entry_i),
        "anchor_y": y_of(bars[entry_i]["l"]) if is_long else y_of(bars[entry_i]["h"]),
        "dir": "below" if is_long else "above",
        "w": 18.0, "hit_w": 13.0, "h": 22.0, "priority": 9,
        "label": "IN", "color": PAL["up"] if is_long else PAL["down"],
    }]
    for pf in tr.get("partial_fills") or ():
        pi = find_i(pf["t"])
        if pi is not None:
            raw_markers.append({
                "arrow_dir": "down" if is_long else "up",
                "cx": x_i(pi),
                "anchor_y": y_of(bars[pi]["h"]) if is_long else y_of(bars[pi]["l"]),
                "dir": "above" if is_long else "below",
                "w": 22.0, "hit_w": 14.0, "h": 22.0, "priority": 7,
                "label": "TP1", "color": PAL["down"] if is_long else PAL["up"],
            })
    raw_markers.append({
        "arrow_dir": "down" if is_long else "up",
        "cx": x_i(exit_i),
        "anchor_y": y_of(bars[exit_i]["h"]) if is_long else y_of(bars[exit_i]["l"]),
        "dir": "above" if is_long else "below",
        "w": 22.0, "hit_w": 14.0, "h": 22.0, "priority": 10,
        "label": "OUT", "color": PAL["down"] if is_long else PAL["up"],
    })

    for pm in place_locked_x_arrows(raw_markers, plot_l, plot_r - 58, top_m, bot_m, obstacles):
        mx, by, mh, col, ad, lbl = pm["cx"], pm["by"], pm["h"], pm["color"], pm["arrow_dir"], pm["label"]
        if ad == "up":
            tip = by + 1.0
            svg.append(f'<line x1="{mx:.1f}" y1="{tip + 9.5:.1f}" x2="{mx:.1f}" y2="{tip:.1f}" stroke="{col}" stroke-width="1.5" stroke-linecap="round"/>')
            svg.append(f'<polyline points="{mx - 3.6:.1f},{tip + 4.0:.1f} {mx:.1f},{tip:.1f} {mx + 3.6:.1f},{tip + 4.0:.1f}" fill="none" stroke="{col}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>')
            svg.append(f'<text x="{mx:.1f}" y="{tip + 19.0:.1f}" text-anchor="middle" fill="{col}" font-size="8.6" font-weight="600" font-family="SF Mono,monospace">{lbl}</text>')
        else:
            tip = by + mh - 1.0
            svg.append(f'<line x1="{mx:.1f}" y1="{tip - 9.5:.1f}" x2="{mx:.1f}" y2="{tip:.1f}" stroke="{col}" stroke-width="1.5" stroke-linecap="round"/>')
            svg.append(f'<polyline points="{mx - 3.6:.1f},{tip - 4.0:.1f} {mx:.1f},{tip:.1f} {mx + 3.6:.1f},{tip - 4.0:.1f}" fill="none" stroke="{col}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>')
            svg.append(f'<text x="{mx:.1f}" y="{tip - 12.5:.1f}" text-anchor="middle" fill="{col}" font-size="8.6" font-weight="600" font-family="SF Mono,monospace">{lbl}</text>')
        obstacles.append((pm["bx"], pm["by"], pm["bx"] + pm["w"], pm["by"] + pm["h"]))

    # Wick-pinned Sweep Dot + Bare ⚡LABEL
    if sw_info is not None:
        sw_d, si, sx0, sy = sw_info
        sb = bars[si]
        wx = x_i(si)
        dy = max(y_of(sb["h"]), min(y_of(sb["l"]), sy))
        svg.append(f'<circle cx="{wx:.1f}" cy="{dy:.1f}" r="1.8" fill="{PAL["sweep"]}" stroke="{PAL["bg"]}" stroke-width="0.7"/>')
        slbl = f'⚡{sw_d["label"]}'
        tx, ty, tanc = place_inline_sweep_label(slbl, sx0, wx, sy, sw_d["side"] == "LOW", plot_l, plot_r, top_m, bot_m, obstacles)
        svg.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{tanc}" fill="{PAL["sweep"]}" font-size="8.5" font-weight="600" font-family="SF Mono,PingFang SC,monospace">{esc(slbl)}</text>')

    # 13. Seamless Corner PiP Entry Magnifier (zero diagonal tether line)
    z_start = max(0, entry_i - 9)
    z_end = min(n - 1, entry_i + 3)
    z_bars = bars[z_start : z_end + 1]
    if len(z_bars) >= 5:
        LW, LH = 216.0, 122.0
        corners = [
            (plot_l + 8.0, top_m + 6.0, 0.0),
            (plot_r - 64.0 - LW, bot_m - LH - 6.0, 1.0),
            (plot_l + 8.0, bot_m - LH - 6.0, 2.0),
            (plot_r - 64.0 - LW, top_m + 6.0, 3.0),
        ]
        lx0, ly0, _ = min(
            corners,
            key=lambda c: (sum(_rect_overlap(c[0] - 2, c[1] - 2, c[0] + LW + 2, c[1] + LH + 2, *ob) for ob in obstacles), c[2]),
        )
        svg.append(f'<rect x="{lx0:.1f}" y="{ly0:.1f}" width="{LW:.1f}" height="{LH:.1f}" rx="4" fill="#171B26" fill-opacity="0.95" stroke="{PAL["border"]}" stroke-width="1"/>')
        svg.append(f'<text x="{lx0 + 8:.1f}" y="{ly0 + 13:.1f}" fill="#848E9C" font-size="8.5" font-weight="600" font-family="PingFang SC,SF Mono,sans-serif">1m 入场特写 · {z_bars[0]["t"]}–{z_bars[-1]["t"]}</text>')

        lp_l, lp_r, lp_t, lp_b = lx0 + 6.0, lx0 + LW - 6.0, ly0 + 18.0, ly0 + LH - 6.0
        lp_w, lp_h = lp_r - lp_l, lp_b - lp_t
        zlo, zhi = min(b["l"] for b in z_bars), max(b["h"] for b in z_bars)
        zpad = max((zhi - zlo) * 0.14, 0.05)
        zlo, zhi = zlo - zpad, zhi + zpad
        zspan = max(zhi - zlo, 0.01)
        nz = len(z_bars)
        zsx = lp_w / nz
        zbw = max(4.0, min(10.5, zsx * 0.65))
        zx_i = lambda k: lp_l + (k + 0.5) * zsx
        zy_p = lambda p: lp_t + (zhi - p) / zspan * lp_h

        z_tw = [k - z_start for k in tw_idxs if z_start <= k <= z_end]
        if z_tw:
            zr0, zr1 = zx_i(min(z_tw)) - zsx * 0.48, zx_i(max(z_tw)) + zsx * 0.48
            svg.append(f'<rect x="{zr0:.1f}" y="{lp_t:.1f}" width="{max(6, zr1 - zr0):.1f}" height="{lp_h:.1f}" fill="rgba(255,213,79,0.09)" stroke="rgba(255,213,79,0.28)" stroke-width="0.7" stroke-dasharray="2,2"/>')

        loupe_top: list[str] = []
        if zbox:
            zi0 = find_i(zbox["start_t"])
            zf0 = max(0, (zi0 - z_start) if zi0 is not None else 0)
            fy0, fy1 = max(lp_t, zy_p(min(zhi, zbox["high"]))), min(lp_b, zy_p(max(zlo, zbox["low"])))
            if fy1 > fy0:
                fx0_z = zx_i(zf0) - zsx * 0.35
                svg.append(f'<rect x="{fx0_z:.1f}" y="{fy0:.1f}" width="{max(12, lp_r - fx0_z):.1f}" height="{max(5, fy1 - fy0):.1f}" fill="{PAL["zone_fill"]}" stroke="{PAL["zone_edge"]}" stroke-width="1"/>')
                loupe_top.append(f'<text x="{lp_r - 3:.1f}" y="{min(lp_b - 2, fy0 + 9):.1f}" text-anchor="end" fill="{PAL["zone_txt"]}" font-size="8" font-weight="600" font-family="SF Mono,monospace">{esc(zbox["label"])}</text>')

        if zlo <= tr["key_level"] <= zhi:
            wy = zy_p(tr["key_level"])
            svg.append(f'<line x1="{lp_l:.1f}" y1="{wy:.1f}" x2="{lp_r:.1f}" y2="{wy:.1f}" stroke="{PAL["gold"]}" stroke-width="1.2" stroke-dasharray="4,2"/>')
            loupe_top.append(f'<text x="{lp_l + 3:.1f}" y="{max(lp_t + 8.5, wy - 3):.1f}" fill="{PAL["gold"]}" font-size="7.8" font-weight="600" font-family="SF Mono,monospace">{esc(tr["key_label"])}</text>')

        if msb and zlo <= msb["price"] <= zhi:
            my_z = zy_p(msb["price"])
            mi0, mi1 = find_i(msb["start_t"]), find_i(msb["break_t"])
            c0 = zx_i(max(0, (mi0 or z_start) - z_start))
            c1 = zx_i(min(nz - 1, (mi1 or entry_i) - z_start + 1))
            svg.append(f'<line x1="{c0:.1f}" y1="{my_z:.1f}" x2="{c1:.1f}" y2="{my_z:.1f}" stroke="{PAL["msb"]}" stroke-width="1.6"/>')
            loupe_top.append(f'<text x="{c0:.1f}" y="{max(lp_t + 8.5, my_z - 3.5):.1f}" fill="{PAL["msb"]}" font-size="7.8" font-weight="600" font-family="SF Mono,monospace">{esc(msb["label"])}</text>')

        if sw_info is not None:
            sw_d, si, _, _ = sw_info
            if zlo <= sw_d["price"] <= zhi:
                sy_z = zy_p(sw_d["price"])
                svg.append(f'<line x1="{lp_l:.1f}" y1="{sy_z:.1f}" x2="{lp_r:.1f}" y2="{sy_z:.1f}" stroke="{PAL["sweep"]}" stroke-width="1.0" stroke-dasharray="2.5,2"/>')
                if z_start <= si <= z_end:
                    zwx = zx_i(si - z_start)
                    zb = z_bars[si - z_start]
                    loupe_top.append(f'<circle cx="{zwx:.1f}" cy="{max(zy_p(zb["h"]), min(zy_p(zb["l"]), sy_z)):.1f}" r="1.8" fill="{PAL["sweep"]}" stroke="#171B26" stroke-width="0.7"/>')
                    ltx, lanc = (zwx - 8.0, "end") if (zwx - lp_l > 58.0) else (min(lp_r - 4.0, zwx + 7.0), "start")
                    lty = min(lp_b - 2.0, sy_z + 9.5) if sw_d["side"] == "LOW" else max(lp_t + 8.5, sy_z - 3.0)
                    loupe_top.append(f'<text x="{ltx:.1f}" y="{lty:.1f}" text-anchor="{lanc}" fill="{PAL["sweep"]}" font-size="7.8" font-weight="600" font-family="SF Mono,monospace">⚡{esc(sw_d["label"])}</text>')

        z_vw = [f"{zx_i(k):.1f},{zy_p(bz['vwap']):.1f}" for k, bz in enumerate(z_bars) if zlo <= bz["vwap"] <= zhi]
        if len(z_vw) >= 2:
            svg.append(f'<polyline fill="none" stroke="{PAL["vwap"]}" stroke-width="1.2" points="{" ".join(z_vw)}"/>')

        for k, bz in enumerate(z_bars):
            cx_z = zx_i(k)
            col_z = PAL["up"] if bz["c"] >= bz["o"] else PAL["down"]
            svg.append(f'<line x1="{cx_z:.1f}" y1="{zy_p(bz["h"]):.1f}" x2="{cx_z:.1f}" y2="{zy_p(bz["l"]):.1f}" stroke="{col_z}" stroke-width="1.2"/>')
            svg.append(f'<rect x="{cx_z - zbw * 0.5:.1f}" y="{min(zy_p(bz["o"]), zy_p(bz["c"])):.1f}" width="{zbw:.1f}" height="{max(1.8, abs(zy_p(bz["c"]) - zy_p(bz["o"]))):.1f}" fill="{col_z}"/>')
        svg.extend(loupe_top)

        ze = entry_i - z_start
        if 0 <= ze < nz:
            zex = zx_i(ze)
            ec = PAL["up"] if is_long else PAL["down"]
            if is_long:
                ztip = min(lp_b - 9.0, zy_p(z_bars[ze]["l"]) + 3.0)
                svg.append(f'<line x1="{zex:.1f}" y1="{ztip + 7.5:.1f}" x2="{zex:.1f}" y2="{ztip:.1f}" stroke="{ec}" stroke-width="1.4" stroke-linecap="round"/>')
                svg.append(f'<polyline points="{zex - 3:.1f},{ztip + 3.2:.1f} {zex:.1f},{ztip:.1f} {zex + 3:.1f},{ztip + 3.2:.1f}" fill="none" stroke="{ec}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>')
            else:
                ztip = max(lp_t + 9.0, zy_p(z_bars[ze]["h"]) - 3.0)
                svg.append(f'<line x1="{zex:.1f}" y1="{ztip - 7.5:.1f}" x2="{zex:.1f}" y2="{ztip:.1f}" stroke="{ec}" stroke-width="1.4" stroke-linecap="round"/>')
                svg.append(f'<polyline points="{zex - 3:.1f},{ztip - 3.2:.1f} {zex:.1f},{ztip:.1f} {zex + 3:.1f},{ztip - 3.2:.1f}" fill="none" stroke="{ec}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>')

    svg.append('</g>')

    # Right-axis de-overlapped colored pills + non-colliding base ticks
    resolved = resolve_axis_pills(axis_tags, top_m + 8, bot_m - 8, min_gap=15.0)
    for gy, val in grid_ticks:
        if all(abs(gy - tg["placed_y"]) >= 13.0 for tg in resolved):
            svg.append(f'<text x="{plot_r + 6}" y="{gy + 3.5}" fill="{PAL["muted"]}" font-size="10" font-family="SF Mono,Menlo,monospace">{fmt_px(val)}</text>')
    for tg in resolved:
        py = tg["placed_y"]
        svg.append(f'<rect x="{plot_r + 2:.1f}" y="{py - 7:.1f}" width="{W - plot_r - 5:.1f}" height="14" rx="2.5" fill="{tg["bg"]}"/>')
        svg.append(f'<text x="{plot_r + 5:.1f}" y="{py + 3.3:.1f}" fill="{tg["fg"]}" font-size="8.8" font-weight="700" font-family="SF Mono,monospace">{esc(tg["label"])} {fmt_px(tg["price"])}</text>')
    svg.append('</svg>')

    # ================= SUB-PANE: Volume + Position ROI% Curve =================
    sub = [
        f'<svg width="{W}" height="{H_SUB}" viewBox="0 0 {W} {H_SUB}" xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H_SUB}" fill="{PAL["bg"]}"/>',
        f'<rect x="{plot_r}" y="0" width="{W - plot_r}" height="{H_SUB}" fill="{PAL["panel2"]}"/>',
        f'<line x1="0" y1="0.5" x2="{W}" y2="0.5" stroke="{PAL["border"]}" stroke-width="1"/>',
        f'<line x1="{plot_r + 0.5}" y1="0" x2="{plot_r + 0.5}" y2="{H_SUB}" stroke="{PAL["border"]}" stroke-width="1"/>',
    ]
    for vx, _ in time_ticks:
        sub.append(f'<line x1="{vx}" y1="0" x2="{vx}" y2="{H_SUB}" stroke="{PAL["grid"]}" stroke-width="1"/>')
    sub.append(f'<rect x="{entry_x:.1f}" y="2" width="{max(6, exit_x - entry_x):.1f}" height="{H_SUB - 4}" fill="rgba(41,98,255,0.06)"/>')

    max_v = max((b["v"] for b in bars), default=1) or 1
    for i, b in enumerate(bars):
        vh = max(2.0, b["v"] / max_v * (H_SUB - 18))
        col = "rgba(38,166,154,0.22)" if b["c"] >= b["o"] else "rgba(239,83,80,0.22)"
        sub.append(f'<rect x="{x_i(i) - body_w * 0.5:.1f}" y="{H_SUB - vh - 2:.1f}" width="{body_w:.1f}" height="{vh:.1f}" fill="{col}"/>')

    rois = [pt["roi_pct"] for pt in curve] + [0.0]
    trails = [pt["trail_roi_pct"] for pt in curve if pt["trail_roi_pct"] is not None]
    r_lo = min(-3.5, min(rois) - 1.2)
    r_hi = max(5.0, max(rois + trails) + 1.5)
    r_span = max(r_hi - r_lo, 4.0)
    sub_top, sub_bot = 10.0, H_SUB - 10.0
    y_roi = lambda rv: sub_top + (r_hi - rv) / r_span * (sub_bot - sub_top)

    drawn_sub_ys: list[float] = []
    for rv, rcol, rlbl in ((0.0, "#5D667A", "0%"), (5.0, "rgba(38,166,154,0.45)", "+5%"), (-3.0, "rgba(239,83,80,0.45)", "-3%")):
        if r_lo <= rv <= r_hi:
            ry = round(y_roi(rv), 1) + 0.5
            sub.append(f'<line x1="{plot_l}" y1="{ry}" x2="{plot_r}" y2="{ry}" stroke="{rcol}" stroke-width="1" stroke-dasharray="3,3"/>')
            sub.append(f'<text x="{plot_r + 6}" y="{ry + 3}" fill="{PAL["muted"]}" font-size="9.5" font-family="SF Mono,monospace">{rlbl}</text>')
            drawn_sub_ys.append(ry + 3.0)
    if all(abs((sub_top + 6.0) - dy) >= 12.0 for dy in drawn_sub_ys):
        sub.append(f'<text x="{plot_r + 6}" y="{sub_top + 6}" fill="{PAL["muted"]}" font-size="9.5" font-family="SF Mono,monospace">+{r_hi:.1f}%</text>')

    pts_xy = [(x_i(find_i(pt["t"]) or 0), y_roi(pt["roi_pct"]), pt["roi_pct"]) for pt in curve]
    if pts_xy:
        y0 = y_roi(0.0)
        poly = f"{pts_xy[0][0]:.1f},{y0:.1f} " + " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts_xy) + f" {pts_xy[-1][0]:.1f},{y0:.1f}"
        sub.append(f'<polygon points="{poly}" fill="{"rgba(38,166,154,0.14)" if tr["net_pnl_usd"] >= 0 else "rgba(239,83,80,0.14)"}"/>')
        for (x0, y_0, r0), (x1, y_1, r1) in zip(pts_xy, pts_xy[1:]):
            sub.append(f'<line x1="{x0:.1f}" y1="{y_0:.1f}" x2="{x1:.1f}" y2="{y_1:.1f}" stroke="{PAL["up"] if (r0 + r1) >= 0 else PAL["down"]}" stroke-width="1.8"/>')

        t_pts = [(x_i(find_i(pt["t"]) or 0), y_roi(pt["trail_roi_pct"])) for pt in curve if pt["trail_roi_pct"] is not None]
        if len(t_pts) >= 2:
            st = [t_pts[0]]
            for tx, ty in t_pts[1:]:
                if abs(ty - st[-1][1]) > 0.3:
                    st.append((tx, st[-1][1]))
                st.append((tx, ty))
            sub.append(f'<polyline fill="none" stroke="{PAL["trail"]}" stroke-width="1.3" stroke-dasharray="4,2" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in st)}"/>')

        mfe_p = max(curve, key=lambda p: p["roi_pct"])
        mae_p = min(curve, key=lambda p: p["roi_pct"])
        mx, my = x_i(find_i(mfe_p["t"]) or 0), y_roi(mfe_p["roi_pct"])
        nx, ny = x_i(find_i(mae_p["t"]) or 0), y_roi(mae_p["roi_pct"])
        sub.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="3.2" fill="{PAL["up"]}" stroke="{PAL["bg"]}" stroke-width="1"/>')
        sub.append(f'<text x="{min(plot_r - 78, mx + 5):.1f}" y="{max(12, my - 3):.1f}" fill="{PAL["up"]}" font-size="9" font-weight="700" font-family="SF Mono,monospace">MFE {fmt_pct(mfe_p["roi_pct"])}</text>')
        if mae_p["roi_pct"] < -0.2:
            sub.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="3.2" fill="{PAL["down"]}" stroke="{PAL["bg"]}" stroke-width="1"/>')
            sub.append(f'<text x="{min(plot_r - 78, nx + 5):.1f}" y="{min(H_SUB - 4, ny + 11):.1f}" fill="{PAL["down"]}" font-size="9" font-weight="700" font-family="SF Mono,monospace">MAE {fmt_pct(mae_p["roi_pct"])}</text>')

    sub.append(f'<text x="{plot_l + 4}" y="12" fill="{PAL["sub"]}" font-size="9.5" font-weight="600" font-family="PingFang SC,SF Mono,sans-serif">成交量 &amp; 持仓浮盈亏曲线 (%)</text>')
    sub.append('</svg>')

    # ================= 5M HIGHER-TF RHYTHM RIBBON + TIME AXIS =================
    rib = [
        f'<svg width="{W}" height="{H_RIB}" viewBox="0 0 {W} {H_RIB}" xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H_RIB}" fill="{PAL["panel2"]}"/>',
        f'<line x1="0" y1="0.5" x2="{W}" y2="0.5" stroke="{PAL["border"]}" stroke-width="1"/>',
        f'<line x1="{plot_r + 0.5}" y1="0" x2="{plot_r + 0.5}" y2="{H_RIB}" stroke="{PAL["border"]}" stroke-width="1"/>',
    ]
    w_start_m, w_end_m = hm_to_min(bars[0]["t"]), hm_to_min(bars[-1]["t"])
    entry_m = hm_to_min(tr["opened_t"])
    for b5 in tr["full_5m"]:
        s_m, e_m = hm_to_min(b5["t_start"]), hm_to_min(b5["t_end"])
        if e_m < w_start_m or s_m > w_end_m:
            continue
        i0 = find_i(b5["t_start"]) if s_m >= w_start_m else 0
        i1 = find_i(b5["t_end"]) if e_m <= w_end_m else (n - 1)
        x0 = plot_l if s_m < w_start_m else (x_i(i0 or 0) - step_x * 0.5)
        x1 = plot_r if e_m > w_end_m else (x_i(i1 or 0) + step_x * 0.5)
        if x1 <= x0 + 1:
            continue
        is_ent_5m = s_m <= entry_m <= e_m
        bcol = PAL["up"] if b5["c"] >= b5["o"] else PAL["down"]
        rib.append(f'<rect x="{x0 + 0.8:.1f}" y="3" width="{max(2, x1 - x0 - 1.6):.1f}" height="12" rx="2" fill="{bcol}" fill-opacity="{"0.78" if is_ent_5m else "0.42"}"/>')
        if is_ent_5m:
            rib.append(f'<rect x="{x0 + 0.8:.1f}" y="2.5" width="{max(2, x1 - x0 - 1.6):.1f}" height="13" rx="2" fill="none" stroke="{PAL["gold"]}" stroke-width="1.5"/>')

    rib.append(f'<text x="{plot_r + 6}" y="12.5" fill="{PAL["gold"]}" font-size="9" font-weight="700" font-family="SF Mono,PingFang SC,sans-serif">5m节奏</text>')
    for vx, lbl_t in time_ticks:
        anc = "start" if vx < 24.0 else "middle"
        tx = plot_l if vx < 24.0 else vx
        rib.append(f'<text x="{tx:.1f}" y="31" text-anchor="{anc}" fill="{PAL["sub"]}" font-size="9.5" font-family="SF Mono,monospace">{lbl_t}</text>')
    rib.append(f'<text x="{plot_r + 6}" y="31" fill="{PAL["muted"]}" font-size="9" font-family="SF Mono,monospace">时间轴</text>')
    rib.append('</svg>')

    return "\n".join(svg), "\n".join(sub), "\n".join(rib)


def render_minimap_svg(tr: dict[str, Any]) -> str:
    b5 = tr["full_5m"]
    W, H = 272, 114
    pl, pr, pt, pb = 6.0, W - 40.0, 8.0, H - 18.0
    pw, ph = pr - pl, pb - pt
    lo, hi = min(x["l"] for x in b5), max(x["h"] for x in b5)
    pad = max((hi - lo) * 0.08, 0.05)
    lo, hi = lo - pad, hi + pad
    span = max(hi - lo, 0.01)
    n = len(b5)
    sx = pw / max(n, 1)
    bw = max(1.4, min(4.0, sx * 0.65))
    x_i = lambda i: pl + (i + 0.5) * sx
    y_p = lambda p: pt + (hi - p) / span * ph
    find_5 = lambda hm: next((i for i, b in enumerate(b5) if b["t_end"] >= hm), n - 1)

    out = [
        f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H}" fill="{PAL["bg"]}" rx="3"/>',
        f'<line x1="{pr}" y1="0" x2="{pr}" y2="{H}" stroke="{PAL["border"]}" stroke-width="0.8"/>',
        f'<line x1="{pl}" y1="{pb}" x2="{pr}" y2="{pb}" stroke="{PAL["border"]}" stroke-width="0.8"/>',
    ]
    w1 = tr["window_1m"]
    zi0, zi1 = find_5(w1[0]["t"]), find_5(w1[-1]["t"])
    zx0, zx1 = max(pl, x_i(zi0) - sx * 0.5), min(pr, x_i(zi1) + sx * 0.5)
    out.append(f'<rect x="{zx0:.1f}" y="{pt - 2}" width="{max(6, zx1 - zx0):.1f}" height="{ph + 4}" fill="rgba(41,98,255,0.16)" stroke="{PAL["blue"]}" stroke-width="0.9" stroke-dasharray="2,2"/>')

    vw = " ".join(f"{x_i(i):.1f},{y_p(b['vwap']):.1f}" for i, b in enumerate(b5) if lo <= b["vwap"] <= hi)
    if vw:
        out.append(f'<polyline fill="none" stroke="{PAL["vwap"]}" stroke-width="1.1" points="{vw}"/>')
    for i, b in enumerate(b5):
        cx = x_i(i)
        col = PAL["up"] if b["c"] >= b["o"] else PAL["down"]
        out.append(f'<line x1="{cx:.1f}" y1="{y_p(b["h"]):.1f}" x2="{cx:.1f}" y2="{y_p(b["l"]):.1f}" stroke="{col}" stroke-width="0.8"/>')
        out.append(f'<rect x="{cx - bw * 0.5:.1f}" y="{min(y_p(b["o"]), y_p(b["c"])):.1f}" width="{bw:.1f}" height="{max(1.0, abs(y_p(b["c"]) - y_p(b["o"]))):.1f}" fill="{col}"/>')

    ei, xi = find_5(tr["opened_t"]), find_5(tr["closed_t"])
    out.append(f'<circle cx="{x_i(ei):.1f}" cy="{y_p(tr["entry_px"]):.1f}" r="3.2" fill="{PAL["msb"]}" stroke="{PAL["bg"]}" stroke-width="1"/>')
    out.append(f'<circle cx="{x_i(xi):.1f}" cy="{y_p(tr["exit_px"]):.1f}" r="3.2" fill="{PAL["up"] if tr["net_pnl_usd"] >= 0 else PAL["down"]}" stroke="{PAL["bg"]}" stroke-width="1"/>')
    out.append(f'<text x="{pr + 3}" y="{pt + 7}" fill="{PAL["muted"]}" font-size="8.5" font-family="SF Mono,monospace">{fmt_px(hi)}</text>')
    out.append(f'<text x="{pr + 3}" y="{pb - 2}" fill="{PAL["muted"]}" font-size="8.5" font-family="SF Mono,monospace">{fmt_px(lo)}</text>')
    for lbl, frac in (("09:30", 0.04), ("12:00", 0.38), ("14:00", 0.69), ("16:00", 0.95)):
        out.append(f'<text x="{pl + pw * frac:.1f}" y="{H - 4}" text-anchor="middle" fill="{PAL["muted"]}" font-size="8.5" font-family="SF Mono,monospace">{lbl}</text>')
    out.append('</svg>')
    return "\n".join(out)


# =============================================================================
# 5. HTML Page Templates (Cover / Equity & Calendar / Anatomy / TOC / Trade)
# =============================================================================

def _bucket_stats(arr: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(arr)
    w = sum(1 for t in arr if t["net_pnl_usd"] > 0)
    gp = sum(t["net_pnl_usd"] for t in arr if t["net_pnl_usd"] > 0)
    gl = abs(sum(t["net_pnl_usd"] for t in arr if t["net_pnl_usd"] < 0))
    return {
        "n": n, "wins": w, "losses": n - w,
        "wr_pct": round(100.0 * w / max(1, n), 1),
        "pf": round(gp / gl, 2) if gl > 1e-6 else 99.0,
        "net": round(sum(t["net_pnl_usd"] for t in arr), 2),
    }


def _build_review_strip(tr: dict[str, Any]) -> str:
    # Card 1: Post-exit 25m validation (computed from actual post-exit 1m candles)
    post = [b for b in tr["window_1m"] if b["t"] > tr["closed_t"]]
    ex = tr["exit_px"]
    is_long = tr["side"] == "LONG"
    fav = max((((b["h"] - ex) / ex * 100.0) if is_long else ((ex - b["l"]) / ex * 100.0) for b in post), default=0.0)
    adv = max((((ex - b["l"]) / ex * 100.0) if is_long else ((b["h"] - ex) / ex * 100.0) for b in post), default=0.0)
    fav, adv = max(0.0, fav), max(0.0, adv)
    if tr["net_pnl_usd"] >= 0:
        if adv >= 0.60 and adv >= fav * 1.3:
            verdict, vbg, vfg = "精准逃顶", "rgba(38,166,154,0.18)", PAL["up"]
        elif fav >= 0.80 and fav > adv * 1.5:
            verdict, vbg, vfg = "提前落袋", "rgba(255,183,77,0.18)", PAL["amber"]
        elif adv >= 0.30 and adv >= fav:
            verdict, vbg, vfg = "有效锁利", "rgba(38,166,154,0.15)", PAL["up"]
        else:
            verdict, vbg, vfg = "高位钝化", "rgba(132,142,156,0.16)", "#90CAF9"
    else:
        if fav >= 0.40 and fav > adv * 1.8:
            verdict, vbg, vfg = "止损后顺走", "rgba(255,183,77,0.18)", PAL["amber"]
        elif adv >= 0.35:
            verdict, vbg, vfg = "止损避险", "rgba(38,166,154,0.16)", PAL["up"]
        else:
            verdict, vbg, vfg = "动能停滞", "rgba(239,83,80,0.16)", PAL["down"]

    # Card 2: Execution Efficiency (Gross R vs Net R & friction)
    gr, nr = tr["gross_r"], tr["net_r"]
    drag = round(gr - nr, 2)
    ec_tag = f"摩擦 {drag:.2f}R"
    ec_bg = "rgba(0,188,212,0.16)" if drag <= 0.10 else "rgba(255,183,77,0.18)"
    ec_fg = PAL["cyan"] if drag <= 0.10 else PAL["amber"]
    ncol = PAL["up"] if nr >= 0 else PAL["down"]

    return (
        '<div class="review-strip">'
        f'<div class="rev-card"><div class="rev-hd"><span>离场后 25m 验证</span>'
        f'<span class="rev-badge" style="background:{vbg};color:{vfg}">{verdict}</span></div>'
        f'<div class="rev-val"><i class="c-up">顺向 +{fav:.2f}%</i> · <i class="c-dn">回撤 -{adv:.2f}%</i></div></div>'
        f'<div class="rev-card"><div class="rev-hd"><span>执行转化效率</span>'
        f'<span class="rev-badge" style="background:{ec_bg};color:{ec_fg}">{ec_tag}</span></div>'
        f'<div class="rev-val">理论 {gr:+.2f}R → <span style="color:{ncol}">净得 {nr:+.2f}R</span></div></div>'
        f'<div class="rev-card"><div class="rev-hd"><span>交易机理复盘</span>'
        f'<small style="color:#6E768A">微观结构 · 因果拆解</small></div>'
        f'<div class="rev-txt">{esc(tr["mechanism_text"])}</div></div>'
        '</div>'
    )


def render_trade_page(tr: dict[str, Any], disp_idx: int, total_n: int, grp_idx: int, grp_n: int) -> str:
    main_svg, sub_svg, rib_svg = render_trade_charts(tr)
    mini_svg = render_minimap_svg(tr)
    is_win = tr["net_pnl_usd"] >= 0
    is_long = tr["side"] == "LONG"
    setup_title, _ = SETUP_META[tr["setup_key"]]

    b5 = tr["full_5m"]
    d_open = b5[0]["o"]
    d_rng = (max(x["h"] for x in b5) - min(x["l"] for x in b5)) / max(d_open, 1e-6) * 100.0

    mid_events: list[tuple[str, int, str]] = []
    for pf in tr.get("partial_fills") or ():
        mid_events.append((pf["t"], 1, f'<div class="tl-row"><span class="tl-t">{pf["t"]}</span><span class="tl-dot" style="background:{PAL["amber"]}"></span><span>{esc(pf["label"])}</span></div>'))
    if tr.get("trail_event"):
        te = tr["trail_event"]
        mid_events.append((te["t"], 0, f'<div class="tl-row"><span class="tl-t">{te["t"]}</span><span class="tl-dot" style="background:{PAL["trail"]}"></span><span>{esc(te["label"])}</span></div>'))
    mid_events.append((tr["mfe_t"], 2, f'<div class="tl-row"><span class="tl-t">{tr["mfe_t"]}</span><span class="tl-dot" style="background:{PAL["up"]}"></span><span>持仓峰值 MFE {fmt_pct(tr["mfe_pct"])}</span></div>'))
    mid_events.sort(key=lambda x: (x[0], x[1]))

    ev_rows = [
        f'<div class="tl-row"><span class="tl-t">{tr["opened_t"]}</span><span class="tl-dot" style="background:{PAL["msb"]}"></span><span>{"买入" if is_long else "卖出"}入场 @ ${tr["entry_px"]:.2f}</span></div>'
    ] + [row for _, _, row in mid_events[:3]] + [
        f'<div class="tl-row"><span class="tl-t">{tr["closed_t"]}</span><span class="tl-dot" style="background:{PAL["up"] if is_win else PAL["down"]}"></span><span>{esc(tr["exit_reason"])} @ ${tr["exit_px"]:.2f}（{fmt_usd(tr["net_pnl_usd"])}）</span></div>'
    ]

    pills = "".join(f'<span class="sig-pill {cls}">{esc(txt)}</span>' for txt, cls in tr["confluences"])
    gates = "".join(f'<span class="gate-ok">✓ {esc(g)}</span>' for g in tr["gates"])
    cap_txt = f'{tr["capture_pct"]:.0f}%' if tr.get("capture_pct") is not None else "--"

    return f'''
<div class="page" id="trade-{disp_idx:02d}">
  <div class="topbar">
    <div class="tb-left">
      <span class="idx-pill">#{disp_idx:02d}/{total_n}</span>
      <span class="topo-pill">{esc(setup_title)} <small>({grp_idx}/{grp_n})</small></span>
      <span class="date-pill">{tr["day"]} · {esc(tr["regime_label"])}</span>
      <span class="sym-title">{esc(tr["symbol"])}</span>
      <span class="badge {"badge-call" if is_long else "badge-put"}">{"LONG" if is_long else "SHORT"}</span>
      <span class="badge {"badge-gold" if tr["grade"] == "A级" else "badge-blue"}">{esc(tr["grade"])}</span>
    </div>
    <div class="tb-mid"><span>{esc(tr["instrument_label"])}</span></div>
    <div class="tb-right">
      <span class="pnl-main {"pnl-win" if is_win else "pnl-loss"}">{fmt_usd(tr["net_pnl_usd"])}</span>
      <span class="pnl-sub {"pnl-win" if is_win else "pnl-loss"}">{fmt_pct(tr["roi_pct"])} · {tr["net_r"]:+.1f}R</span>
      <span class="exit-pill">{esc(tr["exit_reason"])}</span>
      <a class="toc-back" href="#toc-p1">目录</a>
    </div>
  </div>

  <div class="body-grid">
    <div class="col-left">
      <div class="chart-wrap">
        {main_svg}
        {sub_svg}
        {rib_svg}
      </div>
      {_build_review_strip(tr)}
    </div>

    <div class="col-right">
      <div class="card">
        <div class="card-hd">
          <span>全天 RTH 5m 宏观走势</span>
          <small>开盘 {fmt_px(d_open)} · 波幅 {d_rng:.2f}%</small>
        </div>
        <div class="mini-wrap">{mini_svg}</div>
      </div>

      <div class="card">
        <div class="card-hd">
          <span>执行与结果</span>
          <small>持仓 {tr["hold_min"]}m</small>
        </div>
        <div class="exec-grid">
          <div><span>入场→离场 (滑点)</span><b>${tr["entry_px"]:.2f} → ${tr["exit_px"]:.2f} ({tr["spread_bps"]:.1f}bp)</b></div>
          <div><span>占用保证金 / 净盈亏</span><b>${tr["capital_usd"]:,.0f} / <i class="{"c-up" if is_win else "c-dn"}">{fmt_usd(tr["net_pnl_usd"])}</i></b></div>
          <div><span>MFE / MAE (捕获率)</span><b><i class="c-up">{fmt_pct(tr["mfe_pct"])}</i> / <i class="c-dn">{fmt_pct(tr["mae_pct"])}</i> ({cap_txt})</b></div>
          <div><span>止损 / 目标 (R:R)</span><b>{fmt_px(tr["sl_px"])} / {fmt_px(tr["tgt_px"])} ({tr["rr_ratio"]})</b></div>
        </div>
        <div class="tl-box">{"".join(ev_rows[:5])}</div>
      </div>

      <div class="card card-logic">
        <div class="card-hd">
          <span>入场逻辑</span>
          <small>{esc(tr["context_tag"])}</small>
        </div>
        <div class="logic-trigger">
          <span class="lt-k">核心触发</span>
          <span class="lt-v">{esc(tr["trigger_desc"])}</span>
        </div>
        <div class="logic-sec">
          <div class="ls-title">命中共振</div>
          <div class="sig-pills">{pills}</div>
        </div>
        <div class="logic-kv">
          <div><span>关键结构位</span><b>{esc(tr["ref_levels_str"])}</b></div>
          <div><span>盘面阶段</span><b>{esc(tr["phase_str"])}</b></div>
        </div>
        <div class="gate-bar">{gates}</div>
      </div>
    </div>
  </div>
</div>
'''


def render_cover_page(doc: dict[str, Any], trades: list[dict[str, Any]], groups: list[dict[str, Any]]) -> str:
    st_all = _bucket_stats(trades)
    daily = doc["daily"]
    w_days = sum(1 for d in daily if d["pnl"] > 0)
    l_days = sum(1 for d in daily if d["pnl"] < 0)
    worst_d = min((d["pnl"] for d in daily), default=0.0)
    eq = pk = dd = 0.0
    rets = []
    for d in daily:
        eq += d["pnl"]
        pk = max(pk, eq)
        dd = max(dd, pk - eq)
        rets.append(d["pnl"])
    mean_r = sum(rets) / max(len(rets), 1)
    var_r = sum((r - mean_r) ** 2 for r in rets) / max(len(rets) - 1, 1)
    sr = round((mean_r / max(math.sqrt(var_r), 1e-6)) * math.sqrt(252), 2)

    longs = _bucket_stats([t for t in trades if t["side"] == "LONG"])
    shorts = _bucket_stats([t for t in trades if t["side"] == "SHORT"])
    grade_a = _bucket_stats([t for t in trades if t["grade"] == "A级"])
    grade_b = _bucket_stats([t for t in trades if t["grade"] == "B级"])
    am_t = _bucket_stats([t for t in trades if hm_to_min(t["opened_t"]) < 12 * 60])
    pm_t = _bucket_stats([t for t in trades if hm_to_min(t["opened_t"]) >= 12 * 60])

    def _sym_card(title: str, a_l: str, a: dict[str, Any], b_l: str, b: dict[str, Any], ca: str, cb: str) -> str:
        tot = max(abs(a["net"]) + abs(b["net"]), 1.0)
        wa = round(max(8.0, min(92.0, abs(a["net"]) / tot * 100.0)), 1)
        return f'''
        <div class="sym-card">
          <div class="card-hd"><span>{title}</span><small>{st_all["n"]}笔拆解</small></div>
          <div class="sym-bar"><div style="width:{wa}%;background:{ca}"></div><div style="width:{100 - wa:.1f}%;background:{cb}"></div></div>
          <div class="sym-kv"><span><b style="color:{ca}">{a_l}</b> {a["n"]}笔 · {a["wr_pct"]}%</span><b>{fmt_usd(a["net"])}</b></div>
          <div class="sym-kv"><span><b style="color:{cb}">{b_l}</b> {b["n"]}笔 · {b["wr_pct"]}%</span><b>{fmt_usd(b["net"])}</b></div>
        </div>'''

    nav_pills = "".join(
        f'''<a class="nav-pill" href="#trade-{g["demo_trade_idx"]:02d}">
              <div class="nav-pill-top"><span>{esc(g["title"])}</span><span>样张 P.{g["demo_page"]:02d}</span></div>
              <div class="nav-pill-sub">{g["n"]}笔 · 胜率 {g["wr_pct"]}% · PF {g["pf"]} · {fmt_usd(g["net"])}</div>
            </a>'''
        for g in groups
    )

    return f'''
<div class="page fm-page" id="cover">
  <div class="fm-hd">
    <div>
      <div class="fm-title">{esc(doc["title"])}</div>
      <div class="fm-sub">{esc(doc["subtitle"])}</div>
    </div>
    <span class="fm-pg">P.01 · 全景总览</span>
  </div>

  <div class="kpi-grid">
    <div class="kpi-card"><div class="kpi-lbl">组合总净收益</div><div class="kpi-val c-up">{fmt_usd(st_all["net"])}</div><div class="kpi-sub">共 {st_all["n"]} 笔模拟交易</div></div>
    <div class="kpi-card"><div class="kpi-lbl">胜率 (WR)</div><div class="kpi-val">{st_all["wr_pct"]}%</div><div class="kpi-sub">{st_all["wins"]} 赢 / {st_all["losses"]} 亏</div></div>
    <div class="kpi-card"><div class="kpi-lbl">盈利因子 (PF)</div><div class="kpi-val" style="color:{PAL["cyan"]}">{st_all["pf"]}</div><div class="kpi-sub">盈亏比结构健康</div></div>
    <div class="kpi-card"><div class="kpi-lbl">年化夏普 (SR)</div><div class="kpi-val" style="color:{PAL["gold"]}">{sr:.2f}</div><div class="kpi-sub">基于日收盘收益估算</div></div>
    <div class="kpi-card"><div class="kpi-lbl">日收盘最大回撤</div><div class="kpi-val c-dn">-${dd:,.2f}</div><div class="kpi-sub">最差单日 {fmt_usd(worst_d)}</div></div>
    <div class="kpi-card"><div class="kpi-lbl">活跃交易日</div><div class="kpi-val">{w_days + l_days}/{len(daily)}天</div><div class="kpi-sub">{w_days} 赢日 / {l_days} 亏日</div></div>
  </div>

  <div class="sym-grid">
    {_sym_card("多空方向拆解", "做多 Long", longs, "做空 Short", shorts, PAL["up"], PAL["down"])}
    {_sym_card("时段收益贡献", "早盘时段", am_t, "午后时段", pm_t, PAL["cyan"], PAL["amber"])}
    {_sym_card("信号质量分级", "A级共振", grade_a, "B级常规", grade_b, PAL["gold"], "#82B1FF")}
  </div>

  <div class="cover-bot">
    <div class="card">
      <div class="card-hd"><span>复盘手册结构与全图统一色标</span><small>零冗余 · 通用模版</small></div>
      <div class="guide-list">
        <div class="guide-item"><b>1. 模版定位：</b>适用于任意股票、期货、加密货币或期权策略的逐笔视觉复盘；所有策略因子均可按需替换为自身体系（如均线、支撑阻力、订单流、波动率通道）。</div>
        <div class="guide-item"><b>2. 统一色标解码：</b>金色虚线 <b>KEY</b> 为核心触发位、右缘青柱为成交量剖面、蓝影为 <b>VA</b> 价值区、橙线 <b>VWAP</b>、电青线 <b>MSB</b> 结构转折、固定蓝紫灰框 <b>ZONE</b> 为供需/失衡区（不与红绿 K 线撞色）、黄虚线 <b>⚡Sweep</b> 钉在针尖、琥珀框 <b>RANGE</b> 为盘整箱、粉阶梯线为移动止损；<b>绿↑/红↓</b> 严格对准分钟 K 标示买卖。</div>
        <div class="guide-item"><b>3. 零重复增量复盘：</b>每页底部三格绝不复述图表已有数字，专放「离场后走势验证」「执行转化效率」「交易机理复盘」三类新增洞察。</div>
        <div class="guide-item"><b>4. 本 Demo 说明：</b>前 4 页展示完整 18 笔合成组合的全局概览、净值日历、结构解剖与目录；第 5–7 页展开 3 笔代表性交易（盈利做多 / 盈利做空 / 亏损止损）的完整逐笔详图。</div>
      </div>
    </div>

    <div class="card">
      <div class="card-hd"><span>三大策略分组与样张直达</span><small>点击跳转至逐笔详图</small></div>
      <div class="nav-grid-demo">{nav_pills}</div>
    </div>
  </div>
</div>
'''


def render_equity_calendar_page(doc: dict[str, Any]) -> str:
    daily = doc["daily"]
    W, H = 1070, 308
    pl, pr, pt, pb = 54.0, W - 18.0, 18.0, 212.0
    dd_top, dd_bot = 226.0, H - 22.0
    pw, ph = pr - pl, pb - pt

    eq_pts, dd_pts = [], []
    cur = pk = 0.0
    for d in daily:
        cur += d["pnl"]
        pk = max(pk, cur)
        eq_pts.append(cur)
        dd_pts.append(-(pk - cur))

    n_d = len(daily)
    sx = pw / max(n_d - 1, 1)
    y_max = max(max(eq_pts) * 1.10, 1000.0)
    y_min = min(0.0, min(eq_pts) - 400.0)
    yspan = max(y_max - y_min, 100.0)
    dd_min = min(min(dd_pts) * 1.25, -400.0)
    x_d = lambda i: pl + i * sx
    y_eq = lambda v: pt + (y_max - v) / yspan * ph
    y_dd = lambda v: dd_top + (0.0 - v) / abs(dd_min) * (dd_bot - dd_top)

    svg = [f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg"><rect width="{W}" height="{H}" fill="{PAL["bg"]}" rx="4"/>']
    for k in range(5):
        v = y_min + yspan * k / 4.0
        yy = y_eq(v)
        svg.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{pr}" y2="{yy:.1f}" stroke="{PAL["grid"]}" stroke-width="1"/>')
        svg.append(f'<text x="{pl - 6}" y="{yy + 3.5:.1f}" text-anchor="end" fill="{PAL["sub"]}" font-size="9.5" font-family="SF Mono,monospace">${v/1000:.1f}k</text>')

    max_abs = max((abs(d["pnl"]) for d in daily), default=1.0) or 1.0
    base_y = y_eq(0.0)
    for i, d in enumerate(daily):
        if abs(d["pnl"]) < 1e-3:
            continue
        bh = max(2.0, abs(d["pnl"]) / max_abs * 48.0)
        by = (base_y - bh) if d["pnl"] > 0 else base_y
        svg.append(f'<rect x="{x_d(i) - 4:.1f}" y="{by:.1f}" width="8" height="{bh:.1f}" fill="{"rgba(38,166,154,0.45)" if d["pnl"] > 0 else "rgba(239,83,80,0.65)"}"/>')

    pts_s = " ".join(f"{x_d(i):.1f},{y_eq(v):.1f}" for i, v in enumerate(eq_pts))
    svg.append(f'<polygon points="{x_d(0):.1f},{base_y:.1f} {pts_s} {x_d(n_d - 1):.1f},{base_y:.1f}" fill="rgba(38,166,154,0.14)"/>')
    svg.append(f'<polyline fill="none" stroke="{PAL["up"]}" stroke-width="2.2" points="{pts_s}"/>')
    svg.append(f'<circle cx="{x_d(n_d - 1):.1f}" cy="{y_eq(eq_pts[-1]):.1f}" r="4" fill="{PAL["up"]}" stroke="#FFFFFF" stroke-width="1.2"/>')
    svg.append(f'<text x="{x_d(n_d - 1) - 4:.1f}" y="{y_eq(eq_pts[-1]) + 16:.1f}" text-anchor="end" fill="{PAL["up"]}" font-size="10.5" font-weight="800" font-family="SF Mono,monospace">{fmt_usd(eq_pts[-1])}</text>')

    svg.append(f'<line x1="{pl}" y1="{dd_top}" x2="{pr}" y2="{dd_top}" stroke="{PAL["border"]}" stroke-width="1"/>')
    dd_s = " ".join(f"{x_d(i):.1f},{y_dd(v):.1f}" for i, v in enumerate(dd_pts))
    svg.append(f'<polygon points="{x_d(0):.1f},{dd_top:.1f} {dd_s} {x_d(n_d - 1):.1f},{dd_top:.1f}" fill="rgba(239,83,80,0.28)"/>')
    svg.append(f'<polyline fill="none" stroke="{PAL["down"]}" stroke-width="1.4" points="{dd_s}"/>')
    svg.append(f'<text x="{pl - 6}" y="{dd_top + 10}" text-anchor="end" fill="{PAL["down"]}" font-size="9" font-family="SF Mono,monospace">EOD回撤</text>')
    svg.append(f'<text x="{pl - 6}" y="{dd_bot}" text-anchor="end" fill="{PAL["muted"]}" font-size="9" font-family="SF Mono,monospace">-${abs(min(dd_pts)):.0f}</text>')
    for i in range(0, n_d, 8):
        svg.append(f'<text x="{x_d(i):.1f}" y="{H - 5}" text-anchor="middle" fill="{PAL["sub"]}" font-size="9" font-family="SF Mono,monospace">{daily[i]["day"][5:]}</text>')
    svg.append('</svg>')

    dmap = {d["day"]: d for d in daily}
    months_html = []
    for mo, m_title in ((1, "2026年 1月"), (2, "2026年 2月"), (3, "2026年 3月")):
        mdays = [d for d in daily if d["day"].startswith(f"2026-{mo:02d}")]
        mnet = sum(d["pnl"] for d in mdays)
        mw, ml = sum(1 for d in mdays if d["pnl"] > 0), sum(1 for d in mdays if d["pnl"] < 0)
        cells = []
        for wk in calendar.monthcalendar(2026, mo):
            for wd in range(5):
                dn = wk[wd]
                if dn == 0:
                    cells.append('<div class="cal-cell blank"></div>')
                    continue
                rec = dmap.get(f"2026-{mo:02d}-{dn:02d}")
                if rec is None:
                    cells.append(f'<div class="cal-cell"><span class="cal-d">{dn}</span><span class="cal-n">休市</span></div>')
                elif rec["n"] == 0:
                    cells.append(f'<div class="cal-cell"><span class="cal-d">{dn}</span><span class="cal-n" style="color:{PAL["muted"]}">0笔</span></div>')
                else:
                    cls = "win" if rec["pnl"] >= 0 else "loss"
                    pc = PAL["up"] if rec["pnl"] >= 0 else PAL["down"]
                    ps = f"{'+' if rec['pnl'] >= 0 else '-'}${abs(rec['pnl']):,.0f}"
                    cells.append(f'<div class="cal-cell {cls}"><span class="cal-d">{dn}</span><div><div class="cal-p" style="color:{pc}">{ps}</div><div class="cal-n">{rec["n"]}笔</div></div></div>')
        months_html.append(
            f'<div class="cal-month"><div class="cal-mhd"><span>{m_title}</span>'
            f'<small style="color:{PAL["up"] if mnet >= 0 else PAL["down"]}">{fmt_usd(mnet)} ({mw}W/{ml}L)</small></div>'
            f'<div class="cal-wk"><span>周一</span><span>周二</span><span>周三</span><span>周四</span><span>周五</span></div>'
            f'<div class="cal-cells">{"".join(cells)}</div></div>'
        )

    w_d = sum(1 for d in daily if d["pnl"] > 0)
    act_d = sum(1 for d in daily if d["n"] > 0)
    return f'''
<div class="page fm-page" id="equity-cal">
  <div class="fm-hd">
    <div>
      <div class="fm-title">资金净值曲线与三月逐日盈亏日历（模拟演示组合）</div>
      <div class="fm-sub">累计净收益 {fmt_usd(eq_pts[-1])} · 日收盘最大回撤 -${abs(min(dd_pts)):,.2f} · 活跃 {act_d} 天中 {w_d} 天收盈（日胜率 {w_d / max(act_d, 1) * 100:.1f}%）</div>
    </div>
    <span class="fm-pg">P.02 · 净值与日历</span>
  </div>
  <div class="card" style="padding:8px 10px;"><div class="mini-wrap">{"".join(svg)}</div></div>
  <div class="cal-grid">{"".join(months_html)}</div>
</div>
'''


def render_anatomy_page(trades: list[dict[str, Any]], groups: list[dict[str, Any]]) -> str:
    W1, H1 = 510, 240
    max_g = max((abs(g["net"]) for g in groups), default=1.0) or 1.0
    sub_svg = [f'<svg width="{W1}" height="{H1}" viewBox="0 0 {W1} {H1}" xmlns="http://www.w3.org/2000/svg">']
    rh = min(52.0, H1 / max(len(groups), 1))
    for i, g in enumerate(groups):
        y = 18 + i * rh
        bw = max(8.0, abs(g["net"]) / max_g * 175.0)
        sub_svg.append(f'<text x="2" y="{y + 13:.1f}" fill="{PAL["text"]}" font-size="11" font-weight="600" font-family="PingFang SC,sans-serif">{esc(g["title"])}</text>')
        sub_svg.append(f'<text x="155" y="{y + 13:.1f}" fill="{PAL["sub"]}" font-size="9.8" font-family="SF Mono,monospace">{g["n"]:2d}笔 {g["wr_pct"]:4.1f}% PF{g["pf"]:.1f}</text>')
        sub_svg.append(f'<rect x="266" y="{y + 2:.1f}" width="{bw:.1f}" height="15" rx="2.5" fill="{PAL["up"]}" fill-opacity="0.82"/>')
        sub_svg.append(f'<text x="{266 + bw + 6:.1f}" y="{y + 13:.1f}" fill="{PAL["up"]}" font-size="10.5" font-weight="700" font-family="SF Mono,monospace">{fmt_usd(g["net"])}</text>')
    sub_svg.append('</svg>')

    by_ex: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in trades:
        by_ex[t["exit_reason"]].append(t)
    ex_rows = sorted([(k, _bucket_stats(v)) for k, v in by_ex.items()], key=lambda x: -x[1]["net"])
    max_ex = max((abs(x[1]["net"]) for x in ex_rows), default=1.0) or 1.0
    ex_svg = [f'<svg width="{W1}" height="{H1}" viewBox="0 0 {W1} {H1}" xmlns="http://www.w3.org/2000/svg">']
    erh = min(40.0, H1 / max(len(ex_rows), 1))
    xz = 320.0
    for i, (lbl, st) in enumerate(ex_rows):
        y = 12 + i * erh
        bw = max(6.0, abs(st["net"]) / max_ex * 115.0)
        is_p = st["net"] >= 0
        col = PAL["up"] if is_p else PAL["down"]
        ex_svg.append(f'<text x="2" y="{y + 13:.1f}" fill="{PAL["text"]}" font-size="10.8" font-weight="600" font-family="PingFang SC,sans-serif">{esc(lbl)}</text>')
        ex_svg.append(f'<text x="108" y="{y + 13:.1f}" fill="{PAL["sub"]}" font-size="9.5" font-family="SF Mono,monospace">{st["n"]:2d}笔 ({st["wins"]}W/{st["losses"]}L)</text>')
        ex_svg.append(f'<rect x="{(xz if is_p else xz - bw):.1f}" y="{y + 3:.1f}" width="{bw:.1f}" height="14" rx="2.5" fill="{col}" fill-opacity="0.82"/>')
        ex_svg.append(f'<text x="{(xz + bw + 5 if is_p else xz + 5):.1f}" y="{y + 13:.1f}" fill="{col}" font-size="10" font-weight="700" font-family="SF Mono,monospace">{fmt_usd(st["net"])}</text>')
    ex_svg.append(f'<line x1="{xz}" y1="0" x2="{xz}" y2="{H1}" stroke="{PAL["border"]}" stroke-width="1"/>')
    ex_svg.append('</svg>')

    # MFE vs Realized ROI% scatter
    W3, H3 = 510, 298
    spl, spr, spt, spb = 42.0, W3 - 14.0, 14.0, H3 - 24.0
    max_mfe = max((t["mfe_pct"] for t in trades), default=8.0) * 1.15
    min_roi = min(-3.5, min(t["roi_pct"] for t in trades) - 1.0)
    max_roi = max(max_mfe, max(t["roi_pct"] for t in trades) + 1.0)
    sx_m = lambda v: spl + max(0.0, v) / max(max_mfe, 1.0) * (spr - spl)
    sy_r = lambda v: spt + (max_roi - v) / max(max_roi - min_roi, 1.0) * (spb - spt)

    sc_svg = [f'<svg width="{W3}" height="{H3}" viewBox="0 0 {W3} {H3}" xmlns="http://www.w3.org/2000/svg">']
    for rv in (-3.0, 0.0, 3.0, 6.0, 9.0):
        if min_roi <= rv <= max_roi:
            yy = sy_r(rv)
            sc_svg.append(f'<line x1="{spl}" y1="{yy:.1f}" x2="{spr}" y2="{yy:.1f}" stroke="{PAL["grid"]}" stroke-width="1"/>')
            sc_svg.append(f'<text x="{spl - 5}" y="{yy + 3:.1f}" text-anchor="end" fill="{PAL["muted"]}" font-size="9" font-family="SF Mono,monospace">{rv:+.0f}%</text>')
    dt = min(max_mfe, max_roi)
    sc_svg.append(f'<line x1="{sx_m(0):.1f}" y1="{sy_r(0):.1f}" x2="{sx_m(dt):.1f}" y2="{sy_r(dt):.1f}" stroke="{PAL["up"]}" stroke-width="1" stroke-dasharray="4,3" stroke-opacity="0.6"/>')
    sc_svg.append(f'<line x1="{sx_m(0):.1f}" y1="{sy_r(0):.1f}" x2="{sx_m(dt):.1f}" y2="{sy_r(0.7 * dt):.1f}" stroke="{PAL["gold"]}" stroke-width="1" stroke-dasharray="3,3" stroke-opacity="0.5"/>')
    sc_svg.append(f'<text x="{sx_m(dt) - 4:.1f}" y="{sy_r(dt) + 10:.1f}" text-anchor="end" fill="{PAL["up"]}" font-size="8.5" font-family="SF Mono,monospace">100% MFE</text>')
    sc_svg.append(f'<text x="{sx_m(dt) - 4:.1f}" y="{sy_r(0.7 * dt) + 10:.1f}" text-anchor="end" fill="{PAL["gold"]}" font-size="8.5" font-family="SF Mono,monospace">70% MFE</text>')
    for t in trades:
        col = PAL["up"] if t["net_pnl_usd"] >= 0 else PAL["down"]
        sc_svg.append(f'<circle cx="{sx_m(t["mfe_pct"]):.1f}" cy="{sy_r(t["roi_pct"]):.1f}" r="4.2" fill="{col}" fill-opacity="0.85" stroke="{PAL["bg"]}" stroke-width="0.8"/>')
    for mv in (0, 2, 4, 6, 8, 10):
        if mv <= max_mfe:
            sc_svg.append(f'<text x="{sx_m(mv):.1f}" y="{H3 - 6}" text-anchor="middle" fill="{PAL["muted"]}" font-size="9" font-family="SF Mono,monospace">MFE {mv}%</text>')
    sc_svg.append('</svg>')

    losses = sorted([t for t in trades if t["net_pnl_usd"] < 0], key=lambda x: x["net_pnl_usd"])
    l_rows = []
    for t in losses:
        didx = t["disp_idx"]
        sub_short = SETUP_META[t["setup_key"]][0].split("·")[0].strip()
        if t.get("page_num"):
            idx_cell = f'<a class="toc-link" href="#trade-{didx:02d}">#{didx:02d}</a>'
            pg_cell = f'<a class="toc-link" href="#trade-{didx:02d}">P.{t["page_num"]:02d}</a>'
        else:
            idx_cell = f'<span style="color:{PAL["sub"]}">#{didx:02d}</span>'
            pg_cell = f'<span style="color:{PAL["muted"]}">摘要</span>'
        l_rows.append(
            f'<tr><td>{idx_cell}</td><td>{t["day"][5:]}</td><td><b>{esc(t["symbol"])}</b></td>'
            f'<td>{esc(sub_short)}</td><td>{esc(t["exit_reason"])}</td>'
            f'<td class="c-dn" style="text-align:right;font-family:SF Mono,monospace"><b>{fmt_usd(t["net_pnl_usd"])}</b></td>'
            f'<td style="text-align:right">{pg_cell}</td></tr>'
        )

    return f'''
<div class="page fm-page" id="anatomy">
  <div class="fm-hd">
    <div>
      <div class="fm-title">策略分组贡献、平仓分布、MFE捕获效率与亏损单排查</div>
      <div class="fm-sub">3 大策略分组收益对照 · 全部 {len(trades)} 笔交易按实得 ROI% 与持仓峰值 MFE 对比 · 右下角汇总全部 {len(losses)} 笔亏损单直达排查</div>
    </div>
    <span class="fm-pg">P.03 · 结构解剖</span>
  </div>
  <div class="anat-grid">
    <div class="card"><div class="card-hd"><span>策略分组净收益贡献（{len(trades)}笔）</span><small>3/3 全部正期望</small></div><div class="mini-wrap">{"".join(sub_svg)}</div></div>
    <div class="card"><div class="card-hd"><span>平仓触发方式分布（{len(trades)}笔）</span><small>止盈 vs 止损</small></div><div class="mini-wrap">{"".join(ex_svg)}</div></div>
    <div class="card"><div class="card-hd"><span>MFE 峰值 vs 实得 ROI% 捕获散点图</span><small>绿赢 / 红亏</small></div><div class="mini-wrap">{"".join(sc_svg)}</div></div>
    <div class="card" style="overflow:hidden;">
      <div class="card-hd"><span>全部 {len(losses)} 笔亏损单快速排查（从大到小）</span><small>带页码项点击直达</small></div>
      <table class="loss-tbl">
        <thead><tr><th>#</th><th>日期</th><th>标的</th><th>策略组</th><th>平仓</th><th style="text-align:right">净亏损</th><th style="text-align:right">详情</th></tr></thead>
        <tbody>{"".join(l_rows)}</tbody>
      </table>
    </div>
  </div>
</div>
'''


def render_toc_page(trades: list[dict[str, Any]], groups: list[dict[str, Any]]) -> str:
    by_g: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in trades:
        by_g[t["setup_key"]].append(t)

    rows = []
    for g in groups:
        rows.append(
            f'<tr class="toc-grp"><td colspan="9">{esc(g["title"])} — {esc(g["desc"])} '
            f'<span style="float:right;font-family:SF Mono,monospace">{g["n"]}笔 · 胜率 {g["wr_pct"]}% · PF {g["pf"]} · {fmt_usd(g["net"])}</span></td></tr>'
        )
        for t in by_g[g["setup_key"]]:
            didx = t["disp_idx"]
            is_w = t["net_pnl_usd"] >= 0
            if t.get("page_num"):
                id_c = f'<a class="toc-link" href="#trade-{didx:02d}">#{didx:02d}</a>'
                pg_c = f'<a class="toc-link" href="#trade-{didx:02d}">P.{t["page_num"]:02d} 详图</a>'
            else:
                id_c = f'<span style="color:{PAL["sub"]}">#{didx:02d}</span>'
                pg_c = f'<span style="color:{PAL["muted"]}">组合摘要</span>'
            rows.append(
                f'<tr><td>{id_c}</td><td style="font-family:SF Mono,monospace">{t["day"]}</td>'
                f'<td><b>{esc(t["symbol"])}</b></td><td>{t["side"]} · {esc(t["grade"])}</td>'
                f'<td style="font-family:SF Mono,monospace">{t["opened_t"]}→{t["closed_t"]} ({t["hold_min"]}m)</td>'
                f'<td style="font-family:SF Mono,monospace"><span class="c-up">{fmt_pct(t["mfe_pct"])}</span>/<span class="c-dn">{fmt_pct(t["mae_pct"])}</span></td>'
                f'<td>{esc(t["exit_reason"])}</td>'
                f'<td class="{"c-up" if is_w else "c-dn"}" style="text-align:right;font-family:SF Mono,monospace"><b>{fmt_usd(t["net_pnl_usd"])}</b> ({fmt_pct(t["roi_pct"])})</td>'
                f'<td style="text-align:right">{pg_c}</td></tr>'
            )

    return f'''
<div class="page fm-page" id="toc-p1">
  <div class="fm-hd">
    <div>
      <div class="fm-title">全量 {len(trades)} 笔交易目录（按策略分组 · 最小 Demo 含 3 页完整详图）</div>
      <div class="fm-sub">点击标有「详图」的行号或页码可直达对应交易详情页（P.05 盈利做多 · P.06 盈利做空 · P.07 亏损止损）</div>
    </div>
    <span class="fm-pg">P.04 · 交易目录</span>
  </div>
  <div class="card" style="flex:1;padding:6px 8px;overflow:hidden;">
    <table class="toc-tbl">
      <thead><tr><th>#</th><th>日期</th><th>标的</th><th>方向/级</th><th>时间窗</th><th>MFE/MAE</th><th>平仓方式</th><th style="text-align:right">净盈亏</th><th style="text-align:right">跳转</th></tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
  </div>
</div>
'''


# =============================================================================
# 6. CSS Stylesheet (Landscape A4 1122x794 Exact Print Layout)
# =============================================================================

CSS = f'''
@page {{ size: 297mm 210mm; margin: 0; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  background: {PAL["bg"]}; color: {PAL["text"]};
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}}
.page {{
  width: 1122px; height: 794px; padding: 8px 10px; background: {PAL["bg"]};
  display: flex; flex-direction: column; gap: 5px; overflow: hidden; page-break-after: always;
}}
.page:last-child {{ page-break-after: auto; }}
.topbar {{
  height: 36px; background: {PAL["panel"]}; border: 1px solid {PAL["border"]}; border-radius: 5px;
  padding: 0 10px; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-shrink: 0;
}}
.tb-left, .tb-mid, .tb-right {{ display: flex; align-items: center; gap: 6px; white-space: nowrap; }}
.idx-pill {{ font-family: "SF Mono", Menlo, monospace; font-size: 11px; font-weight: 700; background: #252B3B; color: #FFF; padding: 2px 6px; border-radius: 3px; }}
.topo-pill {{ font-size: 11px; font-weight: 600; color: {PAL["cyan"]}; background: rgba(0,188,212,0.12); border: 1px solid rgba(0,188,212,0.3); padding: 1.5px 6px; border-radius: 3px; }}
.topo-pill small {{ color: {PAL["sub"]}; font-weight: 500; }}
.date-pill {{ font-family: "SF Mono", monospace; font-size: 10.5px; color: {PAL["sub"]}; }}
.sym-title {{ font-size: 13.5px; font-weight: 800; color: #FFF; letter-spacing: 0.3px; }}
.badge {{ font-size: 10px; font-weight: 700; padding: 1.5px 6px; border-radius: 3px; }}
.badge-call {{ background: rgba(38,166,154,0.2); color: {PAL["up"]}; border: 1px solid rgba(38,166,154,0.45); }}
.badge-put {{ background: rgba(239,83,80,0.2); color: {PAL["down"]}; border: 1px solid rgba(239,83,80,0.45); }}
.badge-gold {{ background: rgba(255,213,79,0.18); color: {PAL["gold"]}; border: 1px solid rgba(255,213,79,0.45); }}
.badge-blue {{ background: rgba(41,98,255,0.2); color: #82B1FF; border: 1px solid rgba(41,98,255,0.45); }}
.tb-mid {{ font-family: "SF Mono", "PingFang SC", monospace; font-size: 10.5px; color: {PAL["sub"]}; }}
.pnl-main {{ font-family: "SF Mono", monospace; font-size: 13.5px; font-weight: 800; font-variant-numeric: tabular-nums; }}
.pnl-sub {{ font-family: "SF Mono", monospace; font-size: 10.5px; font-weight: 700; }}
.pnl-win {{ color: {PAL["up"]}; }} .pnl-loss {{ color: {PAL["down"]}; }}
.exit-pill {{ font-size: 9.5px; font-weight: 700; background: #262B38; color: {PAL["text"]}; padding: 2px 6px; border-radius: 3px; border: 1px solid {PAL["border"]}; }}
.toc-back {{ font-size: 9.5px; font-weight: 700; color: {PAL["cyan"]}; text-decoration: none; background: rgba(0,188,212,0.12); border: 1px solid rgba(0,188,212,0.3); padding: 2px 6px; border-radius: 3px; }}
.body-grid {{ flex: 1; display: flex; gap: 6px; min-height: 0; }}
.col-left {{ flex: 0 0 806px; width: 806px; display: flex; flex-direction: column; gap: 4px; min-height: 0; }}
.chart-wrap {{ border: 1px solid {PAL["border"]}; border-radius: 4px; overflow: hidden; background: {PAL["bg"]}; display: flex; flex-direction: column; line-height: 0; }}
.review-strip {{ flex: 1; min-height: 48px; display: grid; grid-template-columns: 1.00fr 0.92fr 2.18fr; gap: 6px; }}
.rev-card {{ background: {PAL["panel"]}; border: 1px solid {PAL["border"]}; border-radius: 5px; padding: 5px 9px; display: flex; flex-direction: column; justify-content: center; gap: 3px; min-width: 0; }}
.rev-hd {{ display: flex; align-items: center; justify-content: space-between; gap: 4px; font-size: 9.2px; color: {PAL["sub"]}; }}
.rev-badge {{ font-size: 8.8px; font-weight: 700; padding: 1px 5px; border-radius: 3px; }}
.rev-val {{ font-family: "SF Mono", Menlo, monospace; font-size: 10.3px; font-weight: 700; color: #FFF; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.rev-txt {{ font-size: 9.7px; line-height: 1.38; color: {PAL["text"]}; }}
.col-right {{ flex: 1; display: flex; flex-direction: column; gap: 6px; min-width: 0; }}
.card {{ background: {PAL["panel"]}; border: 1px solid {PAL["border"]}; border-radius: 5px; padding: 7px 9px; display: flex; flex-direction: column; gap: 5px; }}
.card-hd {{ display: flex; align-items: center; justify-content: space-between; font-size: 11.5px; font-weight: 700; color: #FFF; border-bottom: 1px solid {PAL["border"]}; padding-bottom: 4px; }}
.card-hd small {{ font-family: "SF Mono", monospace; font-size: 10px; font-weight: 500; color: {PAL["sub"]}; }}
.mini-wrap {{ line-height: 0; display: flex; justify-content: center; }}
.exec-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5px 8px; }}
.exec-grid > div {{ display: flex; flex-direction: column; gap: 1.5px; background: {PAL["panel2"]}; border: 1px solid #242936; border-radius: 4px; padding: 4px 6px; }}
.exec-grid span {{ font-size: 9.3px; color: {PAL["sub"]}; }}
.exec-grid b {{ font-family: "SF Mono", monospace; font-size: 10.3px; color: #FFF; font-variant-numeric: tabular-nums; }}
.c-up {{ font-style: normal; color: {PAL["up"]}; }} .c-dn {{ font-style: normal; color: {PAL["down"]}; }}
.tl-box {{ display: flex; flex-direction: column; gap: 3.5px; margin-top: 2px; padding-top: 4px; border-top: 1px dashed {PAL["border"]}; }}
.tl-row {{ display: flex; align-items: center; gap: 6px; font-size: 10px; color: {PAL["text"]}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.tl-t {{ font-family: "SF Mono", monospace; color: {PAL["sub"]}; font-size: 9.5px; width: 33px; flex-shrink: 0; }}
.tl-dot {{ width: 5.5px; height: 5.5px; border-radius: 50%; flex-shrink: 0; }}
.card-logic {{ flex: 1; min-height: 0; justify-content: space-between; }}
.logic-trigger {{ background: rgba(255,213,79,0.09); border: 1px solid rgba(255,213,79,0.32); border-radius: 4px; padding: 6px 8px; display: flex; flex-direction: column; gap: 2px; }}
.lt-k {{ font-size: 9.5px; font-weight: 700; color: {PAL["gold"]}; }}
.lt-v {{ font-size: 11px; color: #FFF; }}
.logic-sec {{ display: flex; flex-direction: column; gap: 5px; }}
.ls-title {{ font-size: 9.5px; font-weight: 600; color: {PAL["sub"]}; }}
.sig-pills {{ display: flex; flex-wrap: wrap; gap: 5px; }}
.sig-pill {{ font-size: 10px; font-weight: 600; padding: 3px 7px; border-radius: 4px; line-height: 1.2; }}
.pill-blue {{ background: rgba(41,98,255,0.18); color: #82B1FF; border: 1px solid rgba(41,98,255,0.38); }}
.pill-cyan {{ background: rgba(0,188,212,0.15); color: {PAL["cyan"]}; border: 1px solid rgba(0,188,212,0.35); }}
.pill-green {{ background: rgba(38,166,154,0.16); color: {PAL["up"]}; border: 1px solid rgba(38,166,154,0.35); }}
.pill-gold {{ background: rgba(255,213,79,0.16); color: {PAL["gold"]}; border: 1px solid rgba(255,213,79,0.38); }}
.logic-kv {{ display: flex; flex-direction: column; gap: 5px; }}
.logic-kv > div {{ background: {PAL["panel2"]}; border: 1px solid #242936; border-radius: 4px; padding: 5px 7px; display: flex; flex-direction: column; gap: 1.5px; }}
.logic-kv span {{ font-size: 9.2px; color: {PAL["sub"]}; }}
.logic-kv b {{ font-family: "SF Mono", "PingFang SC", sans-serif; font-size: 10.2px; font-weight: 600; color: {PAL["text"]}; }}
.gate-bar {{ display: flex; flex-wrap: wrap; gap: 4px; padding-top: 4px; border-top: 1px dashed {PAL["border"]}; }}
.gate-ok {{ font-size: 9.5px; font-weight: 600; color: {PAL["up"]}; background: rgba(38,166,154,0.12); border: 1px solid rgba(38,166,154,0.28); padding: 2px 6px; border-radius: 3px; }}
/* Front-matter pages */
.fm-page {{ padding: 12px 16px; gap: 8px; }}
.fm-hd {{ display: flex; align-items: center; justify-content: space-between; background: {PAL["panel"]}; border: 1px solid {PAL["border"]}; border-radius: 6px; padding: 10px 14px; flex-shrink: 0; }}
.fm-title {{ font-size: 17px; font-weight: 800; color: #FFF; letter-spacing: 0.3px; }}
.fm-sub {{ font-size: 11px; color: {PAL["sub"]}; margin-top: 2px; }}
.fm-pg {{ font-family: "SF Mono", monospace; font-size: 10.5px; color: {PAL["cyan"]}; background: rgba(0,188,212,0.12); border: 1px solid rgba(0,188,212,0.3); padding: 3px 8px; border-radius: 4px; }}
.kpi-grid {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 8px; flex-shrink: 0; }}
.kpi-card {{ background: {PAL["panel"]}; border: 1px solid {PAL["border"]}; border-radius: 6px; padding: 10px 12px; display: flex; flex-direction: column; gap: 4px; }}
.kpi-lbl {{ font-size: 10.5px; color: {PAL["sub"]}; }}
.kpi-val {{ font-family: "SF Mono", monospace; font-size: 20px; font-weight: 800; color: #FFF; }}
.kpi-sub {{ font-size: 10px; color: {PAL["muted"]}; font-family: "SF Mono", "PingFang SC", sans-serif; }}
.sym-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; flex-shrink: 0; }}
.sym-card {{ background: {PAL["panel"]}; border: 1px solid {PAL["border"]}; border-radius: 6px; padding: 9px 12px; display: flex; flex-direction: column; gap: 6px; }}
.sym-bar {{ height: 10px; border-radius: 5px; overflow: hidden; display: flex; background: #252B3B; }}
.sym-kv {{ display: flex; justify-content: space-between; font-size: 10.5px; color: {PAL["text"]}; }}
.sym-kv b {{ font-family: "SF Mono", monospace; }}
.cover-bot {{ flex: 1; display: grid; grid-template-columns: 1.25fr 0.85fr; gap: 8px; min-height: 0; }}
.guide-list {{ display: flex; flex-direction: column; gap: 7px; font-size: 10.8px; line-height: 1.48; color: {PAL["text"]}; padding-top: 2px; }}
.guide-item {{ background: {PAL["panel2"]}; border: 1px solid #242936; border-radius: 5px; padding: 7px 10px; }}
.guide-item b {{ color: #FFF; }}
.nav-grid-demo {{ display: flex; flex-direction: column; gap: 8px; padding-top: 2px; flex: 1; }}
.nav-pill {{ flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 5px; text-decoration: none; background: {PAL["panel2"]}; border: 1px solid #2A3040; border-radius: 6px; padding: 12px 14px; }}
.nav-pill-top {{ display: flex; justify-content: space-between; align-items: center; font-size: 13px; font-weight: 700; color: {PAL["cyan"]}; }}
.nav-pill-sub {{ font-family: "SF Mono", "PingFang SC", sans-serif; font-size: 10.5px; color: {PAL["sub"]}; }}
.cal-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; flex: 1; min-height: 0; }}
.cal-month {{ background: {PAL["panel"]}; border: 1px solid {PAL["border"]}; border-radius: 6px; padding: 8px 10px; display: flex; flex-direction: column; gap: 5px; }}
.cal-mhd {{ display: flex; justify-content: space-between; align-items: center; font-size: 12px; font-weight: 700; color: #FFF; border-bottom: 1px solid {PAL["border"]}; padding-bottom: 4px; }}
.cal-wk {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; text-align: center; font-size: 9.5px; color: {PAL["muted"]}; }}
.cal-cells {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; flex: 1; }}
.cal-cell {{ background: {PAL["panel2"]}; border: 1px solid #222734; border-radius: 4px; padding: 3px 4px; display: flex; flex-direction: column; justify-content: space-between; min-height: 44px; }}
.cal-cell.blank {{ background: transparent; border-color: transparent; }}
.cal-cell.win {{ background: rgba(38,166,154,0.16); border-color: rgba(38,166,154,0.4); }}
.cal-cell.loss {{ background: rgba(239,83,80,0.18); border-color: rgba(239,83,80,0.45); }}
.cal-d {{ font-family: "SF Mono", monospace; font-size: 9px; color: {PAL["sub"]}; }}
.cal-p {{ font-family: "SF Mono", monospace; font-size: 10px; font-weight: 700; text-align: right; }}
.cal-n {{ font-size: 8.5px; color: {PAL["sub"]}; text-align: right; }}
.anat-grid {{ display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 0.90fr 1.10fr; gap: 8px; flex: 1; min-height: 0; }}
.loss-tbl, .toc-tbl {{ width: 100%; border-collapse: collapse; font-size: 10px; font-variant-numeric: tabular-nums; }}
.loss-tbl th, .toc-tbl th {{ text-align: left; color: {PAL["sub"]}; font-size: 9.2px; font-weight: 600; padding: 3.5px 6px; border-bottom: 1px solid {PAL["border"]}; background: {PAL["panel2"]}; }}
.loss-tbl td, .toc-tbl td {{ padding: 4px 6px; font-size: 9.8px; border-bottom: 1px solid #1D222E; white-space: nowrap; }}
.toc-grp td {{ background: rgba(0,188,212,0.10); color: {PAL["cyan"]}; font-weight: 700; font-size: 10.2px; padding: 5px 6px; border-top: 1px solid rgba(0,188,212,0.28); border-bottom: 1px solid rgba(0,188,212,0.28); }}
.toc-link {{ color: #82B1FF; text-decoration: none; font-family: "SF Mono", monospace; font-weight: 700; }}
'''


def wrap_html(pages_html: str, title: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8"/><title>{esc(title)}</title><style>{CSS}</style></head>
<body>{pages_html}</body>
</html>
"""


def find_headless_browser() -> str | None:
    candidates = [
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("microsoft-edge"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description="Render minimal TradingView-dark trade review handbook demo.")
    ap.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument("--qa-pngs", action="store_true", help="Also export 2x PNG previews for every page.")
    ap.add_argument("--html-only", action="store_true", help="Skip headless browser PDF export.")
    args = ap.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    doc = build_demo_dataset()
    raw_trades = doc["trades"]

    # Order trades by setup group (featured full-chart trade first in each group, then chronological)
    by_g: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in raw_trades:
        by_g[t["setup_key"]].append(t)

    ordered: list[dict[str, Any]] = []
    groups: list[dict[str, Any]] = []
    cur_idx = 1
    next_detail_pg = 5
    detail_trades: list[dict[str, Any]] = []

    for skey, title, desc in SETUP_ORDER:
        grp = sorted(by_g[skey], key=lambda t: (0 if t["has_full_chart"] else 1, t["day"], t["opened_t"]))
        st = _bucket_stats(grp)
        demo_idx = demo_pg = 0
        for g_i, t in enumerate(grp, 1):
            t["disp_idx"] = cur_idx
            t["grp_idx"] = g_i
            t["grp_n"] = len(grp)
            if t["has_full_chart"]:
                t["page_num"] = next_detail_pg
                demo_idx, demo_pg = cur_idx, next_detail_pg
                detail_trades.append(t)
                next_detail_pg += 1
            ordered.append(t)
            cur_idx += 1
        groups.append({"setup_key": skey, "title": title, "desc": desc, "demo_trade_idx": demo_idx, "demo_page": demo_pg, **st})

    p1 = render_cover_page(doc, ordered, groups)
    p2 = render_equity_calendar_page(doc)
    p3 = render_anatomy_page(ordered, groups)
    p4 = render_toc_page(ordered, groups)
    trade_pages = [(f"demo_p{t['page_num']:02d}_{t['symbol']}_{t['side']}.png", render_trade_page(t, t["disp_idx"], len(ordered), t["grp_idx"], t["grp_n"])) for t in detail_trades]

    all_pages = [p1, p2, p3, p4] + [frag for _, frag in trade_pages]
    html_path = out_dir / "demo_trade_review_handbook.html"
    html_path.write_text(wrap_html("\n".join(all_pages), doc["title"]), encoding="utf-8")
    print(f"HTML -> {html_path} ({len(all_pages)} pages)")

    if args.html_only:
        return

    browser = find_headless_browser()
    if not browser:
        print("No headless Chrome/Edge detected; open the HTML file in any browser and Print -> Save as PDF.")
        return

    pdf_path = out_dir / "demo_trade_review_handbook.pdf"
    subprocess.run([
        browser, "--headless=new", "--disable-gpu",
        "--no-pdf-header-footer", f"--print-to-pdf={pdf_path}",
        f"file://{html_path}",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"PDF  -> {pdf_path} ({pdf_path.stat().st_size / 1024:.1f} KB)")

    if args.qa_pngs:
        qa_pages = [
            ("demo_p01_cover.png", p1),
            ("demo_p02_equity_cal.png", p2),
            ("demo_p03_anatomy.png", p3),
            ("demo_p04_toc.png", p4),
        ] + trade_pages
        tmp_dir = out_dir / "scratch"
        tmp_dir.mkdir(exist_ok=True)
        for fname, frag in qa_pages:
            tmp_h = tmp_dir / f"_{fname}.html"
            tmp_h.write_text(wrap_html(frag, fname), encoding="utf-8")
            out_png = out_dir / fname
            subprocess.run([
                browser, "--headless=new", "--disable-gpu",
                f"--screenshot={out_png}",
                "--window-size=1122,794",
                "--force-device-scale-factor=2",
                "--hide-scrollbars",
                f"file://{tmp_h}",
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"PNG  -> {out_png}")


if __name__ == "__main__":
    main()
