"""Rule-based NYSE session calendar.

Calendar features ("sessions left in the month", "next session is an FOMC day", "tomorrow is a holiday") need
to know *future* session dates. Deriving them from the price index would leak: the index only extends as far as
the data, so the value at row t would change when later rows are added. This module builds the calendar from
the exchange's published holiday rules instead, which are known years in advance.

Unscheduled closures (September 2001, Hurricane Sandy, national days of mourning) are deliberately NOT in the
rule calendar: nobody knew them beforehand. On those few dates the rule calendar and the price index disagree
by a session; features are reindexed to the price index, so the only effect is a one-session error in a count.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday)


def _sunday_to_monday_only(d):
    """NYSE: a holiday on Sunday is observed Monday; on Saturday it is observed the Friday before -
    except New Year's Day, which is not observed at all when it falls on a Saturday."""
    return d + pd.Timedelta(days=1) if d.weekday() == 6 else d


class _NYSE(AbstractHolidayCalendar):
    rules = [
        Holiday("New Year", month=1, day=1, observance=_sunday_to_monday_only),
        USMartinLutherKingJr,          # observed by the NYSE from 1998
        USPresidentsDay,
        GoodFriday,
        USMemorialDay,
        Holiday("Juneteenth", month=6, day=19, start_date="2022-06-19", observance=nearest_workday),
        Holiday("Independence Day", month=7, day=4, observance=nearest_workday),
        USLaborDay,
        USThanksgivingDay,
        Holiday("Christmas", month=12, day=25, observance=nearest_workday),
    ]


def holidays(start, end) -> pd.DatetimeIndex:
    h = _NYSE().holidays(pd.Timestamp(start), pd.Timestamp(end))
    return h[h.weekday < 5]            # a Saturday New Year's Day is simply not a session


def sessions(start, end) -> pd.DatetimeIndex:
    """Scheduled sessions between start and end (inclusive)."""
    days = pd.bdate_range(start, end)
    return days.difference(holidays(start, end))


def calendar_features(idx: pd.DatetimeIndex, fomc_days=None) -> pd.DataFrame:
    """Calendar features for the sessions in `idx`, computed from the rule calendar only.

    tdom          trading day of the month (1 = first session)
    left          scheduled sessions remaining in the month after this one
    left_q        scheduled sessions remaining in the calendar quarter after this one
    dow, month    of the session itself
    next_month    calendar month of the next scheduled session
    pre_holiday   the next weekday is an exchange holiday
    to_fomc       scheduled sessions until the next scheduled FOMC decision day (0 on the day; NaN if none known)
    """
    idx = pd.DatetimeIndex(idx)
    lo, hi = idx.min() - pd.Timedelta(days=45), idx.max() + pd.Timedelta(days=120)
    cal = sessions(lo, hi)
    one = pd.Series(1, index=cal)
    ym, yq = cal.to_period("M"), cal.to_period("Q")
    tdom = one.groupby(ym).cumsum()
    left = one.groupby(ym).transform("size") - tdom
    left_q = one.groupby(yq).transform("size") - one.groupby(yq).cumsum()
    nxt = pd.Series(cal[1:].append(pd.DatetimeIndex([pd.NaT])), index=cal)
    next_wd = pd.Series(cal + pd.offsets.BDay(1), index=cal)
    out = pd.DataFrame({"tdom": tdom, "left": left, "left_q": left_q, "dow": cal.dayofweek, "month": cal.month,
                        "next_month": nxt.dt.month, "pre_holiday": (nxt != next_wd) & nxt.notna()}, index=cal)
    to_fomc = np.full(len(cal), np.nan)
    if fomc_days is not None and len(fomc_days):
        f = np.sort(pd.DatetimeIndex(fomc_days).values)
        pos = np.searchsorted(cal.values, f)                 # first session on/after each meeting day
        pos = pos[pos < len(cal)]
        j = np.searchsorted(pos, np.arange(len(cal)))        # next meeting position at or after each session
        ok = j < len(pos)
        to_fomc[ok] = pos[j[ok]] - np.arange(len(cal))[ok]
    out["to_fomc"] = to_fomc
    # Sessions that actually traded but are not in the rule calendar (none expected) get NaN -> conditions False.
    return out.reindex(idx)
