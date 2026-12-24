"""Step 3: data-quality table (M1), unit economics (M2), experiment readout (M4), bonus analyses.
Writes outputs/extended_results.json and outputs/charts/*.png. Run after clean_data.py."""
import json
import numpy as np, pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from config import DATA_DIR, OUT_DIR, COSTS
from clean_data import clean, load_raw, to_ist

RNG = np.random.default_rng(42)
LAUNCH = pd.Timestamp("2026-09-28")
NIGHTS = 56
STORE_COST = COSTS["night_store_cost_per_store_per_night_inr"]
GM, PACK = COSTS["gross_margin_on_goods"], COSTS["packaging_cost_per_order"]
BANDS = [(0, 4, "Night 00-04"), (4, 7, "Early 04-07"), (7, 12, "Morning 07-12"),
         (12, 17, "Afternoon 12-17"), (17, 22, "Evening 17-22"), (22, 24, "Late 22-24")]
(OUT_DIR / "charts").mkdir(parents=True, exist_ok=True)


def band(h):
    for lo, hi, n in BANDS:
        if lo <= h < hi:
            return n


def prep():
    orders, refunds, log = clean()
    orders = orders.merge(refunds, on="order_id", how="left")
    orders["refund_gmv"] = orders["refund_gmv"].fillna(0.0)
    rc = pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
    orders["rider_cost"] = orders["hour_ist"].map(rc)
    orders["net_rev"] = GM * (orders.gmv - orders.discount) + orders.delivery_fee
    orders["var_margin"] = orders.net_rev - orders.rider_cost - PACK
    orders["band"] = orders.hour_ist.map(band)
    orders["ts"] = pd.to_datetime(orders.created_at_ist)
    orders["week"] = ((orders.ts.dt.normalize() - LAUNCH).dt.days // 7 + 9)  # week 9 = launch week
    orders["on_time"] = (orders.delivered_minutes <= orders.promised_minutes).astype(int)
    a = pd.read_csv(DATA_DIR / "experiment_assignment.csv")
    c = pd.read_csv(DATA_DIR / "customers.csv").rename(columns={"city": "cust_city"})
    orders = orders.merge(a[["customer_id", "experiment_group"]], on="customer_id", how="left")
    return orders, a.merge(c, on="customer_id"), log


def data_quality(log):
    raw = load_raw()
    ist = to_ist(raw)
    naive = pd.to_datetime(raw.created_at.str.replace("T", " ").str.replace("Z", "", regex=False))
    utc = raw.source_system.eq("legacy_pos")
    mis = ((naive.dt.hour < 4) != (ist.dt.hour < 4))[utc].sum()
    canon = {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
    rows = [
        ("Duplicate order rows (same order_id in app + legacy_pos)", log["duplicate_rows_removed"], "keep 1 row per order_id (app row)", f"{log['raw_rows']:,} -> {log['raw_rows']-log['duplicate_rows_removed']:,} rows"),
        ("UTC timestamps mixed with IST (legacy_pos 'Z')", log["raw_rows_utc_timestamps"], "+5:30 to convert to IST", f"{int(mis):,} UTC rows would flip night/day if left as-is"),
        ("Non-canonical city spellings (13 spellings)", int((~raw.city.isin(canon)).sum()), "mapped to 4 cities", "13 -> 4 distinct cities"),
        ("Test orders (is_test, C_TEST_QA, T* ids)", int(raw.is_test.sum()), "dropped (900 remain after dedup)", f"{int(raw.is_test.sum())} -> 0"),
        ("Refunds stored as negative '-R' rows", int(raw.status.eq("REFUNDED").sum()), "linked to original order_id; kept out of order counts; netted in GMV", f"{log['refund_rows']:,} unique refund rows after dedup"),
        ("Cancelled orders", int(raw.status.eq("CANCELLED").sum()), "excluded (not delivered)", f"{log['cancelled_rows_removed']:,} after dedup"),
    ]
    df = pd.DataFrame(rows, columns=["issue", "rows_affected_raw", "fix", "before_after"])
    waterfall = {"raw rows": log["raw_rows"],
                 "- duplicates": log["duplicate_rows_removed"],
                 "- test orders": log["test_rows_removed_after_dedup"],
                 "- refund rows (moved to refunds table)": log["refund_rows"],
                 "- cancelled": log["cancelled_rows_removed"],
                 "= delivered orders": log["delivered_orders_clean"]}
    assert log["raw_rows"] - log["duplicate_rows_removed"] - log["test_rows_removed_after_dedup"] - log["refund_rows"] - log["cancelled_rows_removed"] == log["delivered_orders_clean"]
    return df.to_dict("records"), waterfall


def unit_economics(o):
    s = o[o.since_launch == 1]
    stores = pd.read_csv(DATA_DIR / "stores.csv")
    sc = stores[stores.night_enabled].groupby("city").size() * NIGHTS * STORE_COST
    res = {"store_cost_by_city": sc.to_dict(), "store_cost_total": float(sc.sum())}
    g = s.groupby(["city", "band"]).agg(orders=("gmv", "size"), var_margin=("var_margin", "sum")).reset_index()
    g["store_cost"] = np.where(g.band == "Night 00-04", g.city.map(sc), 0.0)
    g["cm_per_order"] = (g.var_margin - g.store_cost) / g.orders
    res["by_city_band"] = g.round(2).to_dict("records")
    b = s.groupby("band").agg(orders=("gmv", "size"), gmv=("gmv", "mean"), net_rev=("net_rev", "mean"),
                              rider=("rider_cost", "mean"), var_margin=("var_margin", "mean")).reset_index()
    b["store"] = np.where(b.band == "Night 00-04", sc.sum() / b.orders, 0.0)
    b["cm_per_order"] = b.var_margin - b.store
    res["by_band"] = b.round(2).to_dict("records")
    hr = s[s.is_night == 1].groupby("hour_ist").agg(orders=("gmv", "size"), var_margin=("var_margin", "mean")).reset_index()
    res["night_by_hour"] = hr.round(2).to_dict("records")
    n = s[s.is_night == 1]
    # break-even: orders per store-night needed for fixed cost to be covered at current variable margin
    vm = n.var_margin.mean()
    res["night_var_margin_per_order"] = round(float(vm), 2)
    res["night_orders_per_store_night"] = round(len(n) / (16 * NIGHTS), 1)
    res["breakeven_orders_per_store_night"] = round(STORE_COST / vm, 1)
    # same but excluding free-delivery group effect (control only, fee 25)
    c = n[n.experiment_group == "control"]
    res["night_var_margin_control"] = round(float(c.var_margin.mean()), 2)
    res["breakeven_control_orders_per_store_night"] = round(STORE_COST / c.var_margin.mean(), 1)
    # sensitivity: net refunds out of revenue (clawback of 22% margin on refunded GMV)
    sr = s.assign(vm_ref=s.var_margin - GM * s.refund_gmv)
    for k, d in sr.groupby("is_night"):
        tot = d.vm_ref.sum() - (sc.sum() if k == 1 else 0)
        res[f"cm_refund_adjusted_{'night' if k else 'day'}"] = round(float(tot / len(d)), 2)
    # sensitivity: 57 nights (include the 23 Nov night)
    nn = s[s.is_night == 1]
    res["cm_night_57_nights"] = round(float((nn.var_margin.sum() - sc.sum() / NIGHTS * 57) / len(nn)), 2)
    return res


def lift_ci(x, y, n_boot=2000):
    """% lift of mean(x)/mean(y)-1 with bootstrap CI over users."""
    est = x.mean() / y.mean() - 1
    bs = []
    for _ in range(n_boot):
        bs.append(RNG.choice(x, len(x)).mean() / RNG.choice(y, len(y)).mean() - 1)
    return est * 100, *(np.percentile(bs, [2.5, 97.5]) * 100)


def diff_ci(x, y):
    d = x.mean() - y.mean()
    se = np.sqrt(x.var(ddof=1) / len(x) + y.var(ddof=1) / len(y))
    return d, d - 1.96 * se, d + 1.96 * se, 2 * (1 - stats.norm.cdf(abs(d / se)))


def experiment(o, assign):
    s = o[o.since_launch == 1]
    pre = o[o.since_launch == 0]
    res = {}
    # --- randomisation checks
    g = assign.experiment_group.value_counts()
    res["group_sizes"] = g.to_dict()
    res["srm_pvalue_50_50"] = float(stats.chisquare(g.values).pvalue)
    ct = pd.crosstab(assign.cust_city, assign.experiment_group)
    res["city_balance_chi2_p"] = float(stats.chi2_contingency(ct)[1])
    sd = pd.to_datetime(assign.signup_date)
    res["signup_date_ttest_p"] = float(stats.ttest_ind(sd[assign.experiment_group == "free_delivery"].astype("int64"),
                                                      sd[assign.experiment_group == "control"].astype("int64"))[1])
    pre_cnt = pre.groupby("customer_id").size().reindex(assign.customer_id, fill_value=0).values
    pre_cnt = pd.Series(pre_cnt, index=assign.customer_id.values)
    fg = assign.set_index("customer_id").experiment_group
    pf, pc = pre_cnt[fg[pre_cnt.index] == "free_delivery"], pre_cnt[fg[pre_cnt.index] == "control"]
    res["pre_launch_orders_per_user"] = {"free_delivery": round(float(pf.mean()), 4), "control": round(float(pc.mean()), 4),
                                         "p": float(stats.ttest_ind(pf, pc, equal_var=False)[1])}
    # --- outcomes per assigned user
    users = assign.set_index("customer_id")
    night = s[s.is_night == 1]
    day = s[s.is_night == 0]

    def per_user(df, col=None):
        sr = df.groupby("customer_id").size() if col is None else df.groupby("customer_id")[col].sum()
        return sr.reindex(users.index, fill_value=0)

    nu = per_user(night)
    X = nu[users.experiment_group == "free_delivery"].values.astype(float)
    Y = nu[users.experiment_group == "control"].values.astype(float)
    d, lo, hi, p = diff_ci(X, Y)
    l, llo, lhi = lift_ci(X, Y)
    res["frequency"] = {"free": X.mean(), "control": Y.mean(), "diff": d, "diff_ci": [lo, hi], "p": p,
                        "lift_pct": l, "lift_ci": [llo, lhi]}
    # conversion: >=1 night order
    cx, cy = (X > 0), (Y > 0)
    p1, p2 = cx.mean(), cy.mean()
    se = np.sqrt(p1 * (1 - p1) / len(cx) + p2 * (1 - p2) / len(cy))
    pooled = (cx.sum() + cy.sum()) / (len(cx) + len(cy))
    z = (p1 - p2) / np.sqrt(pooled * (1 - pooled) * (1 / len(cx) + 1 / len(cy)))
    res["conversion"] = {"free": p1, "control": p2, "diff_pp": (p1 - p2) * 100,
                         "diff_ci_pp": [(p1 - p2 - 1.96 * se) * 100, (p1 - p2 + 1.96 * se) * 100],
                         "lift_pct": (p1 / p2 - 1) * 100, "p": float(2 * (1 - stats.norm.cdf(abs(z))))}
    # orders per converted user (intensity)
    res["orders_per_buyer"] = {"free": X[X > 0].mean(), "control": Y[Y > 0].mean()}
    # AOV (night orders), order-level
    a1 = night[night.experiment_group == "free_delivery"].gmv.values
    a2 = night[night.experiment_group == "control"].gmv.values
    d, lo, hi, p = diff_ci(a1, a2)
    res["aov_night"] = {"free": a1.mean(), "control": a2.mean(), "diff": d, "diff_ci": [lo, hi], "p": p}
    # margin: variable margin per night order, and per assigned user; store cost is fixed (identical across arms)
    m1 = night[night.experiment_group == "free_delivery"].var_margin.values
    m2 = night[night.experiment_group == "control"].var_margin.values
    d, lo, hi, p = diff_ci(m1, m2)
    res["margin_per_night_order"] = {"free": m1.mean(), "control": m2.mean(), "diff": d, "diff_ci": [lo, hi], "p": p}
    mu = per_user(night, "var_margin")
    MX = mu[users.experiment_group == "free_delivery"].values
    MY = mu[users.experiment_group == "control"].values
    d, lo, hi, p = diff_ci(MX, MY)
    n_free = len(MX)
    store_per_user = 16 * NIGHTS * STORE_COST / len(users)
    res["variable_margin_per_assigned_user"] = {"free": MX.mean(), "control": MY.mean(), "diff": d, "diff_ci": [lo, hi], "p": p}
    res["store_cost_per_assigned_user"] = store_per_user
    res["cm_per_assigned_user_after_store_cost"] = {"free": MX.mean() - store_per_user, "control": MY.mean() - store_per_user}
    res["incremental_night_margin_total_free_arm"] = d * n_free
    # day spill-over / cannibalisation
    du = per_user(day)
    DX = du[users.experiment_group == "free_delivery"].values.astype(float)
    DY = du[users.experiment_group == "control"].values.astype(float)
    d, lo, hi, p = diff_ci(DX, DY)
    res["day_orders_per_user"] = {"free": DX.mean(), "control": DY.mean(), "diff": d, "diff_ci": [lo, hi], "p": p}
    # novelty: weekly lift in night orders per assigned user
    wk = []
    for w in range(9, 17):
        nw = night[night.week == w]
        cnt = nw.groupby("customer_id").size().reindex(users.index, fill_value=0)
        x = cnt[users.experiment_group == "free_delivery"].values.astype(float)
        y = cnt[users.experiment_group == "control"].values.astype(float)
        d, lo, hi, p = diff_ci(x, y)
        wk.append({"week": w, "free": x.mean(), "control": y.mean(), "lift_pct": (x.mean() / y.mean() - 1) * 100,
                   "diff_ci": [lo, hi], "p": p})
    res["weekly"] = wk
    lifts = np.array([w["lift_pct"] for w in wk])
    sl = stats.linregress(np.arange(len(lifts)), lifts)
    res["weekly_lift_trend"] = {"slope_pp_per_week": sl.slope, "p": sl.pvalue,
                                "first4_mean": lifts[:4].mean(), "last4_mean": lifts[4:].mean()}
    # novelty alt: share of free-arm night orders from customers' first-ever night order vs repeat
    # chart
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
    ww = [w["week"] for w in wk]
    ax[0].plot(ww, [w["free"] for w in wk], marker="o", label="free delivery")
    ax[0].plot(ww, [w["control"] for w in wk], marker="o", label="control")
    ax[0].set_title("Night orders per assigned user, by week"); ax[0].set_xlabel("week"); ax[0].legend()
    ax[1].bar(ww, lifts, color="#4c78a8"); ax[1].axhline(res["frequency"]["lift_pct"], ls="--", c="k", lw=1)
    ax[1].set_title("Weekly lift % (dashed = overall)"); ax[1].set_xlabel("week")
    plt.tight_layout(); plt.savefig(OUT_DIR / "charts" / "experiment_weekly.png", dpi=160); plt.close()
    return res


def bonus(o, assign):
    s = o[o.since_launch == 1]
    res = {}
    # 1. do night users order more during the day too?
    night_users = set(s[s.is_night == 1].customer_id)
    pre_day = o[(o.since_launch == 0)].groupby("customer_id").size()
    post_day = s[s.is_night == 0].groupby("customer_id").size()
    u = assign[["customer_id", "experiment_group"]].copy()
    u["night_user"] = u.customer_id.isin(night_users)
    u["pre_day_orders"] = u.customer_id.map(pre_day).fillna(0)
    u["post_day_orders"] = u.customer_id.map(post_day).fillna(0)
    u["pre_per_week"], u["post_per_week"] = u.pre_day_orders / 8, u.post_day_orders / 8
    t = u.groupby("night_user")[["pre_per_week", "post_per_week"]].mean()
    res["night_vs_non_night_users_day_orders_per_week"] = t.round(3).reset_index().to_dict("records")
    # difference-in-differences of change (selection-aware: compare each group's own change)
    u["chg"] = u.post_per_week - u.pre_per_week
    a, b = u[u.night_user].chg.values, u[~u.night_user].chg.values
    d, lo, hi, p = diff_ci(a, b)
    res["day_orders_change_night_users_vs_others"] = {"diff_per_week": d, "ci": [lo, hi], "p": p}
    # causal: randomised free-delivery effect on day orders handled in experiment(); repeated here
    # 2. 4-week night demand forecast (weeks 17-20), linear trend on weeks 9-16 with prediction interval
    n = s[(s.is_night == 1) & (s.ts < "2026-11-23")].groupby("week").size()
    x = n.index.values.astype(float); y = n.values.astype(float)
    sl = stats.linregress(x, y)
    xf = np.arange(17, 21)
    resid = y - (sl.intercept + sl.slope * x)
    s_err = np.sqrt((resid ** 2).sum() / (len(x) - 2))
    tq = stats.t.ppf(0.975, len(x) - 2)
    sxx = ((x - x.mean()) ** 2).sum()
    fc = []
    for xi in xf:
        mid = sl.intercept + sl.slope * xi
        pi = tq * s_err * np.sqrt(1 + 1 / len(x) + (xi - x.mean()) ** 2 / sxx)
        fc.append({"week": int(xi), "forecast": mid, "lo": mid - pi, "hi": mid + pi})
    res["weekly_night_orders"] = {int(k): int(v) for k, v in n.items()}
    res["forecast_night_orders"] = fc
    res["forecast_slope_per_week"] = sl.slope
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    ax.plot(n.index, n.values, marker="o", label="actual")
    ax.plot([f["week"] for f in fc], [f["forecast"] for f in fc], marker="o", ls="--", label="forecast")
    ax.fill_between([f["week"] for f in fc], [f["lo"] for f in fc], [f["hi"] for f in fc], alpha=.2)
    ax.set_title("Night orders per week: 4-week forecast (linear trend, 95% PI)"); ax.set_xlabel("week"); ax.legend()
    plt.tight_layout(); plt.savefig(OUT_DIR / "charts" / "night_forecast.png", dpi=160); plt.close()
    return res


def charts_ue(ue):
    b = pd.DataFrame(ue["by_band"])
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.bar(b.band, b.cm_per_order, color=["#d62728" if v < 0 else "#2ca02c" for v in b.cm_per_order])
    ax.set_title("Contribution margin per order by hour band (since launch)"); ax.set_ylabel("INR / order")
    plt.xticks(rotation=20, ha="right"); plt.tight_layout()
    plt.savefig(OUT_DIR / "charts" / "cm_by_band.png", dpi=160); plt.close()
    c = pd.DataFrame(ue["by_city_band"]); c = c[c.band == "Night 00-04"]
    fig, ax = plt.subplots(figsize=(5, 3.2))
    ax.bar(c.city, c.cm_per_order, color="#d62728"); ax.set_title("Night CM per order by city")
    plt.tight_layout(); plt.savefig(OUT_DIR / "charts" / "cm_night_by_city.png", dpi=160); plt.close()


def default(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.bool_):
        return bool(o)
    raise TypeError(type(o))


if __name__ == "__main__":
    o, assign, log = prep()
    dq, wf = data_quality(log)
    ue = unit_economics(o)
    charts_ue(ue)
    ex = experiment(o, assign)
    bn = bonus(o, assign)
    out = {"data_quality": dq, "waterfall": wf, "unit_economics": ue, "experiment": ex, "bonus": bn}
    (OUT_DIR / "extended_results.json").write_text(json.dumps(out, indent=2, default=default))
    print(json.dumps(out, indent=1, default=default))
