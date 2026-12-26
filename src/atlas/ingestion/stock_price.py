from datetime import datetime, timezone
from typing import Any

from atlas.ingestion.client import APIClient
from atlas.config.settings import FINANCIAL_API_KEY


class StockPriceService:
    """Service responsible for fetching daily stock price data."""

    def __init__(self, client: APIClient):
        self.client = client

    def get_stock_price_data(self, ticker: str) -> list[dict[str, Any]]:
        data = self.client.get(
            "",
            params={
                "function": "TIME_SERIES_DAILY",
                "symbol": ticker,
                "apikey": FINANCIAL_API_KEY,
            },
        )

        ingestion_time = datetime.now(timezone.utc)

        time_series = data.get("Time Series (Daily)")

        if not isinstance(time_series, dict) or not time_series:
            raise RuntimeError(
                f"No valid daily stock-price data returned for {ticker}. "
                f"Response keys: {list(data.keys())}"
            )
                
        records = []

        required_fields = (
            "1. open",
            "2. high",
            "3. low",
            "4. close",
            "5. volume",
        )

        for date, values in time_series.items():
            if not isinstance(values, dict):
                raise RuntimeError(f"Invalid price record for {ticker} on {date}")

            missing_fields = [
                field for field in required_fields if field not in values
            ]

            if missing_fields:
                raise RuntimeError(
                    f"Incomplete price record for {ticker} on {date}. "
                    f"Missing fields: {missing_fields}"
                )

            records.append(
                {
                    "symbol": ticker,
                    "date": date,
                    "open": values["1. open"],
                    "high": values["2. high"],
                    "low": values["3. low"],
                    "close": values["4. close"],
                    "volume": values["5. volume"],
                    "ingestion_time": ingestion_time,
                }
            )

        return records