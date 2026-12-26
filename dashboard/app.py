"""Zippto Night Owl dashboard (Streamlit). Run: streamlit run dashboard/app.py"""
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
BANDS = ["Night 00-04", "Early 04-07", "Morning 07-12", "Afternoon 12-17", "Evening 17-22", "Late 22-24"]


@st.cache_data
def load():
    return pd.read_parquet(Path(__file__).parent / "orders_dash.parquet")


df = load()
st.title("Zippto Night Owl: are night orders worth it?")
st.caption("Cleaned delivered orders, IST. Margin = 22% x (GMV - discount) + delivery fee - rider - packaging - night store cost "
           "(store cost spread over night orders of each city-week, incl. empty store-nights). Launch = week 9 (28 Sep).")

with st.sidebar:
    st.header("Filters")
    scope = st.radio("Period", ["Since launch (wk 9-16)", "All 16 weeks"], index=0)
    cities = st.multiselect("City", sorted(df.city.unique()), default=sorted(df.city.unique()))
    bands = st.multiselect("Hour band", BANDS, default=BANDS)
    wk = st.slider("Week", 1, 16, (9, 16) if scope.startswith("Since") else (1, 16))
    groups = st.multiselect("Experiment group", ["free_delivery", "control"], default=["free_delivery", "control"])
    st.caption("Experiment groups only apply to night orders' fee; every customer is in one group.")

f = df[df.city.isin(cities) & df.band.isin(bands) & df.week.between(*wk) & df.experiment_group.isin(groups)]
if scope.startswith("Since"):
    f = f[f.since_launch == 1]


def kpis(d):
    if len(d) == 0:
        return dict(orders=0, gmv=0, aov=0, margin=0, repeat=float("nan"), ontime=float("nan"))
    c = d.groupby("customer_id", observed=True).size()
    return dict(orders=len(d), gmv=d.gmv.sum(), aov=d.gmv.mean(), margin=d.margin.mean(),
                repeat=(c >= 2).mean() * 100, ontime=d.on_time.mean() * 100)


k = kpis(f)
c = st.columns(6)
c[0].metric("Orders", f"{k['orders']:,}")
c[1].metric("GMV (INR)", f"{k['gmv']/1e6:,.2f}M")
c[2].metric("AOV", f"{k['aov']:,.0f}")
c[3].metric("Margin / order", f"{k['margin']:,.1f}")
c[4].metric("Repeat rate (2+ orders)", f"{k['repeat']:.1f}%")
c[5].metric("On-time %", f"{k['ontime']:.1f}%")

t1, t2, t3, t4, t5 = st.tabs(["Overview", "Hour x city drill-down", "Store drill-down", "Experiment", "Ask the data"])

with t1:
    a, b = st.columns(2)
    w = f.groupby(["week", f.is_night.map({1: "night", 0: "day"})], observed=True).agg(
        orders=("gmv", "size"), margin=("margin", "mean")).reset_index().rename(columns={"is_night": "period", "level_1": "period"})
    w.columns = ["week", "period", "orders", "margin"]
    a.plotly_chart(px.line(w, x="week", y="orders", color="period", markers=True, title="Orders per week"), width="stretch")
    b.plotly_chart(px.line(w, x="week", y="margin", color="period", markers=True, title="Margin per order (INR) per week"), width="stretch")
    bb = f.groupby("band", observed=True).agg(orders=("gmv", "size"), aov=("gmv", "mean"), margin=("margin", "mean"),
                                              ontime=("on_time", "mean")).reindex(BANDS).dropna().reset_index()
    bb["ontime"] = (bb.ontime * 100).round(1)
    st.plotly_chart(px.bar(bb, x="band", y="margin", title="Margin per order by hour band (INR)", color="margin",
                           color_continuous_scale="RdYlGn", color_continuous_midpoint=0), width="stretch")
    st.dataframe(bb.round(1), hide_index=True)

