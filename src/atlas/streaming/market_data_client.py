
import json
import logging
import time
from datetime import datetime, timezone

import websocket

from atlas.config.settings import (
    ALPACA_API_KEY,
    ALPACA_API_SECRET,
    ALPACA_DATA_FEED,
)
from atlas.config.tickers import TICKERS
from atlas.streaming.producer import KafkaTradeProducer


logger = logging.getLogger(__name__)


class AlpacaMarketDataClient:
    """Connects to Alpaca and streams stock trades to Kafka."""

    def __init__(self):
        self.url = (
            f"wss://stream.data.alpaca.markets/v2/{ALPACA_DATA_FEED}"
        )

        self.producer = KafkaTradeProducer()
        self.reconnect_delay = 5
        self.max_reconnect_delay = 60

    def on_open(self, ws):
        logger.info("Connected to Alpaca WebSocket")

        auth_message = {
            "action": "auth",
            "key": ALPACA_API_KEY,
            "secret": ALPACA_API_SECRET,
        }

        ws.send(json.dumps(auth_message))

    def on_message(self, ws, message):
        try:
            messages = json.loads(message)

            for event in messages:
                event_type = event.get("T")

                if event_type == "success":
                    logger.info("Alpaca response: %s", event.get("msg"))

                    if event.get("msg") == "authenticated":
                        subscribe_message = {
                            "action": "subscribe",
                            "trades": TICKERS,
                        }

                        ws.send(json.dumps(subscribe_message))

                elif event_type == "subscription":
                    logger.info(
                        "Subscribed to trades: %s",
                        event.get("trades"),
                    )

                elif event_type == "error":
                    logger.error(
                        "Alpaca error %s: %s",
                        event.get("code"),
                        event.get("msg"),
                    )

                elif event_type == "t":
                    trade = {
                        "symbol": event["S"],
                        "price": event["p"],
                        "size": event["s"],
                        "exchange": event["x"],
                        "trade_id": event["i"],
                        "event_timestamp": event["t"],
                        "ingestion_timestamp": datetime.now(
                            timezone.utc
                        ).isoformat(),
                        "source": "alpaca",
                        "feed": ALPACA_DATA_FEED,
                    }

                    logger.info(
                        "Trade received | symbol=%s | price=%s | size=%s",
                        trade["symbol"],
                        trade["price"],
                        trade["size"],
                    )

                    self.producer.publish_trade(trade)

        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            logger.exception("Failed to process Alpaca message")

    def on_error(self, ws, error):
        logger.error("WebSocket error: %s", error)

    def on_close(self, ws, close_status_code, close_message):
        logger.warning(
            "WebSocket closed: %s - %s",
            close_status_code,
            close_message,
        )

    def start(self):
        if not ALPACA_API_KEY or not ALPACA_API_SECRET:
            raise RuntimeError("Alpaca API credentials are missing")

        delay = self.reconnect_delay

        while True:
            ws = websocket.WebSocketApp(
                self.url,
                on_open=self.on_open,
                on_message=self.on_message,
                on_error=self.on_error,
                on_close=self.on_close,
            )

            try:
                logger.info("Connecting to Alpaca...")
                ws.run_forever()

            except KeyboardInterrupt:
                logger.info("Alpaca client shutdown requested")
                break

            except Exception:
                logger.exception("Alpaca connection failed")

            logger.warning(
                "Reconnecting to Alpaca in %s seconds",
                delay,
            )

            time.sleep(delay)
            delay = min(delay * 2, self.max_reconnect_delay)

        self.producer.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    client = AlpacaMarketDataClient()
    client.start()
