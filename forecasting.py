"""Server-side forecasting pipeline demo + HITL governance state.
DEMO ONLY: synthetic data, never a real campus forecast or an automatic food order."""
import copy, csv, datetime as dt, io, re, threading
from seed_db import get_conn

TRAIN_RANGE = ("2026-12-01", "2026-12-24")
TEST_DATES = ["2026-12-25", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31"]
MODELS = {"linear_regression": "Linear Regression (Ridge L2, α=1.0)", "decision_tree": "Decision Tree (max_depth=4, min_samples_leaf=2)",
          "knn": "kNN (k=3, standardized)"}
KEYS = {"linear_regression": "lr", "decision_tree": "dt", "knn": "knn"}
BENCH_DEFAULT = {
    "2026-12-25": {"lr": 1059, "dt": 855, "knn": 1167},
    "2026-12-28": {"lr": 1196, "dt": 855, "knn": 1246},
    "2026-12-29": {"lr": 1388, "dt": 1346, "knn": 1345},
    "2026-12-30": {"lr": 1293, "dt": 1346, "knn": 1294},
    "2026-12-31": {"lr": 1181, "dt": 1255, "knn": 1363},
}
METRICS_DEFAULT = {
    "linear_regression": {"mae": 44.82, "rmse": 57.09}, "knn": {"mae": 63.85, "rmse": 67.05},
    "decision_tree": {"mae": 150.13, "rmse": 185.19}}
EXCLUDED_FEATURES = ["est_plate_waste_pct"]
LR_BAND = 55
ACTIONS = ("approve_estimate", "approve_revised", "confirm_manual")


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.bench = copy.deepcopy(BENCH_DEFAULT)
        self.metrics = copy.deepcopy(METRICS_DEFAULT)
        self.source = "Seeded Orange benchmark (default)"
        self.kill_switch = False
        self.log = []


STATE = State()


def reset_state():
    with STATE.lock:
        STATE.reset()


def actuals():
    con = get_conn()
    try:
        return {r["date"]: r["target_portions"] for r in con.execute("SELECT date, target_portions FROM canteen_records ORDER BY date")}
    finally:
        con.close()


def split_info():
    n = len(actuals())
    train = sum(1 for d in actuals() if d <= TRAIN_RANGE[1])
    test = n - train
    return {"train_range": "Dec 1–24", "train_days": train, "train_pct": round(100 * train / n, 1),
            "test_range": "Dec 25–31", "test_days": test, "test_pct": round(100 * test / n, 1),
            "chronological_split": True, "excluded_features": EXCLUDED_FEATURES,
            "note": "est_plate_waste_pct is a post-meal outcome (Meta only): excluded from features to prevent leakage."}


def review_range(date, model):
    row = STATE.bench[date]
    if model == "linear_regression":
        return {"low": row["lr"] - LR_BAND, "high": row["lr"] + LR_BAND, "basis": f"Linear Regression ±{LR_BAND} portions"}
    vals = [row["lr"], row["dt"], row["knn"]]
    return {"low": min(vals), "high": max(vals), "basis": "min–max across the three models"}


def forecast_payload(date=None, model="linear_regression"):
    act = actuals()
    series = {"dates": list(act), "actual": list(act.values()),
              **{m: [STATE.bench.get(d, {}).get(k) for d in act] for m, k in KEYS.items()}}
    out = {"demo_only": True, "disclaimer": "DEMO ONLY – synthetic data pipeline demonstration. Not a real campus forecast or food order.",
           "illustrative_range_note": "Illustrative review range – not a statistical confidence interval.",
           "kill_switch": STATE.kill_switch, "source": STATE.source, "split": split_info(),
           "metrics": STATE.metrics, "models": MODELS, "test_dates": TEST_DATES, "series": series}
    if date:
        key = date.isoformat() if hasattr(date, "isoformat") else date
        if key in STATE.bench:
            v = STATE.bench[key]
            out["selected"] = {"date": key, "model": model, "actual": act.get(key), "forecast": v[KEYS[model]],
                               "all_models": {m: v[k] for m, k in KEYS.items()}, "review_range": review_range(key, model)}
    return out


# ---------- Orange CSV bridge ----------
_TYPES = {"continuous", "discrete", "string", "time", "c", "d", "s", "t", "text", "numeric"}
_FLAGS = {"", "meta", "class", "feature", "ignore", "m", "c", "i", "f", "-"}


def _model_key(header):
    h = header.lower()
    if "linear" in h or "ridge" in h:
        return "lr"
    if "tree" in h:
        return "dt"
    if "knn" in h or "nearest" in h:
        return "knn"
    return None


def _parse_date(s):
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s[:10] if fmt == "%Y-%m-%d" else s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def _num(s):
    m = re.match(r"\s*(-?\d+(?:[.,]\d+)?)", s or "")
    return round(float(m.group(1).replace(",", "."))) if m else None


def parse_orange_csv(text):
    """Supports 1-row headers and Orange's 3-row header (names / types / continuous-meta-class flags)."""
    text = text.lstrip("\ufeff")
    first = text.splitlines()[0] if text.strip() else ""
    delim = max([",", "\t", ";"], key=first.count)
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delim) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise ValueError("CSV has no data rows")
    header, body, fmt = [h.strip() for h in rows[0]], rows[1:], "1-row header"
    if len(rows) >= 3 and all(c.strip().lower() in _TYPES for c in rows[1]) and all(c.strip().lower() in _FLAGS for c in rows[2]):
        body, fmt = rows[3:], "Orange 3-row header"
    date_col = next((i for i, h in enumerate(header) if h.lower() in ("date", "datum") or "date" in h.lower()), None)
    model_cols = {i: _model_key(h) for i, h in enumerate(header) if _model_key(h)}
    if date_col is None or not model_cols:
        raise ValueError("CSV needs a 'date' column and at least one of: Linear Regression, Tree, kNN prediction columns")
    valid = set(actuals())
    updates, skipped = {}, []
    for r in body:
        if len(r) <= date_col:
            continue
        d = _parse_date(r[date_col])
        if d not in valid:
            skipped.append(r[date_col])
            continue
        for i, key in model_cols.items():
            v = _num(r[i]) if i < len(r) else None
            if v is not None and 0 < v <= 100000:
                updates.setdefault(d, {})[key] = v
    if not updates:
        raise ValueError("No usable rows: dates must match the 23 seeded business days")
    return {"format": fmt, "updates": updates, "skipped": skipped, "models": sorted(set(model_cols.values()))}


