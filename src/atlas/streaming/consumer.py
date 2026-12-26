
import json
import logging

from confluent_kafka import Consumer, KafkaError

logger = logging.getLogger(__name__)


class KafkaTradeConsumer:
    """Consumes market trade events from Kafka."""

    def __init__(
        self,
        bootstrap_servers="localhost:9092",
        topic="atlas.market.prices",
        group_id="atlas-market-data-test-consumer",
    ):
        self.topic = topic

        config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }

        self.consumer = Consumer(config)

    
    def consume(self):
        self.consumer.subscribe([self.topic])

        logger.info("Listening continuously to topic: %s", self.topic)

        try:
            while True:
                message = self.consumer.poll(timeout=1)

                if message is None:
                    continue

                if message.error():
                    if message.error().code() == KafkaError._PARTITION_EOF:
                        continue

                    logger.error("Kafka error: %s", message.error())
                    continue

                trade = json.loads(message.value().decode("utf-8"))

                logger.info(
                    "Received trade: symbol=%s price=%s partition=%s offset=%s",
                    trade.get("symbol"),
                    trade.get("price"),
                    message.partition(),
                    message.offset(),
                )

        except KeyboardInterrupt:
            logger.info("Consumer interrupted")

        finally:
            self.consumer.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    consumer = KafkaTradeConsumer()
    consumer.consume()
