"""Step 1: clean raw orders.csv into a tidy analysis table.

Cleaning rules (all counted in outputs/cleaning_log.json):
  * timestamps -> IST. legacy_pos rows are UTC ('...Z'), app rows are already IST.
  * city spellings -> 4 canonical cities.
  * duplicates: same order_id appears twice (once per source system, same instant).
    Keep one row per order_id (prefer the app row). Applies to refund rows too.
  * test orders (is_test / customer C_TEST_QA / order_id T*) dropped.
  * refunds ('<order_id>-R', negative gmv) split out and linked to the original order.
  * only DELIVERED orders stay in the orders table (cancelled dropped).
"""
import json
import pandas as pd
from config import (DATA_DIR, OUT_DIR, CITY_MAP, IST_OFFSET_HOURS,
                    LAUNCH_TS_IST, NIGHT_START_HOUR, NIGHT_END_HOUR)


def load_raw() -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / "orders.csv")


def to_ist(df: pd.DataFrame) -> pd.Series:
    ts = pd.to_datetime(df["created_at"].str.replace("T", " ").str.replace("Z", "", regex=False))
    is_utc = df["source_system"].eq("legacy_pos")
    return ts + pd.to_timedelta(is_utc * IST_OFFSET_HOURS, unit="h")


def clean():
    raw = load_raw()
    log = {"raw_rows": len(raw)}
    log["raw_rows_utc_timestamps"] = int(raw["created_at"].str.endswith("Z").sum())
    log["raw_rows_legacy_pos"] = int(raw["source_system"].eq("legacy_pos").sum())

    df = raw.copy()
    df["created_at_ist"] = to_ist(df)
    df["city_raw"] = df["city"]
    df["city"] = df["city"].str.strip().str.lower().map(CITY_MAP)
    assert df["city"].notna().all(), "unmapped city spelling"

    # prefer the app row (already IST) when an order_id is duplicated
    df = df.sort_values(["order_id", "source_system"]).reset_index(drop=True)
    dup_mask = df.duplicated("order_id", keep="first")
    log["duplicate_rows_removed"] = int(dup_mask.sum())
    log["duplicate_rows_removed_breakdown"] = {
        "order_rows(non-test,non-refund)": int((dup_mask & ~df.is_test & df.status.ne("REFUNDED")).sum()),
        "refund_rows": int((dup_mask & df.status.eq("REFUNDED")).sum()),
        "test_rows": int((dup_mask & df.is_test).sum()),
    }
    df = df[~dup_mask]

    is_test = df["is_test"] | df["customer_id"].eq("C_TEST_QA") | df["order_id"].str.startswith("T")
    log["test_rows_removed_after_dedup"] = int(is_test.sum())
    df = df[~is_test]

    refunds = df[df.status.eq("REFUNDED")].copy()
    refunds["order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
    refunds = refunds.rename(columns={"gmv": "refund_gmv"})[["order_id", "refund_gmv"]]
    refunds["refund_gmv"] = refunds["refund_gmv"].abs()
    log["refund_rows"] = len(refunds)

    log["cancelled_rows_removed"] = int(df.status.eq("CANCELLED").sum())
    orders = df[df.status.eq("DELIVERED")].copy()
    assert refunds.order_id.isin(orders.order_id).all(), "refund without delivered order"
    log["delivered_orders_clean"] = len(orders)

    hour = orders["created_at_ist"].dt.hour
    orders["hour_ist"] = hour
    orders["order_date"] = orders["created_at_ist"].dt.strftime("%Y-%m-%d")
    orders["is_night"] = ((hour >= NIGHT_START_HOUR) & (hour < NIGHT_END_HOUR)).astype(int)
    orders["since_launch"] = (orders["created_at_ist"] >= pd.Timestamp(LAUNCH_TS_IST)).astype(int)
    orders["created_at_ist"] = orders["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
    orders = orders[["order_id", "customer_id", "store_id", "rider_id", "city", "created_at_ist",
                     "order_date", "hour_ist", "is_night", "since_launch", "gmv", "discount",
                     "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes"]]
    return orders, refunds, log


if __name__ == "__main__":
    OUT_DIR.mkdir(exist_ok=True)
    orders, refunds, log = clean()
    orders.to_csv(OUT_DIR / "orders_clean.csv", index=False)
    refunds.to_csv(OUT_DIR / "refunds_clean.csv", index=False)
    (OUT_DIR / "cleaning_log.json").write_text(json.dumps(log, indent=2))
    print(json.dumps(log, indent=2))
