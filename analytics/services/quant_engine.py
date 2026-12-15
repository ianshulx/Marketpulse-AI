import numpy as np
import pandas as pd
from django.db import connection
from stocks.models import DailyPrice, Ticker


class QuantAnalyticsEngine:
    """Computes trend indicators, risk/volatility KPIs, and correlation matrices."""

    TRADING_DAYS = 252
    RISK_FREE_RATE = 0.065  # 6.5% annual risk-free rate (India 10Y G-Sec / T-Bill benchmark)

    @staticmethod
    def load_price_df(symbol: str) -> pd.DataFrame:
        symbol = symbol.strip().upper()
        qs = (
            DailyPrice.objects.filter(ticker__symbol=symbol)
            .values("date", "open_price", "high_price", "low_price", "close_price", "volume", "daily_return")
            .order_by("date")
        )
        df = pd.DataFrame(list(qs))
        if df.empty:
            raise ValueError(f"No stored price records found for '{symbol}'. Sync it first.")
        df["date"] = pd.to_datetime(df["date"])
        return df

    @classmethod
    def compute_indicators(cls, symbol: str) -> pd.DataFrame:
        df = cls.load_price_df(symbol)

        # 1. Trend Indicators: SMA & EMA
        df["sma_20"] = df["close_price"].rolling(window=20).mean()
        df["sma_50"] = df["close_price"].rolling(window=50).mean()
        df["ema_20"] = df["close_price"].ewm(span=20, adjust=False).mean()

        # 2. Rolling 30-Day Annualized Volatility
        df["rolling_vol_30d"] = df["daily_return"].rolling(window=30).std() * np.sqrt(cls.TRADING_DAYS)

        # 3. RSI (14-day Relative Strength Index)
        delta = df["close_price"].diff()
        gain = delta.clip(lower=0).rolling(window=14).mean()
        loss = (-delta.clip(upper=0)).rolling(window=14).mean()
        rs = gain / loss.replace(0, np.nan)
        df["rsi_14"] = 100 - (100 / (1 + rs))

        # 4. Cumulative Return & Drawdown Series
        df["cum_return"] = (1 + df["daily_return"]).cumprod() - 1
        rolling_peak = df["close_price"].cummax()
        df["drawdown"] = (df["close_price"] - rolling_peak) / rolling_peak

        return df

    @classmethod
    def get_kpi_summary(cls, symbol: str) -> dict:
        df = cls.compute_indicators(symbol)
        ticker = Ticker.objects.get(symbol=symbol.strip().upper())

        start_price = float(df["close_price"].iloc[0])
        latest_price = float(df["close_price"].iloc[-1])
        total_return_pct = ((latest_price - start_price) / start_price) * 100

        # Annualized Volatility & Sharpe Ratio
        daily_std = float(df["daily_return"].std())
        annual_vol = daily_std * np.sqrt(cls.TRADING_DAYS)
        annual_return = float(df["daily_return"].mean()) * cls.TRADING_DAYS
        sharpe_ratio = (annual_return - cls.RISK_FREE_RATE) / annual_vol if annual_vol > 0 else 0.0

        # Maximum Drawdown (%)
        max_drawdown_pct = float(df["drawdown"].min()) * 100

        # Trend Signal (Golden/Bullish vs Bearish)
        sma_20 = df["sma_20"].iloc[-1]
        sma_50 = df["sma_50"].iloc[-1]
        trend_signal = "Bullish (SMA20 > SMA50)" if (pd.notna(sma_20) and pd.notna(sma_50) and sma_20 > sma_50) else "Bearish / Neutral"

        latest_rsi = float(df["rsi_14"].iloc[-1]) if pd.notna(df["rsi_14"].iloc[-1]) else None

        return {
            "symbol": ticker.symbol,
            "name": ticker.name,
            "sector": ticker.sector,
            "currency": ticker.currency,
            "trading_days": len(df),
            "start_price": round(start_price, 2),
            "latest_price": round(latest_price, 2),
            "total_return_pct": round(total_return_pct, 2),
            "annualized_volatility_pct": round(annual_vol * 100, 2),
            "max_drawdown_pct": round(max_drawdown_pct, 2),
            "sharpe_ratio": round(sharpe_ratio, 2),
            "latest_rsi_14": round(latest_rsi, 2) if latest_rsi is not None else None,
            "trend_signal": trend_signal,
        }

    @classmethod
    def compute_correlation_matrix(cls, symbols: list[str]) -> dict:
        returns_map = {}
        for sym in symbols:
            df = cls.load_price_df(sym)
            returns_map[sym.strip().upper()] = df.set_index("date")["daily_return"]

        combined = pd.DataFrame(returns_map).dropna()
        if combined.empty or combined.shape[1] < 2:
            raise ValueError("Need at least 2 synced tickers with overlapping dates for correlation.")

        corr = combined.corr().round(3)
        return corr.to_dict()

    @staticmethod
    def sql_top_volatile_days(symbol: str, limit: int = 5) -> list[dict]:
        """Raw SQL Window Function query (HR interview showcase: LAG + RANK over partition)."""
        query = """
            SELECT
                dp.date,
                dp.close_price,
                ROUND(dp.daily_return * 100, 2) AS return_pct,
                ROUND(AVG(dp.close_price) OVER (
                    PARTITION BY dp.ticker_id
                    ORDER BY dp.date
                    ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
                ), 2) AS sql_7d_moving_avg,
                RANK() OVER (
                    PARTITION BY dp.ticker_id
                    ORDER BY ABS(dp.daily_return) DESC
                ) AS volatility_rank
            FROM stocks_dailyprice dp
            JOIN stocks_ticker t ON dp.ticker_id = t.id
            WHERE t.symbol = %s
            ORDER BY volatility_rank ASC
            LIMIT %s;
        """
        with connection.cursor() as cursor:
            cursor.execute(query, [symbol.strip().upper(), limit])
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]