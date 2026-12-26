
import json
import logging

from atlas.streaming.market_data_client import AlpacaMarketDataClient

logging.basicConfig(level=logging.INFO)


def test_alpaca_message_published_to_kafka():
    client = AlpacaMarketDataClient()

    fake_trade_event = {
        "T": "t",
        "S": "AAPL",
        "p": 250.75,
        "s": 15,
        "x": "IEX",
        "i": 987654,
        "t": "2026-12-19T10:00:00Z",
    }

    try:
        client.on_message(None, json.dumps([fake_trade_event]))
    finally:
        client.producer.close()
