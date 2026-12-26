"""'Ask the data' chat: Claude writes read-only SQL over the cleaned orders table, runs it, and explains the result.
Without an API key it falls back to keyword matching against the 12 pre-computed answers (no LLM)."""
import json, os, re, sqlite3
from pathlib import Path
import pandas as pd

HERE = Path(__file__).parent
MODEL = "claude-sonnet-5-5"
MAX_ROWS = 50

SCHEMA = """Table `orders` (one row per cleaned DELIVERED order, timestamps already IST, test orders/duplicates removed):
order_id, customer_id, city (Bengaluru|Mumbai|Gurugram|Hyderabad), store_id, week (1-16; launch = week 9),
hour_ist (0-23), band (Night 00-04|Early 04-07|Morning 07-12|Afternoon 12-17|Evening 17-22|Late 22-24),
is_night (1 if hour 0-3), since_launch (1 if on/after 28 Sep 2026 IST), experiment_group (free_delivery|control),
gmv, discount, delivery_fee, refund_gmv (positive INR refunded for that order, 0 if none),
net_rev (=0.22*(gmv-discount)+delivery_fee), rider_cost, var_margin (=net_rev-rider_cost-7 packaging),
store_cost_alloc (night store cost allocated to this night order), margin (=var_margin-store_cost_alloc; margin per order = AVG(margin)),
on_time (1 if delivered within promised minutes).
Definitions: net GMV = SUM(gmv)-SUM(refund_gmv); refund rate = SUM(refund_gmv)/SUM(gmv); repeat rate = share of customers with >=2 orders in the filtered set.
Unless the user says otherwise, 'since launch' questions filter since_launch=1. SQLite dialect. Read-only SELECT only."""

SYSTEM = f"""You are a data analyst assistant for the Zippto Night Owl project (midnight-4 AM grocery delivery, 4 Indian cities).
Answer questions by calling run_sql, then explain the result in 2-4 plain sentences with the key numbers (INR). State any assumption.
If the question cannot be answered from the table, say so. Never invent numbers.
{SCHEMA}"""

TOOL = {"name": "run_sql", "description": "Run one read-only SQLite SELECT on table orders. Returns up to 50 rows.",
        "input_schema": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}

_FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|replace|vacuum|reindex)\b", re.I)


def safe_sql(sql: str) -> str:
    s = sql.strip().rstrip(";")
    if ";" in s or not re.match(r"^(select|with)\b", s, re.I) or _FORBIDDEN.search(s):
        raise ValueError("Only a single read-only SELECT is allowed.")
    return s


def get_con() -> sqlite3.Connection:
    df = pd.read_parquet(HERE / "orders_dash.parquet")
    for c in df.select_dtypes("category").columns:
        df[c] = df[c].astype(str)
    con = sqlite3.connect(":memory:", check_same_thread=False)
    df.to_sql("orders", con, index=False)
    con.execute("PRAGMA query_only = ON")
    return con


def run_sql(con, sql: str) -> pd.DataFrame:
    return pd.read_sql_query(safe_sql(sql), con).head(MAX_ROWS)


def llm_answer(con, question: str, history, api_key: str):
    """Returns (answer_text, [sql queries used])."""
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)
    msgs = [{"role": m["role"], "content": m["content"]} for m in history[-6:]] + [{"role": "user", "content": question}]
    used = []
    for _ in range(5):
        r = client.messages.create(model=MODEL, max_tokens=1200, system=SYSTEM, tools=[TOOL], messages=msgs)
        if r.stop_reason != "tool_use":
            return "".join(b.text for b in r.content if b.type == "text"), used
        msgs.append({"role": "assistant", "content": r.content})
        results = []
        for b in r.content:
            if b.type == "tool_use":
                sql = b.input.get("sql", "")
                used.append(sql)
                try:
                    out = run_sql(con, sql).to_csv(index=False)
                except Exception as e:  # report the error back so the model can fix its SQL
                    out = f"ERROR: {e}"
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
        msgs.append({"role": "user", "content": results})
    return "I could not finish the analysis within the step limit; try a more specific question.", used