with t2:
    h = f.groupby(["city", "hour_ist"], observed=True).agg(orders=("gmv", "size"), margin=("margin", "mean")).reset_index()
    st.plotly_chart(px.density_heatmap(h, x="hour_ist", y="city", z="margin", histfunc="avg", nbinsx=24,
                                       color_continuous_scale="RdYlGn", color_continuous_midpoint=0,
                                       title="Margin per order by city x IST hour"), width="stretch")
    pick = st.selectbox("Drill into a city", sorted(f.city.unique()) if len(f) else [])
    if pick:
        d = f[f.city == pick]
        hh = d.groupby("hour_ist").agg(orders=("gmv", "size"), aov=("gmv", "mean"), margin=("margin", "mean"),
                                       ontime=("on_time", "mean")).reset_index()
        hh["ontime"] = (hh.ontime * 100).round(1)
        st.plotly_chart(px.bar(hh, x="hour_ist", y="orders", title=f"{pick}: orders by hour"), width="stretch")
        st.dataframe(hh.round(1), hide_index=True)

with t3:
    s = f.groupby(["city", "store_id"], observed=True).agg(orders=("gmv", "size"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
                                                           margin=("margin", "mean"), ontime=("on_time", "mean")).reset_index()
    s = s[s.orders > 0]
    s["ontime"] = (s.ontime * 100).round(1)
    st.dataframe(s.sort_values("margin").round(1), hide_index=True)

with t4:
    e = df[(df.since_launch == 1) & (df.is_night == 1) & df.city.isin(cities) & df.week.between(*wk)]
    users = df[df.experiment_group.isin(["free_delivery", "control"])].drop_duplicates("customer_id").set_index("customer_id")
    users = users[users.city.isin(cities)]
    sizes = users.experiment_group.value_counts()
    wkly = e.groupby(["week", "experiment_group"], observed=True).size().unstack(fill_value=0)
    for g in ["free_delivery", "control"]:
        wkly[g] = wkly.get(g, 0) / max(sizes.get(g, 1), 1)
    wkly["lift_pct"] = (wkly.free_delivery / wkly.control - 1) * 100
    st.caption("Night orders per assigned user (assignment is by customer; city = order city). Lift fades by week 16 (novelty effect).")
    x = wkly.reset_index().melt("week", ["free_delivery", "control"], var_name="group", value_name="night_orders_per_user")
    a, b = st.columns(2)
    a.plotly_chart(px.line(x, x="week", y="night_orders_per_user", color="group", markers=True), width="stretch")
    b.plotly_chart(px.bar(wkly.reset_index(), x="week", y="lift_pct", title="Weekly lift %"), width="stretch")
    m = e.groupby("experiment_group", observed=True).agg(orders=("gmv", "size"), aov=("gmv", "mean"), fee=("delivery_fee", "mean"),
                                                         var_margin=("var_margin", "mean")).reset_index()
    st.dataframe(m.round(2), hide_index=True)

with t5:
    import os
    import chat
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY")
    except Exception:
        key = None
    key = key or os.environ.get("ANTHROPIC_API_KEY")
    st.caption("Ask in plain English, e.g. 'Which city loses the most per night order?' or 'Compare on-time % by hour band since launch'. "
               + ("Claude writes read-only SQL on the full cleaned dataset (ignores the sidebar filters)." if key else
                  "Free mode (no LLM): questions are parsed into SQL by rules - name a metric (orders, GMV, AOV, margin, on-time, refund rate, repeat rate), a split (by city / hour band / week / group / night vs day) and filters."))
    if "chat" not in st.session_state:
        st.session_state.chat = []
    for m in st.session_state.chat:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("sql"):
                with st.expander("SQL used"):
                    st.code("\n\n".join(m["sql"]), language="sql")
    if prompt := st.chat_input("Ask the data..."):
        st.session_state.chat.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            try:
                con = st.cache_resource(chat.get_con)()
                if key:
                    text, sqls = chat.llm_answer(con, prompt, st.session_state.chat[:-1], key)
                else:
                    text, sqls = chat.fallback_answer(prompt, con)
            except Exception as e:
                text, sqls = f"Sorry, that failed: {e}", []
            st.markdown(text)
            if sqls:
                with st.expander("SQL used"):
                    st.code("\n\n".join(sqls), language="sql")
        st.session_state.chat.append({"role": "assistant", "content": text, "sql": sqls})
