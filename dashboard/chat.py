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


def fallback_answer(question: str):
    ans = json.loads((HERE / "answers.json").read_text())
    q = question.lower()
    hits = [k for k, kws in _KEYS if any(w in q for w in kws)]
    if not hits:
        return ("Offline mode (no API key): I can answer the 12 project questions by keyword, e.g. 'refund rate', "
                "'night repeat rate', 'contribution margin', 'experiment lift'. Add an ANTHROPIC_API_KEY secret for free-form questions."), []
    out = []
    for k in hits[:2]:
        out.append(f"**{k}**\n\n" + pd.DataFrame(ans[k]).to_markdown(index=False))
    if "q12_experiment" in hits:
        out.append(f"Lift: **{ans['q12_lift_pct']}%**")
    return "\n\n".join(out), []
