from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from atlas.api.snowflake import (
    get_stock_performance,
    get_stock_performance_by_ticker,
    get_streaming_summary,
    get_streaming_metrics_by_ticker,
    get_unified_summary,
    get_unified_metrics_by_ticker,
)

app = FastAPI(
    title="Atlas API",
    description="Financial analytics API powered by Snowflake",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/stocks")
def get_stocks():
    return get_stock_performance()


@app.get("/stocks/{ticker}")
def get_stock(ticker: str):
    stock = get_stock_performance_by_ticker(ticker)

    if stock is None:
        raise HTTPException(
            status_code=404,
            detail=f"Stock '{ticker.upper()}' not found",
        )

    return stock

@app.get("/streaming/summary")
def get_streaming_overview():
    return get_streaming_summary()


@app.get("/streaming/{ticker}")
def get_streaming_ticker(ticker: str):
    metrics = get_streaming_metrics_by_ticker(ticker)

    if not metrics:
        raise HTTPException(
            status_code=404,
            detail=f"No streaming data found for '{ticker.upper()}'",
        )

    return metrics

@app.get("/unified/summary")
def get_unified_overview():
    return get_unified_summary()


@app.get("/unified/{ticker}")
def get_unified_ticker(ticker: str):
    metrics = get_unified_metrics_by_ticker(ticker)

    if not metrics:
        raise HTTPException(
            status_code=404,
            detail=f"No unified analytics found for '{ticker.upper()}'",
        )

    return metrics