"""Row waterfall in the cleaning log must reconcile to the delivered-order count."""
import json
from pathlib import Path

LOG = Path(__file__).resolve().parents[1] / "outputs" / "cleaning_log.json"


def test_waterfall_reconciles():
    log = json.loads(LOG.read_text())
    left = (log["raw_rows"] - log["duplicate_rows_removed"]
            - log["test_rows_removed_after_dedup"]
            - log["refund_rows"] - log["cancelled_rows_removed"])
    assert left == log["delivered_orders_clean"] == 316_981


def test_duplicate_breakdown_adds_up():
    log = json.loads(LOG.read_text())
    assert sum(log["duplicate_rows_removed_breakdown"].values()) == log["duplicate_rows_removed"]