# ---------------- offline fallback: the 12 pre-computed answers ----------------
_KEYS = [
    ("q01_delivered_orders", ["delivered orders", "how many orders", "orders after cleaning"]),
    ("q02_net_gmv_by_city", ["net gmv", "gmv by city", "rank", "which city has the most gmv"]),
    ("q03_night_order_share", ["share of orders", "night share", "% of orders", "share of night"]),
    ("q04_aov", ["aov", "average order value", "basket"]),
    ("q05_on_time", ["on-time", "on time", "late", "punctual"]),
    ("q06_contribution_margin", ["contribution margin", "margin per order", "profit", "burn", "unit economics"]),
    ("q07_city_night_cm", ["most negative", "worst city", "which city", "city margin", "city night"]),
    ("q08_night_repeat_rate", ["repeat", "habit", "retention"]),
    ("q09_refund_rate", ["refund"]),
    ("q10_duplicates_removed", ["duplicate"]),
    ("q11_utc_rows", ["utc", "timestamp", "timezone"]),
    ("q12_experiment", ["experiment", "free delivery", "free-delivery", "lift", "control", "ab test", "a/b"]),
]


# ---------------- free, key-less engine: question -> SQL by parsing metric / grouping / filters ----------------
_METRICS = [  # (keywords, label, SQL expression)
    (["net gmv"], "net GMV (INR)", "CAST(ROUND(SUM(gmv)-SUM(refund_gmv),0) AS INTEGER)"),
    (["refund"], "refund rate %", "ROUND(100.0*SUM(refund_gmv)/SUM(gmv),2)"),
    (["on-time", "on time", "punctual", "late"], "on-time %", "ROUND(100.0*AVG(on_time),2)"),
    (["margin", "profit", "contribution", "burn", "lose", "loses", "loss"], "contribution margin per order (INR)", "ROUND(AVG(margin),2)"),
    (["aov", "average order value", "basket", "order value"], "AOV (INR)", "ROUND(AVG(gmv),2)"),
    (["gmv", "revenue", "sales"], "GMV (INR)", "CAST(ROUND(SUM(gmv),0) AS INTEGER)"),
    (["share"], "night share of orders %", "ROUND(100.0*AVG(is_night),2)"),
    (["rider cost"], "avg rider cost (INR)", "ROUND(AVG(rider_cost),2)"),
    (["delivery fee"], "avg delivery fee (INR)", "ROUND(AVG(delivery_fee),2)"),
    (["how many", "orders", "count", "volume", "number of"], "orders", "COUNT(*)"),
]
_CITIES = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "mumbai": "Mumbai", "bombay": "Mumbai",
           "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
_BANDS = {"early": "Early 04-07", "morning": "Morning 07-12", "afternoon": "Afternoon 12-17", "evening": "Evening 17-22", "late": "Late 22-24"}
_PERIOD = "CASE WHEN is_night=1 THEN 'night' ELSE 'day' END"


