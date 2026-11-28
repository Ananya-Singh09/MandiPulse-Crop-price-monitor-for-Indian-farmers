"""Every analysis query should run on the gold table and return rows."""

import pytest

from mandipulse.config import SQL_DIR

duckdb = pytest.importorskip("duckdb")


@pytest.fixture(scope="module")
def con(gold):
    con = duckdb.connect(":memory:")
    con.register("_gold", gold)
    con.execute("CREATE TABLE gold_daily_prices AS SELECT * FROM _gold")
    yield con
    con.close()


@pytest.mark.parametrize("sql_file", sorted(SQL_DIR.glob("*.sql")), ids=lambda p: p.stem)
def test_query_runs(con, sql_file):
    df = con.execute(sql_file.read_text(encoding="utf-8")).df()
    assert len(df) > 0


def test_price_gap_is_positive(con):
    df = con.execute((SQL_DIR / "01_mandi_price_gap.sql").read_text()).df()
    assert (df["gap_rs_per_quintal"] >= 0).all()
    assert (df["best_price"] >= df["cheapest_price"]).all()
