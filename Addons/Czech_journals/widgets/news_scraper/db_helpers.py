from datetime import datetime, timedelta
import calendar
from AnyQt.QtCore import Qt


def get_dates_from_ui(combo_mode, spin_year, combo_month, date_newer, date_older, date_from, date_to, spin_last_days):
    mode = combo_mode.currentIndex()
    if mode == 1:
        y, m = spin_year.value(), combo_month.currentIndex() + 1
        return datetime(y, m, 1), datetime(y, m, calendar.monthrange(y, m)[1])
    elif mode == 2:
        d = date_newer.date()
        return datetime(d.year(), d.month(), d.day()), None
    elif mode == 3:
        d = date_older.date()
        return None, datetime(d.year(), d.month(), d.day(), 23, 59, 59)
    elif mode == 4:
        df, dt = date_from.date(), date_to.date()
        return datetime(df.year(), df.month(), df.day()), datetime(dt.year(), dt.month(), dt.day(), 23, 59, 59)
    elif mode == 5:
        now = datetime.now()
        days = spin_last_days.value()
        start_date = now - timedelta(days=days)
        return datetime(start_date.year, start_date.month, start_date.day), None
    return None, None


def build_startup_export_dict(mode_idx, start, end, spin_limit, db_sort_newest, db_cache_filter, selected_doms, all_domains, combo_month, spin_year, date_newer, date_older, date_from, date_to, spin_last_days, limit_mode=0):
    timeframe_desc = "All Data"
    if mode_idx == 1:
        timeframe_desc = f"Month: {combo_month.currentText()} {spin_year.value()}"
    elif mode_idx == 2:
        timeframe_desc = f"Newer than {date_newer.date().toString(Qt.ISODate)}"
    elif mode_idx == 3:
        timeframe_desc = f"Older than {date_older.date().toString(Qt.ISODate)}"
    elif mode_idx == 4:
        timeframe_desc = f"From {date_from.date().toString(Qt.ISODate)} to {date_to.date().toString(Qt.ISODate)}"
    elif mode_idx == 5:
        days = spin_last_days.value()
        timeframe_desc = f"Last {days} Days"

    settings = {
        "start": start,
        "end": end,
        "timeframe_mode": mode_idx,
        "timeframe_desc": timeframe_desc,
        "limit": spin_limit.value(),
        "limit_mode": limit_mode,
        "sort_newest": bool(db_sort_newest),
        "cache_filter": db_cache_filter,
        "all_domains": all_domains,
        "domains": selected_doms
    }
    if mode_idx == 1:
        settings["month"] = combo_month.currentIndex() + 1
        settings["year"] = spin_year.value()
    elif mode_idx == 2:
        settings["date_newer"] = date_newer.date().toString(Qt.ISODate)
    elif mode_idx == 3:
        settings["date_older"] = date_older.date().toString(Qt.ISODate)
    elif mode_idx == 4:
        settings["date_from"] = date_from.date().toString(Qt.ISODate)
        settings["date_to"] = date_to.date().toString(Qt.ISODate)
    elif mode_idx == 5:
        settings["last_n_days"] = spin_last_days.value()

    return settings