def rule_based(question: str):
    """Returns (markdown, [sql]) or None when no metric is recognised."""
    q = " " + question.lower().replace("?", " ").replace(",", " ") + " "
    repeat = any(w in q for w in ["repeat", "2 or more", "two or more", "habit"])
    metric = None
    if repeat:
        metric = ("repeat rate % (customers with 2+ orders)", None)
    else:
        for kws, label, expr in _METRICS:
            if any(k in q for k in kws):
                metric = (label, expr)
                break
    if metric is None:
        return None
    dims, notes = [], []
    if any(w in q for w in ["by city", "per city", "each city", "which city", "by cities", "across cities", "city wise", "city-wise"]):
        dims.append(("city", "city"))
    if any(w in q for w in ["night vs day", "night and day", "day vs night", "night or day", "day and night", "night versus day", "night compared"]):
        dims.append((_PERIOD, "period"))
    if any(w in q for w in ["hour band", "by band", "time band", "per band", "each band"]):
        dims.append(("band", "band"))
    elif any(w in q for w in ["by hour", "per hour", "each hour", "hourly", "hour of day", "which hour"]):
        dims.append(("hour_ist", "hour_ist"))
    if any(w in q for w in ["by week", "per week", "weekly", "each week", "week by week", "week-wise", "trend"]):
        dims.append(("week", "week"))
    if any(w in q for w in ["by group", "per group", "experiment group", "free delivery vs", "vs control", "versus control", "free_delivery vs", "both groups", "each group", "by arm"]):
        dims.append(("experiment_group", "experiment_group"))
    if any(w in q for w in ["by store", "per store", "each store", "which store"]):
        dims.append(("store_id", "store_id"))
    where = []
    all_time = any(w in q for w in ["all 16 weeks", "all time", "overall", "pre-launch", "before launch", "16 weeks", "entire"]) or any(d[1] == "week" for d in dims)
    if not all_time:
        where.append("since_launch=1"); notes.append("since launch (28 Sep)")
    else:
        notes.append("all 16 weeks")
    cs = sorted({v for k, v in _CITIES.items() if f" {k} " in q})
    if cs and not any(d[1] == "city" for d in dims):
        where.append("city IN (" + ",".join(f"'{c}'" for c in cs) + ")"); notes.append("city: " + ", ".join(cs))
    elif cs:
        where.append("city IN (" + ",".join(f"'{c}'" for c in cs) + ")")
    has_period_dim = any(d[1] in ("period", "band", "hour_ist") for d in dims)
    if not has_period_dim:
        if " night" in q and not any(w in q for w in [" day ", "daytime"]) and "share" not in q:
            where.append("is_night=1"); notes.append("night orders")
        elif any(w in q for w in [" day ", "daytime", "day orders"]) and " night" not in q:
            where.append("is_night=0"); notes.append("day orders")
        for k, v in _BANDS.items():
            if f" {k} " in q or f" {k}-" in q:
                where.append(f"band='{v}'"); notes.append(v)
                break
    if "free delivery" in q and not any(d[1] == "experiment_group" for d in dims) and "vs" not in q and "lift" not in q:
        where.append("experiment_group='free_delivery'"); notes.append("free_delivery group")
    if " control" in q and not any(d[1] == "experiment_group" for d in dims) and " vs " not in q and "versus" not in q:
        where.append("experiment_group='control'"); notes.append("control group")
    wsql = (" WHERE " + " AND ".join(where)) if where else ""
    gsel = ", ".join(f"{e} AS {a}" for e, a in dims)
    gby = ", ".join(a for _, a in dims)
    if metric[1] is None:  # repeat rate: share of customers with 2+ orders in the filtered set
        inner = f"SELECT {gsel + ', ' if dims else ''}customer_id, COUNT(*) AS n FROM orders{wsql} GROUP BY {gby + ', ' if dims else ''}customer_id"
        sql = (f"SELECT {gby + ', ' if dims else ''}COUNT(*) AS customers, ROUND(100.0*SUM(n>=2)/COUNT(*),2) AS \"{metric[0]}\" "
               f"FROM ({inner}){(' GROUP BY ' + gby) if dims else ''}")
        desc = "customers with 2+ orders"
    else:
        extra = "" if metric[0] == "orders" else "COUNT(*) AS orders, "
        sql = f"SELECT {gsel + ', ' if dims else ''}{extra}{metric[1]} AS \"{metric[0]}\" FROM orders{wsql}{(' GROUP BY ' + gby) if dims else ''}"
        desc = metric[0]
    if dims:
        asc = any(w in q for w in ["lowest", "worst", "least", "most negative", "loses", "lose", "smallest", "burn", "bottom"])
        order_col = f'"{metric[0]}"'
        sql += f" ORDER BY {order_col} {'ASC' if asc else 'DESC'}" if not any(d[1] in ('week', 'hour_ist', 'band') for d in dims) else f" ORDER BY {gby}"
    return sql, desc, notes


def rule_answer(con, question: str):
    r = rule_based(question)
    if r is None:
        return None
    sql, desc, notes = r
    df = pd.read_sql_query(safe_sql(sql), con).head(MAX_ROWS)
    text = f"**{desc}**, " + "; ".join(notes) + ":\n\n" + df.to_markdown(index=False)
    return text, [sql]


def fallback_answer(question: str, con=None):
    if con is not None:
        try:
            res = rule_answer(con, question)
            if res:
                return res
        except Exception:
            pass
    return _keyword_fallback(question)


def _keyword_fallback(question: str):
    ans = json.loads((HERE / "answers.json").read_text())
    q = question.lower()
    hits = [k for k, kws in _KEYS if any(w in q for w in kws)]
    if not hits:
        return ("I couldn't map that to a metric. Try: 'contribution margin per order by city for night orders', 'on-time % by hour band', "
                "'refund rate night vs day', 'orders per week free delivery vs control', 'repeat rate by city'. "
                "Metrics: orders, GMV, net GMV, AOV, margin, on-time %, refund rate, repeat rate, night share."), []
    out = []
    for k in hits[:2]:
        out.append(f"**{k}**\n\n" + pd.DataFrame(ans[k]).to_markdown(index=False))
    if "q12_experiment" in hits:
        out.append(f"Lift: **{ans['q12_lift_pct']}%**")
    return "\n\n".join(out), []
