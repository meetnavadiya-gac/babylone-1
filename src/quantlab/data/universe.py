"""Instrument universe and SEC identifiers."""

TARGETS = ["AAPL", "BRK-B", "V", "WMT", "LLY", "XOM"]

# SEC Central Index Keys (verified against data.sec.gov submissions endpoint)
CIK = {"AAPL": 320193, "BRK-B": 1067983, "V": 1403161, "WMT": 104169, "LLY": 59478, "XOM": 34088}

# Successor registrants. Exxon Mobil re-domiciled (New Jersey -> Texas) on 2026-07-01; filings after that date
# sit under a new CIK. Resolved from the XBRL frames API on data.sec.gov (CY2026Q2 revenue fact, same accession
# prefix 0000034088-26-), not from the www.sec.gov ticker map.
SUCCESSOR_CIK = {"XOM": [2115436]}


def ciks(sym: str) -> list[int]:
    """All registrant IDs for a symbol, oldest first."""
    return [CIK[sym]] + SUCCESSOR_CIK.get(sym, [])


SECTOR_ETF = {"AAPL": "XLK", "BRK-B": "XLF", "V": "XLF", "WMT": "XLP", "LLY": "XLV", "XOM": "XLE"}
# NB: V was reclassified from Information Technology to Financials (GICS) in March 2023.
# XLK was V's sector fund before that date; XLF is used as a fixed proxy and this is a documented limitation.

INDICES = ["^GSPC", "^NDX", "^DJI", "^RUT", "^VIX", "^VIX3M", "^VXN", "^OVX", "^SKEW"]
ETFS = ["SPY", "QQQ", "DIA", "IWM", "XLK", "XLF", "XLP", "XLV", "XLE", "XLY", "XLI", "XLU",
        "TLT", "IEF", "SHY", "HYG", "LQD", "GLD", "USO", "KIE", "XRT", "IHE"]
RATES = ["^IRX", "^FVX", "^TNX", "^TYX"]
MACRO_MKT = ["DX-Y.NYB", "CL=F", "NG=F", "BZ=F", "GC=F", "HG=F"]
PEERS = ["MSFT", "MA", "CVX", "COST", "TGT", "JNJ", "MRK", "PFE", "NVO", "JPM"]

ALL_YAHOO = TARGETS + INDICES + ETFS + RATES + MACRO_MKT + PEERS
INTRADAY = TARGETS + ["SPY"]

DISPLAY = {"BRK-B": "BRK.B"}


def display(t: str) -> str:
    return DISPLAY.get(t, t)
