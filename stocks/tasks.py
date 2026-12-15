from celery import shared_task
from stocks.models import Ticker
from stocks.services.etl import StockETLPipeline


@shared_task
def sync_all_tracked_tickers(period: str = "1y") -> dict:
    symbols = list(Ticker.objects.values_list("symbol", flat=True)) or ["RELIANCE.NS", "TCS.NS", "INFY.NS"]
    synced = {}
    for sym in symbols:
        _, rows = StockETLPipeline.sync_ticker(sym, period=period)
        synced[sym] = rows
    return {"synced_tickers": synced}