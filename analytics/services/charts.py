import base64
import io
import matplotlib

matplotlib.use("Agg")  # Headless server-safe backend
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from analytics.services.quant_engine import QuantAnalyticsEngine


class ChartGenerator:
    """Generates PNG/Base64 charts for trend, drawdown, and stock correlations."""

    @staticmethod
    def _fig_to_base64(fig) -> str:
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return base64.b64encode(buf.read()).decode("utf-8")

    @classmethod
    def price_and_drawdown_chart(cls, symbol: str) -> str:
        df = QuantAnalyticsEngine.compute_indicators(symbol)
        sym = symbol.strip().upper()

        fig, (ax1, ax2) = plt.subplots(
            2, 1, figsize=(10, 6.5), gridspec_kw={"height_ratios": [2.2, 1]}, sharex=True
        )
        fig.patch.set_facecolor("#ffffff")

        # Top subplot: Close Price + SMA 20 + SMA 50
        ax1.plot(df["date"], df["close_price"], label="Close Price", color="#1d4ed8", linewidth=1.6)
        ax1.plot(df["date"], df["sma_20"], label="SMA 20", color="#f59e0b", linestyle="--", linewidth=1.2)
        ax1.plot(df["date"], df["sma_50"], label="SMA 50", color="#10b981", linestyle="-.", linewidth=1.2)
        ax1.set_title(f"{sym} — Price Trend, Moving Averages & Drawdown", fontsize=12, fontweight="bold")
        ax1.set_ylabel("Price")
        ax1.legend(loc="upper left", frameon=True)
        ax1.grid(True, alpha=0.25)

        # Bottom subplot: Underwater Drawdown (%)
        dd_pct = df["drawdown"] * 100
        ax2.fill_between(df["date"], dd_pct, 0, color="#ef4444", alpha=0.35)
        ax2.plot(df["date"], dd_pct, color="#dc2626", linewidth=1.0)
        ax2.set_ylabel("Drawdown (%)")
        ax2.set_xlabel("Date")
        ax2.grid(True, alpha=0.25)

        plt.tight_layout()
        return cls._fig_to_base64(fig)

    @classmethod
    def correlation_heatmap(cls, symbols: list[str]) -> str:
        corr_dict = QuantAnalyticsEngine.compute_correlation_matrix(symbols)
        corr_df = pd.DataFrame(corr_dict)

        fig, ax = plt.subplots(figsize=(6, 5))
        cax = ax.imshow(corr_df.values, cmap="RdYlGn", vmin=-1, vmax=1)
        fig.colorbar(cax, fraction=0.046, pad=0.04)

        ticks = np.arange(len(corr_df.columns))
        ax.set_xticks(ticks)
        ax.set_yticks(ticks)
        ax.set_xticklabels(corr_df.columns, rotation=30, ha="right")
        ax.set_yticklabels(corr_df.index)

        for i in range(len(corr_df.index)):
            for j in range(len(corr_df.columns)):
                val = corr_df.values[i, j]
                ax.text(j, i, f"{val:.2f}", ha="center", va="center", color="black", fontweight="bold")

        ax.set_title("Daily Return Correlation Matrix", fontsize=11, fontweight="bold")
        plt.tight_layout()
        return cls._fig_to_base64(fig)