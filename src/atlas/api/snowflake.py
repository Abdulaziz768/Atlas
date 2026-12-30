import snowflake.connector

from atlas.config.settings import (
    SNOWFLAKE_ACCOUNT,
    SNOWFLAKE_USER,
    SNOWFLAKE_PASSWORD,
    SNOWFLAKE_DATABASE,
    SNOWFLAKE_SCHEMA,
    SNOWFLAKE_WAREHOUSE,
)


def get_connection():
    return snowflake.connector.connect(
        account=SNOWFLAKE_ACCOUNT,
        user=SNOWFLAKE_USER,
        password=SNOWFLAKE_PASSWORD,
        database=SNOWFLAKE_DATABASE,
        schema=SNOWFLAKE_SCHEMA,
        warehouse=SNOWFLAKE_WAREHOUSE,
    )


def get_stock_performance():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                ticker,
                first_date,
                latest_date,
                first_close,
                latest_close,
                total_return_pct,
                average_daily_return_pct,
                best_day_return_pct,
                worst_day_return_pct,
                total_volume,
                trading_days
            FROM STOCK_PERFORMANCE
            ORDER BY ticker
            """
        )

        columns = [column[0].lower() for column in cursor.description]
        rows = cursor.fetchall()

        return [dict(zip(columns, row)) for row in rows]

    finally:
        connection.close()


def get_stock_performance_by_ticker(ticker: str):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                ticker,
                first_date,
                latest_date,
                first_close,
                latest_close,
                total_return_pct,
                average_daily_return_pct,
                best_day_return_pct,
                worst_day_return_pct,
                total_volume,
                trading_days
            FROM STOCK_PERFORMANCE
            WHERE ticker = %s
            """,
            (ticker.upper(),),
        )

        columns = [column[0].lower() for column in cursor.description]
        row = cursor.fetchone()

        if row is None:
            return None

        return dict(zip(columns, row))

    finally:
        connection.close()

def get_streaming_summary():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            WITH ticker_summary AS (
                SELECT
                    SYMBOL,
                    COUNT(*) AS TOTAL_WINDOWS,
                    SUM(TOTAL_TRADES) AS TOTAL_TRADES,
                    SUM(TOTAL_QUANTITY) AS TOTAL_QUANTITY
                FROM ATLAS_DB.CORE.STREAMING_MARKET_METRICS
                GROUP BY SYMBOL
            ),
            latest_metrics AS (
                SELECT
                    SYMBOL,
                    AVERAGE_PRICE AS LATEST_AVERAGE_PRICE,
                    WINDOW_START AS LATEST_WINDOW_START,
                    WINDOW_END AS LATEST_WINDOW_END
                FROM ATLAS_DB.CORE.STREAMING_MARKET_METRICS
                QUALIFY ROW_NUMBER() OVER (
                    PARTITION BY SYMBOL
                    ORDER BY WINDOW_END DESC
                ) = 1
            )
            SELECT
                summary.SYMBOL,
                summary.TOTAL_WINDOWS,
                summary.TOTAL_TRADES,
                summary.TOTAL_QUANTITY,
                latest.LATEST_AVERAGE_PRICE,
                latest.LATEST_WINDOW_START,
                latest.LATEST_WINDOW_END
            FROM ticker_summary summary
            JOIN latest_metrics latest
                ON summary.SYMBOL = latest.SYMBOL
            ORDER BY summary.SYMBOL
        """)

        columns = [column[0].lower() for column in cursor.description]
        rows = cursor.fetchall()

        return [dict(zip(columns, row)) for row in rows]

    finally:
        connection.close()


def get_streaming_metrics_by_ticker(ticker: str, limit: int = 100):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                SYMBOL,
                WINDOW_START,
                WINDOW_END,
                AVERAGE_PRICE,
                TOTAL_QUANTITY,
                TOTAL_TRADES
            FROM ATLAS_DB.CORE.STREAMING_MARKET_METRICS
            WHERE SYMBOL = %s
            ORDER BY WINDOW_END DESC
            LIMIT %s
        """, (ticker.upper(), limit))

        columns = [column[0].lower() for column in cursor.description]
        rows = cursor.fetchall()

        return [dict(zip(columns, row)) for row in rows]

    finally:
        connection.close()

def get_unified_summary():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            WITH ticker_summary AS (
                SELECT
                    TICKER,
                    COUNT(*) AS TRADING_DAYS,
                    MIN(DATE) AS FIRST_DATE,
                    MAX(DATE) AS LATEST_DATE,
                    SUM(VOLUME) AS TOTAL_VOLUME,
                    COALESCE(SUM(STREAMING_WINDOW_COUNT), 0) AS TOTAL_STREAMING_WINDOWS,
                    COALESCE(SUM(STREAMING_TOTAL_TRADES), 0) AS TOTAL_STREAMING_TRADES,
                    COALESCE(SUM(STREAMING_TOTAL_QUANTITY), 0) AS TOTAL_STREAMING_QUANTITY,
                    AVG(
                        IFF(HAS_STREAMING_DATA, AVERAGE_STREAM_PRICE, NULL)
                    ) AS AVG_STREAMING_PRICE,
                    COALESCE(COUNT_IF(HAS_STREAMING_DATA), 0) AS DAYS_WITH_STREAMING
                FROM ATLAS_DB.CORE.UNIFIED_MARKET_ANALYTICS
                GROUP BY TICKER
            ),
            latest_prices AS (
                SELECT
                    TICKER,
                    CLOSE AS LATEST_CLOSE
                FROM ATLAS_DB.CORE.UNIFIED_MARKET_ANALYTICS
                QUALIFY ROW_NUMBER() OVER (
                    PARTITION BY TICKER
                    ORDER BY DATE DESC
                ) = 1
            )
            SELECT
                summary.*,
                latest.LATEST_CLOSE
            FROM ticker_summary summary
            JOIN latest_prices latest
                ON summary.TICKER = latest.TICKER
            ORDER BY summary.TICKER
        """)

        columns = [column[0].lower() for column in cursor.description]
        rows = cursor.fetchall()

        return [dict(zip(columns, row)) for row in rows]

    finally:
        connection.close()

def get_unified_metrics_by_ticker(ticker: str, limit: int = 180):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                TICKER,
                DATE,
                OPEN,
                HIGH,
                LOW,
                CLOSE,
                VOLUME,
                STREAMING_WINDOW_COUNT,
                STREAMING_TOTAL_TRADES,
                STREAMING_TOTAL_QUANTITY,
                AVERAGE_STREAM_PRICE,
                FIRST_WINDOW,
                LAST_WINDOW,
                HAS_STREAMING_DATA
            FROM ATLAS_DB.CORE.UNIFIED_MARKET_ANALYTICS
            WHERE TICKER = %s
            ORDER BY DATE DESC
            LIMIT %s
        """, (ticker.upper(), limit))

        columns = [column[0].lower() for column in cursor.description]
        rows = cursor.fetchall()

        return [dict(zip(columns, row)) for row in rows]

    finally:
        connection.close()