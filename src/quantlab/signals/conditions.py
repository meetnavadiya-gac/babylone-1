"""The hypothesis registry: every condition tested in edge discovery, with one fixed threshold each.

Frozen in reports/04_hypothesis_registry.md BEFORE any equity price data existed in the project. Thresholds
are conventional values from the cited literature / practitioner sources, not tuned. Adding, removing or
re-thresholding a condition after price data has been seen is a new trial and must be logged as such.

A condition is a boolean Series over sessions, True where the state holds at that session's close. It may
only read panel columns (all causal). `stocks=None` means all six.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pandas as pd


@dataclass(frozen=True)
class Condition:
    name: str
    hyp: str                      # hypothesis id from reports/01 (H-TR1, H-MR2, ...)
    fn: Callable[[pd.DataFrame], pd.Series]
    needs: tuple[str, ...]        # panel columns required; condition is skipped if any is missing
    desc: str
    stocks: tuple[str, ...] | None = None


def _c(name, hyp, needs, desc, fn, stocks=None):
    return Condition(name, hyp, fn, tuple(needs), desc, stocks)


REGISTRY: list[Condition] = [
    # ---- trend / momentum
    _c("tr_above_sma200", "H-TR1", ["c", "sma200"], "close above 200-day SMA", lambda p: p.c > p.sma200),
    _c("tr_above_sma50", "H-TR1", ["c", "sma50"], "close above 50-day SMA", lambda p: p.c > p.sma50),
    _c("tr_mom_12_1_pos", "H-TR2", ["mom_12_1", "y3m"], "12-1 month return above the T-bill yield",
       lambda p: p.mom_12_1 > p.y3m / 100.0 * 11 / 12),
    _c("tr_breakout_55", "H-TR3", ["c", "hh55"], "close above the prior 55-day closing high", lambda p: p.c > p.hh55),
    _c("tr_new_252_high", "H-BH1", ["c", "hh252"], "new 252-day closing high", lambda p: p.c > p.hh252),
    _c("rs_vs_spy_126", "H-RS1", ["rs_spy_126"], "126-day return above SPY's", lambda p: p.rs_spy_126 > 0),
    _c("rs_vs_sector_126", "H-RS2", ["rs_sector_126"], "126-day return above the sector ETF's",
       lambda p: p.rs_sector_126 > 0),
    # ---- short-horizon mean reversion
    _c("mr_rsi2_lt10", "H-MR1", ["rsi2"], "RSI(2) below 10", lambda p: p.rsi2 < 10),
    _c("mr_rsi2_lt10_uptrend", "H-MR1", ["rsi2", "c", "sma200"], "RSI(2) below 10 with close above 200-day SMA",
       lambda p: (p.rsi2 < 10) & (p.c > p.sma200)),
    _c("mr_ibs_lt02", "H-MR2", ["ibs"], "close in the bottom fifth of the day's range", lambda p: p.ibs < 0.2),
    _c("mr_down3", "H-MR3", ["streak"], "three or more consecutive lower closes", lambda p: p.streak <= -3),
    _c("mr_ret5_z_low", "H-MR4", ["ret5_z"], "5-day return more than 1.5 sd below its 1-year mean",
       lambda p: p.ret5_z < -1.5),
    _c("mr_rsi2_lt10_vix_high", "H-MR5", ["rsi2", "vix_rank"], "RSI(2) below 10 while VIX is in its top fifth",
       lambda p: (p.rsi2 < 10) & (p.vix_rank > 0.8)),
    _c("mr_rsi2_gt90", "H-MR1", ["rsi2"], "RSI(2) above 90", lambda p: p.rsi2 > 90),
    _c("mr_ibs_gt08", "H-MR2", ["ibs"], "close in the top fifth of the day's range", lambda p: p.ibs > 0.8),
    _c("mr_up3", "H-MR3", ["streak"], "three or more consecutive higher closes", lambda p: p.streak >= 3),
    # ---- volatility
    _c("vol_low", "H-VOL2", ["rv20_rank"], "20-day realised vol in its bottom third (expanding history)",
       lambda p: p.rv20_rank < 1 / 3),
    _c("vol_high", "H-VOL2", ["rv20_rank"], "20-day realised vol in its top third", lambda p: p.rv20_rank > 2 / 3),
    _c("vol_nr7", "H-VOL3", ["nr7"], "narrowest daily range of the last seven sessions", lambda p: p.nr7),
    _c("vol_squeeze_breakout", "H-VOL3", ["atr_ratio_prev", "c", "hh20"],
       "5/60-day ATR ratio below 0.7 yesterday and a close above the prior 20-day high today",
       lambda p: (p.atr_ratio_prev < 0.7) & (p.c > p.hh20)),
    _c("vix_high", "H-XA4", ["vix_rank"], "VIX in its top fifth (expanding history)", lambda p: p.vix_rank > 0.8),
    _c("vix_spike", "H-XA4", ["vix_chg1"], "VIX up more than 15 % on the day", lambda p: p.vix_chg1 > 0.15),
    # ---- rule-based regime grid (trend x volatility)
    _c("rg_up_calm", "H-RG1", ["c", "sma200", "rv20_rank"], "above 200-day SMA, vol below median",
       lambda p: (p.c > p.sma200) & (p.rv20_rank <= 0.5)),
    _c("rg_up_volatile", "H-RG1", ["c", "sma200", "rv20_rank"], "above 200-day SMA, vol above median",
       lambda p: (p.c > p.sma200) & (p.rv20_rank > 0.5)),
    _c("rg_down_calm", "H-RG1", ["c", "sma200", "rv20_rank"], "below 200-day SMA, vol below median",
       lambda p: (p.c <= p.sma200) & (p.rv20_rank <= 0.5)),
    _c("rg_down_volatile", "H-RG1", ["c", "sma200", "rv20_rank"], "below 200-day SMA, vol above median",
       lambda p: (p.c <= p.sma200) & (p.rv20_rank > 0.5)),
    _c("mkt_above_sma200", "H-RG3", ["spy_above_200"], "SPY above its 200-day SMA", lambda p: p.spy_above_200),
    _c("sector_above_sma200", "H-RG3", ["sector_above_200"], "sector ETF above its 200-day SMA",
       lambda p: p.sector_above_200),
    # ---- calendar (rule calendar only)
    _c("cal_turn_of_month", "H-CAL1", ["left", "tdom"], "entry falls on the last session of a month or the first three",
       lambda p: (p.left <= 1) | (p.tdom <= 2)),
    _c("cal_nov_apr", "H-CAL2", ["month"], "November to April", lambda p: p.month.isin([11, 12, 1, 2, 3, 4])),
    _c("cal_mon", "H-CAL3", ["dow"], "signal on a Monday close", lambda p: p.dow == 0),
    _c("cal_tue", "H-CAL3", ["dow"], "signal on a Tuesday close", lambda p: p.dow == 1),
    _c("cal_wed", "H-CAL3", ["dow"], "signal on a Wednesday close", lambda p: p.dow == 2),
    _c("cal_thu", "H-CAL3", ["dow"], "signal on a Thursday close", lambda p: p.dow == 3),
    _c("cal_fri", "H-CAL3", ["dow"], "signal on a Friday close", lambda p: p.dow == 4),
    _c("cal_fomc_next", "H-CAL4", ["to_fomc"], "next session is a scheduled FOMC decision day", lambda p: p.to_fomc == 1),
    _c("cal_fomc_in_2", "H-CAL4", ["to_fomc"], "scheduled FOMC decision in two sessions (entry the day before)",
       lambda p: p.to_fomc == 2),
    _c("cal_pre_holiday", "H-CAL5", ["pre_holiday"], "next weekday is an exchange holiday", lambda p: p.pre_holiday == True),  # noqa: E712
    _c("cal_exdiv_month", "H-CAL6", ["exdiv_month_pred"], "month in which a dividend went ex one year earlier",
       lambda p: p.exdiv_month_pred),
    _c("cal_quarter_end", "H-CAL7", ["left_q"], "last three sessions of a calendar quarter", lambda p: p.left_q <= 2),
    # ---- earnings (EDGAR timestamps; surprise proxied by the reaction itself and by XBRL SUE)
    _c("ev_earn_reaction_up", "H-EV1", ["earn_react", "abn_r1"], "earnings reaction session, market-adjusted return positive",
       lambda p: p.earn_react & (p.abn_r1 > 0)),
    _c("ev_earn_reaction_down", "H-EV1", ["earn_react", "abn_r1"], "earnings reaction session, market-adjusted return negative",
       lambda p: p.earn_react & (p.abn_r1 < 0)),
    _c("ev_earn_big_up", "H-EV1", ["earn_abn_z"], "earnings reaction above +1.5 sd of normal-day abnormal returns",
       lambda p: p.earn_abn_z > 1.5),
    _c("ev_earn_big_down", "H-EV1", ["earn_abn_z"], "earnings reaction below -1.5 sd", lambda p: p.earn_abn_z < -1.5),
    _c("ev_sue_pos", "H-EV2", ["sue"], "first session after a filing with positive seasonal-random-walk SUE",
       lambda p: p.sue > 0),
    _c("ev_sue_neg", "H-EV2", ["sue"], "first session after a filing with negative SUE", lambda p: p.sue < 0),
    _c("ev_pre_earn_window", "H-EV4", ["since_earn"],
       "51-60 sessions after the last release (proxy for the ten sessions before the next one)",
       lambda p: p.since_earn.between(51, 60)),
    # ---- gaps and volume
    _c("ms_gap_up_1pct", "H-MS2", ["gap"], "opened more than 1 % above the prior close", lambda p: p.gap > 0.01),
    _c("ms_gap_down_1pct", "H-MS2", ["gap"], "opened more than 1 % below the prior close", lambda p: p.gap < -0.01),
    _c("ms_volshock_down", "H-MS3", ["relvol", "r1"], "volume above twice its 20-day median on a down day",
       lambda p: (p.relvol > 2) & (p.r1 < 0)),
    _c("ms_volshock_up", "H-MS3", ["relvol", "r1"], "volume above twice its 20-day median on an up day",
       lambda p: (p.relvol > 2) & (p.r1 > 0)),
    # ---- cross-asset and pairs (stock-specific, economically motivated)
    _c("xa_market_drawdown_10", "H-XA4", ["spy_dd252"], "SPY more than 10 % below its 252-day high",
       lambda p: p.spy_dd252 < -0.10),
    _c("xa_y10_up_25bp", "H-XA2", ["y10_chg20"], "10-year yield up more than 25 bp over 20 sessions",
       lambda p: p.y10_chg20 > 0.25, ("BRK-B", "V")),
    _c("xa_y10_down_25bp", "H-XA2", ["y10_chg20"], "10-year yield down more than 25 bp over 20 sessions",
       lambda p: p.y10_chg20 < -0.25, ("BRK-B", "V")),
    _c("xa_qqq_above_sma200", "H-XA3", ["qqq_above_200"], "QQQ above its 200-day SMA", lambda p: p.qqq_above_200, ("AAPL",)),
    _c("xa_qqq_mom_20_pos", "H-XA3", ["qqq_mom_20"], "QQQ 20-day return positive", lambda p: p.qqq_mom_20 > 0, ("AAPL",)),
    _c("xa_oil_mom_20_pos", "H-XA1", ["oil_mom_20"], "WTI spot 20-session change positive", lambda p: p.oil_mom_20 > 0, ("XOM",)),
    _c("xa_oil_mom_60_pos", "H-XA1", ["oil_mom_60"], "WTI spot 60-session change positive", lambda p: p.oil_mom_60 > 0, ("XOM",)),
    _c("sa_lag_vs_MA", "H-SA1", ["pair_z_MA"], "log V/MA ratio more than 1.5 sd below its 60-day mean",
       lambda p: p.pair_z_MA < -1.5, ("V",)),
    _c("sa_lag_vs_CVX", "H-SA1", ["pair_z_CVX"], "log XOM/CVX ratio more than 1.5 sd below its 60-day mean",
       lambda p: p.pair_z_CVX < -1.5, ("XOM",)),
    _c("sa_lag_vs_COST", "H-SA1", ["pair_z_COST"], "log WMT/COST ratio more than 1.5 sd below its 60-day mean",
       lambda p: p.pair_z_COST < -1.5, ("WMT",)),
    _c("sa_lag_vs_TGT", "H-SA1", ["pair_z_TGT"], "log WMT/TGT ratio more than 1.5 sd below its 60-day mean",
       lambda p: p.pair_z_TGT < -1.5, ("WMT",)),
]

assert len({c.name for c in REGISTRY}) == len(REGISTRY), "duplicate condition names"


def for_stock(sym: str) -> list[Condition]:
    return [c for c in REGISTRY if c.stocks is None or sym in c.stocks]


def evaluate(panel: pd.DataFrame, sym: str) -> tuple[pd.DataFrame, list[str]]:
    """Boolean matrix (sessions x conditions) and the names skipped because an input series is unavailable.
    A row where any input is NaN is False (a condition that cannot be evaluated is not 'on')."""
    out, skipped = {}, []
    for c in for_stock(sym):
        if any(k not in panel.columns for k in c.needs) or all(panel[k].isna().all() for k in c.needs):
            skipped.append(c.name)
            continue
        ok = panel[list(c.needs)].notna().all(axis=1)
        out[c.name] = (c.fn(panel).fillna(False).astype(bool) & ok).to_numpy()
    return pd.DataFrame(out, index=panel.index), skipped


def markdown_table() -> str:
    rows = ["| # | Condition | Hypothesis | Stocks | Definition (true at the close of session t) |", "|---|---|---|---|---|"]
    for i, c in enumerate(REGISTRY, 1):
        rows.append(f"| {i} | `{c.name}` | {c.hyp} | {'all' if c.stocks is None else ', '.join(c.stocks)} | {c.desc} |")
    return "\n".join(rows)


if __name__ == "__main__":
    print(markdown_table())
