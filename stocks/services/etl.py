import pandas as pd
import yfinance as yf
from django.db import transaction
from django.utils import timezone
from stocks.models import DailyPrice, Ticker


class StockETLPipeline:
    """Fetches, cleans, transforms, and loads historical OHLCV stock data."""

    @staticmethod
    def fetch_and_clean(symbol: str, period: str = "1y") -> tuple[pd.DataFrame, dict]:
        symbol = symbol.strip().upper()
        stock = yf.Ticker(symbol)
        df = stock.history(period=period, auto_adjust=True)

        if df.empty:
            raise ValueError(f"No historical data found for symbol '{symbol}'.")

        # 1. Data Cleaning: Index reset, timezone strip, duplicate removal, missing value fill
        df = df.reset_index()
        df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None).dt.date
        df = df.drop_duplicates(subset=["Date"]).sort_values("Date")
        df[["Open", "High", "Low", "Close"]] = df[["Open", "High", "Low", "Close"]].ffill().bfill()
        df["Volume"] = df["Volume"].fillna(0).astype(int)

        # 2. Feature Engineering: Daily percentage return
        df["Daily_Return"] = df["Close"].pct_change().fillna(0.0)

        # Metadata extraction with safe fallback
        info = {}
        try:
            info = stock.info or {}
        except Exception:
            info = {}

        meta = {
            "name": info.get("shortName") or info.get("longName") or symbol,
            "sector": info.get("sector") or "General",
            "currency": info.get("currency") or ("INR" if symbol.endswith(".NS") else "USD"),
        }
        return df, meta

    @classmethod
    @transaction.atomic
    def sync_ticker(cls, symbol: str, period: str = "1y") -> tuple[Ticker, int]:
        df, meta = cls.fetch_and_clean(symbol, period=period)

        ticker, _ = Ticker.objects.update_or_create(
            symbol=symbol.strip().upper(),
            defaults={
                "name": meta["name"],
                "sector": meta["sector"],
                "currency": meta["currency"],
                "last_synced": timezone.now(),
            },
        )

        # Refresh stored range cleanly
        DailyPrice.objects.filter(ticker=ticker).delete()

        records = [
            DailyPrice(
                ticker=ticker,
                date=row["Date"],
                open_price=float(row["Open"]),
                high_price=float(row["High"]),
                low_price=float(row["Low"]),
                close_price=float(row["Close"]),
                volume=int(row["Volume"]),
                daily_return=float(row["Daily_Return"]),
            )
            for _, row in df.iterrows()
        ]
        DailyPrice.objects.bulk_create(records, batch_size=500)
        return ticker, len(records)