def apply_upload(parsed):
    act = actuals()
    with STATE.lock:
        for d, vals in parsed["updates"].items():
            STATE.bench.setdefault(d, {"lr": None, "dt": None, "knn": None}).update(vals)
        for m, k in KEYS.items():
            errs = [STATE.bench[d][k] - act[d] for d in TEST_DATES if STATE.bench.get(d, {}).get(k) is not None]
            if len(errs) == len(TEST_DATES) and k in parsed["models"]:
                STATE.metrics[m] = {"mae": round(sum(abs(e) for e in errs) / len(errs), 2),
                                    "rmse": round((sum(e * e for e in errs) / len(errs)) ** 0.5, 2)}
        STATE.source = f"Uploaded Orange CSV ({parsed['format']}), metrics recomputed from uploaded predictions"
    return STATE.source


# ---------- HITL ----------
def set_kill_switch(active, confirmed):
    with STATE.lock:
        if not active and not confirmed:
            raise PermissionError("Safety-check confirmation is required before restoring AI review")
        STATE.kill_switch = active
        STATE.log.append({"date": "", "action": "kill_switch_on" if active else "kill_switch_off_restored", "portions": 0,
                          "reason": "AI recommendations disabled; manual mode" if active else "Safety check confirmed"})
        return STATE.kill_switch


def record_decision(d):
    with STATE.lock:
        entry = {"date": d["date"], "action": d["action"], "portions": d["portions"], "reason": d["reason"]}
        STATE.log.append(entry)
        return entry


def log_csv():
    def safe(v):
        v = str(v)
        return "'" + v if v[:1] in "=+-@\t\r" else v  # CSV formula-injection guard
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "action", "portions", "reason"])
    for e in STATE.log:
        w.writerow([safe(e[k]) for k in ("date", "action", "portions", "reason")])
    return buf.getvalue()


def manual_menu():
    con = get_conn()
    try:
        return [dict(r) for r in con.execute(
            "SELECT date, day_of_week, soup, soup_kcal, main_dish, main_kcal, vegetarian_dish, veg_kcal, side_dish, side_kcal, "
            "dessert_extra, extra_kcal FROM canteen_records ORDER BY date")]
    finally:
        con.close()
