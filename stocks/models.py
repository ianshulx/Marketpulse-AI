from django.db import models


class Ticker(models.Model):
    symbol = models.CharField(max_length=20, unique=True, db_index=True)  # e.g., RELIANCE.NS, AAPL
    name = models.CharField(max_length=150, blank=True)
    sector = models.CharField(max_length=100, default="General")
    currency = models.CharField(max_length=10, default="INR")
    last_synced = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.symbol} ({self.name})"


class DailyPrice(models.Model):
    ticker = models.ForeignKey(
        Ticker,
        on_delete=models.CASCADE,
        related_name="prices",
    )
    date = models.DateField(db_index=True)
    open_price = models.FloatField()
    high_price = models.FloatField()
    low_price = models.FloatField()
    close_price = models.FloatField()
    volume = models.BigIntegerField(default=0)
    daily_return = models.FloatField(null=True, blank=True)  # % change from previous close

    class Meta:
        unique_together = ("ticker", "date")
        ordering = ["date"]

    def __str__(self):
        return f"{self.ticker.symbol} | {self.date} | Close: {self.close_price:.2f}"