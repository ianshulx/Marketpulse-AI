import pytest
from datetime import date, timedelta
from analytics.services.exporter import ReportExporter
from analytics.services.quant_engine import QuantAnalyticsEngine
from stocks.models import DailyPrice, Ticker


@pytest.fixture
def sample_stock_data(db):
    ticker = Ticker.objects.create(
        symbol="TEST.NS",
        name="Test Technologies Ltd",
        sector="Technology",
        currency="INR",
    )
    # 60 days of controlled upward + volatile prices
    base_date = date(2026, 1, 1)
    prices = [100.0 + (i * 0.5) + ((-1) ** i) * 1.5 for i in range(60)]
    prev = prices[0]
    records = []
    for idx, close in enumerate(prices):
        ret = 0.0 if idx == 0 else (close - prev) / prev
        records.append(
            DailyPrice(
                ticker=ticker,
                date=base_date + timedelta(days=idx),
                open_price=close - 0.5,
                high_price=close + 1.0,
                low_price=close - 1.0,
                close_price=close,
                volume=100000 + idx * 500,
                daily_return=ret,
            )
        )
        prev = close
    DailyPrice.objects.bulk_create(records)
    return ticker


@pytest.mark.django_db
def test_kpi_summary_calculations(sample_stock_data):
    kpis = QuantAnalyticsEngine.get_kpi_summary("TEST.NS")
    assert kpis["symbol"] == "TEST.NS"
    assert kpis["trading_days"] == 60
    assert kpis["annualized_volatility_pct"] > 0
    assert kpis["max_drawdown_pct"] <= 0
    assert kpis["latest_rsi_14"] is not None


@pytest.mark.django_db
def test_sql_top_volatile_days(sample_stock_data):
    rows = QuantAnalyticsEngine.sql_top_volatile_days("TEST.NS", limit=3)
    assert len(rows) == 3
    assert rows[0]["volatility_rank"] == 1


@pytest.mark.django_db
def test_excel_report_generation(sample_stock_data):
    excel_io = ReportExporter.build_excel_report(["TEST.NS"])
    content = excel_io.read()
    assert len(content) > 1000  # Valid non-empty XLSX binary