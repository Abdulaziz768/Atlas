
import json
import logging

from confluent_kafka import Producer
from atlas.config.settings import (
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_TOPIC,
)

logger = logging.getLogger(__name__)


class KafkaTradeProducer:
    """Publishes normalized market trades to Kafka."""

    def __init__(
        self,
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        topic=KAFKA_TOPIC,
    ):
        self.topic = topic

        config = {
            "bootstrap.servers": bootstrap_servers,
            "client.id": "atlas-market-data-producer",
        }

        self.producer = Producer(config)

    def _delivery_report(self, err, message):
        if err:
            logger.error("Kafka delivery failed: %s", err)
        else:
            logger.debug(
                "Trade delivered: topic=%s partition=%s offset=%s",
                message.topic(),
                message.partition(),
                message.offset(),
            )

    def publish_trade(self, trade):
        symbol = trade.get("symbol")

        if not symbol:
            raise ValueError("Trade is missing its symbol")

        self.producer.produce(
            topic=self.topic,
            key=symbol.encode("utf-8"),
            value=json.dumps(trade).encode("utf-8"),
            callback=self._delivery_report,
        )

        # Triggers delivery callbacks without blocking.
        self.producer.poll(0)

    def close(self):
        remaining = self.producer.flush(10)

        if remaining:
            logger.warning(
                "%s Kafka messages were not delivered before timeout",
                remaining,
            )
        else:
            logger.info("Kafka producer closed successfully")
