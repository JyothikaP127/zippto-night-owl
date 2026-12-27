"""The Ask-the-data SQL guard must only ever let a single read-only SELECT through."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from chat import safe_sql  # noqa: E402


@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM orders",
    "select city, sum(gmv) from orders group by city;",
    "WITH t AS (SELECT 1) SELECT * FROM t",
])
def test_allows_read_only(sql):
    assert safe_sql(sql)


@pytest.mark.parametrize("sql", [
    "DROP TABLE orders",
    "DELETE FROM orders",
    "UPDATE orders SET gmv = 0",
    "SELECT 1; DROP TABLE orders",
    "PRAGMA table_info(orders)",
    "ATTACH DATABASE 'x.db' AS x",
])
def test_blocks_everything_else(sql):
    with pytest.raises(ValueError):
        safe_sql(sql)
