"""Step 4: slim cleaned order-level table for the Streamlit dashboard (committed, ~few MB)."""
import numpy as np, pandas as pd
from extended_analysis import prep, STORE_COST
from config import ROOT


def main():
    o, _, _ = prep()
    o["week"] = ((o.ts.dt.normalize() - pd.Timestamp("2026-08-03")).dt.days // 7 + 1).clip(upper=16)  # 23 Nov spill-over -> wk16
    # store cost: 4 night-enabled stores per city x 7 nights x 2300 per week, spread over that city-week's night orders
    n = (o.since_launch == 1) & (o.is_night == 1)
    cw = o[n].groupby(["city", "week"]).size().rename("n_night")
    o = o.join(cw, on=["city", "week"])
    o["store_cost_alloc"] = np.where(n, 4 * 7 * STORE_COST / o.n_night, 0.0)
    o["experiment_group"] = o.experiment_group.fillna("unassigned")
    keep = ["order_id", "customer_id", "city", "store_id", "week", "hour_ist", "band", "is_night", "since_launch",
            "experiment_group", "gmv", "discount", "delivery_fee", "refund_gmv", "net_rev", "rider_cost",
            "var_margin", "store_cost_alloc", "on_time"]
    d = o[keep].copy()
    for c in ["gmv", "discount", "delivery_fee", "refund_gmv", "net_rev", "var_margin", "store_cost_alloc"]:
        d[c] = d[c].astype("float32")
    d["margin"] = d.var_margin - d.store_cost_alloc
    for c in ["city", "store_id", "band", "experiment_group"]:
        d[c] = d[c].astype("category")
    (ROOT / "dashboard").mkdir(exist_ok=True)
    d.to_parquet(ROOT / "dashboard" / "orders_dash.parquet", index=False, compression="zstd")
    print(len(d), d.groupby("is_night").margin.sum().round(0).to_dict())


if __name__ == "__main__":
    main()
