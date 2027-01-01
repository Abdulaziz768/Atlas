# Atlas — End-to-End Market Data Engineering Platform

Atlas is an end-to-end data engineering platform that ingests, processes, stores, and serves financial market data through batch and real-time streaming pipelines.

The platform combines **Apache Airflow, Apache Kafka, Apache Spark, Delta Lake, AWS S3, Databricks, Snowflake, dbt, FastAPI, and React** to demonstrate how historical and real-time market data can be integrated into a unified analytics platform.

## Architecture

Atlas consists of three integrated data pipelines:

1. Historical batch processing
2. Real-time market data streaming
3. Unified batch and streaming analytics

### High-level architecture

```mermaid
flowchart TB
    subgraph P1["Pipeline 1 — Historical Batch"]
        A["Alpha Vantage API"] --> B["Python Ingestion & Validation"]
        B --> C["AWS S3"]
        C --> D["PySpark Processing"]
        D --> E["Snowflake STAGING / CORE"]
        E --> F["dbt Analytics"]
    end

    subgraph P2["Pipeline 2 — Real-Time Streaming"]
        G["Alpaca Market Data"] --> H["Kafka"]
        H --> I["Spark Structured Streaming"]
        I --> J["Delta Lake Bronze / Silver / Gold on S3"]
        J --> K["Snowflake Streaming Metrics"]
    end

    subgraph P3["Pipeline 3 — Unified Analytics"]
        L["Databricks Batch Source Table"] --> N["Databricks"]
        M["Databricks Streaming Source Table"] --> N
        N --> O["Unified Analytics"]
        O --> P["S3 Parquet Export"]
        O --> Q["Snowflake Unified Analytics"]
    end

    F --> R["FastAPI"]
    K --> R
    Q --> R
    R --> S["React Dashboard"]
```

The three pipelines have distinct responsibilities:

- **Batch:** Collects and processes historical daily stock prices.
- **Streaming:** Captures live market trades and produces aggregated market metrics.
- **Unified analytics:** Combines refreshed batch and streaming source tables in Databricks and publishes a consolidated dataset.

## Technology Stack

| Category | Technologies |
|---|---|
| Languages | Python, SQL, JavaScript |
| Batch orchestration | Apache Airflow 3 |
| Streaming platform | Apache Kafka |
| Distributed processing | Apache Spark / PySpark |
| Streaming processing | Spark Structured Streaming |
| Lakehouse storage | Delta Lake |
| Cloud storage | AWS S3 |
| Unified processing | Databricks |
| Data warehouse | Snowflake |
| Transformation | dbt |
| Backend | FastAPI |
| Frontend | React, Vite, Recharts |
| Infrastructure | Docker Compose |
| CI/CD | GitHub Actions |

## Pipeline 1 — Historical Batch Processing

The batch pipeline retrieves historical daily stock market data and processes it through a structured data engineering workflow.

### Data flow

```text
Alpha Vantage API
       |
       v
Python Ingestion
       |
       v
Data Validation & Retry
       |
       v
AWS S3
       |
       v
PySpark Processing
       |
       v
Snowflake STAGING
       |
       v
Snowflake CORE
       |
       v
dbt ANALYTICS
       |
       v
FastAPI
       |
       v
React Dashboard
```

### Key features

- Historical stock price ingestion using Alpha Vantage.
- Python-based validation and retry handling.
- S3-based raw, processed, clean, and quarantine storage.
- Distributed data processing using PySpark.
- Snowflake staging and core data layers.
- dbt transformations for analytics-ready datasets.
- Scheduled orchestration through Apache Airflow.
- REST API endpoints for historical stock analytics.

### Airflow DAG

`atlas_stock_price`

Configured schedule:

```text
0 6 * * *
```

The pipeline includes ingestion, Spark processing, Snowflake loading, and dbt execution.

## Pipeline 2 — Real-Time Market Data Streaming

The streaming pipeline captures live stock trades and processes them using Kafka and Spark Structured Streaming.

### Data flow

```text
Alpaca Market Data API
          |
          v
    Kafka Producer
          |
          v
 Kafka Topic:
 atlas.market.prices
          |
          v
 Spark Structured Streaming
          |
          v
       Bronze
          |
          v
       Silver
          |
          v
        Gold
          |
          v
      Snowflake
          |
          v
       FastAPI
          |
          v
   React Dashboard
```

### Market symbols

- AAPL — Apple
- MSFT — Microsoft
- NVDA — NVIDIA

### Kafka configuration

| Property | Configuration |
|---|---|
| Topic | `atlas.market.prices` |
| Partitions | 3 |
| Replication factor | 1 |
| Broker | `localhost:9092` |

### Processing layers

**Bronze**

Stores incoming market trade events in Delta Lake.

**Silver**

Processes and validates trade events, separating valid and invalid records.

**Gold**

Aggregates trade data into one-minute market windows.

Gold metrics include:

- Average trade price
- Total traded quantity
- Total number of trades
- Window start and end timestamps
- Stock symbol

### Storage locations

```text
s3://atlas-raw-data-6304/
    delta/
        bronze/
            market_trades/
        silver/
            market_trades/
            quarantined_trades/
        gold/
            market_metrics/
```

### Snowflake integration

The Gold streaming output is delivered to:

```text
ATLAS_DB.CORE.STREAMING_MARKET_METRICS
```

A staging-table and MERGE-based loading strategy supports repeatable microbatch delivery without duplicating the same symbol/window records.

### Live streaming validation

On December 30, 2026, the live streaming pipeline was tested with AAPL, MSFT, and NVDA.

## Pipeline 3 — Unified Batch and Streaming Analytics

The unified analytics pipeline combines historical batch stock prices with streaming market metrics.

Databricks performs the integration using refreshed batch and streaming source tables, generating a consolidated analytics dataset.

### Data flow

```text
Databricks Batch Source Table
             |
             |
             v
         Databricks
             ^
             |
             |
Databricks Streaming Source Table
             |
             v
    Unified Analytics Dataset
             |
        +----+----+
        |         |
        v         v
     AWS S3   Snowflake
    Parquet   Unified Table
        |         |
        +----+----+
             |
             v
          FastAPI
             |
             v
      Unified Dashboard
```

### Unified analytics dataset

The consolidated dataset combines historical OHLCV information with streaming metrics.

Key fields include:

| Column | Description |
|---|---|
| ticker | Stock symbol |
| date | Historical trading date |
| open | Opening price |
| high | Highest price |
| low | Lowest price |
| close | Closing price |
| volume | Historical trading volume |
| streaming_window_count | Number of streaming windows |
| streaming_total_trades | Total streaming trades |
| streaming_total_quantity | Total streaming quantity |
| average_stream_price | Average streaming price |
| first_window | First streaming window |
| last_window | Latest streaming window |
| has_streaming_data | Indicates streaming data availability |

### Databricks

The unified analytics notebook is located at:

```text
databricks/notebooks/atlas_unified_analytics.py
```

The Databricks job is orchestrated through Airflow.

### Airflow DAG

`atlas_unified_analytics`

The workflow includes:

- Triggering the Databricks job.
- Executing unified analytics transformations.
- Retrieving notebook execution output.
- Backing up unified Parquet data to S3.
- Loading the unified dataset into Snowflake.

The resulting Snowflake table is:

```text
ATLAS_DB.CORE.UNIFIED_MARKET_ANALYTICS
```

## API Layer

FastAPI provides access to historical, streaming, and unified analytics.

Main application:

```text
src/atlas/api/main.py
```

### Available endpoints

| Endpoint | Purpose |
|---|---|
| `/health` | API health check |
| `/stocks` | Historical stock summary |
| `/stocks/{ticker}` | Historical metrics by ticker |
| `/streaming/summary` | Streaming summary across symbols |
| `/streaming/{ticker}` | Streaming metrics by ticker |
| `/unified/summary` | Unified analytics summary |
| `/unified/{ticker}` | Unified analytics by ticker |

### Starting the API

From the project root:

```bash
uvicorn src.atlas.api.main:app --reload --host 0.0.0.0 --port 8000
```

Health check:

```bash
curl http://localhost:8000/health
```

## Frontend

The React frontend provides three analytical views:

1. Historical stock analytics.
2. Live streaming market analytics.
3. Unified batch and streaming analytics.

The frontend uses React, Vite, and Recharts.

### Starting the frontend

```bash
cd frontend
npm install
npm run dev
```

Open:

```text
http://localhost:5173
```

The frontend communicates with the FastAPI backend.

## dbt and Analytics Engineering

Atlas uses dbt to transform Snowflake data into analytics-ready models.

Current models:

- `stg_stock_price`: Staging model for stock-price records.
- `stock_performance`: Analytics model containing stock performance metrics.

The dbt project also includes a custom SQL uniqueness test for stock-price records.

dbt tests are executed as part of the batch Airflow workflow.

## Key Engineering Concepts

Atlas demonstrates practical data engineering patterns:

- **Incremental processing:** Date-partitioned ingestion and processing.
- **Data quality:** Validation of financial records before downstream loading.
- **Quarantine:** Invalid records are isolated rather than silently discarded.
- **Deduplication:** Duplicate ticker/date records are resolved using ingestion timestamps.
- **Fingerprinting:** SHA-256 fingerprints support change detection.
- **Idempotency:** Snowflake MERGE operations prevent duplicate business-key records.
- **Layered architecture:** Raw, processed, clean, staging, core, and analytics layers separate processing responsibilities.
- **Streaming recovery:** Delta Lake checkpoints support recovery of streaming workloads.
- **Failure handling:** Airflow retries and task dependencies manage pipeline failures.

## Testing

Atlas uses pytest for automated testing.

The test suite covers:

- API endpoints and Snowflake access.
- Ingestion and pipeline execution.
- Data-quality rules and quarantine handling.
- S3 storage operations.
- PySpark sessions, readers, writers, and transformations.
- Streaming integration components.

Run the automated test suite:

```bash
python -m pytest tests --ignore=tests/integration
```

The integration tests are maintained separately under `tests/integration/`.

## CI/CD

GitHub Actions runs the Atlas CI workflow on pushes to all branches and pull requests.

Workflow:

```text
.github/workflows/ci.yml
```

The workflow:

1. Checks out the repository.
2. Sets up Python 3.12.
3. Sets up Java 17 for Spark.
4. Installs Atlas with test dependencies.
5. Runs pytest, excluding integration tests.

## Project Structure

```text
Atlas/
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── dags/
│   ├── atlas_stock_price.py
│   └── atlas_unified_analytics.py
│
├── databricks/
│   ├── jobs/
│   │   └── atlas_unified_analytics.json
│   └── notebooks/
│       └── atlas_unified_analytics.py
│
├── atlas_dbt/
│   ├── models/
│   │   ├── staging/
│   │   └── analytics/
│   └── tests/
│
├── src/
│   └── atlas/
│       ├── api/
│       │   ├── main.py
│       │   └── snowflake.py
│       ├── config/
│       ├── ingestion/
│       ├── pipelines/
│       ├── quality/
│       ├── spark/
│       ├── storage/
│       ├── transformation/
│       └── streaming/
│           ├── gold_aggregator.py
│           └── snowflake_sink.py
│
├── frontend/
│   └── src/
│
├── tests/
│   └── integration/
│
├── scripts/
├── sql/
├── data/
│
├── docker-compose.yml
├── .env.example
└── README.md
```

## Local Setup

### Prerequisites

- Python 3.12
- Docker and Docker Compose
- Node.js and npm
- AWS account and configured credentials
- Snowflake account
- Alpaca market data API credentials
- Alpha Vantage API key
- Databricks workspace for unified analytics

### 1. Clone the repository

```bash
git clone https://github.com/Abdulaziz768/Atlas.git
cd Atlas
```

### 2. Configure environment variables

Create a local environment file using the example:

```bash
cp .env.example .env
```

Configure the required credentials and connection settings.

Important configuration categories:

| Variable | Purpose |
|---|---|
| `ALPHAVANTAGE_API_KEY` | Historical stock ingestion |
| `APCA_API_KEY_ID` | Alpaca authentication |
| `APCA_API_SECRET_KEY` | Alpaca authentication |
| `SNOWFLAKE_ACCOUNT` | Snowflake account |
| `SNOWFLAKE_USER` | Snowflake username |
| `SNOWFLAKE_PASSWORD` | Snowflake password |
| `SNOWFLAKE_DATABASE` | Snowflake database |
| `SNOWFLAKE_SCHEMA` | Default Snowflake schema |
| `SNOWFLAKE_WAREHOUSE` | Snowflake warehouse |
| AWS credentials | S3 access |
| Databricks configuration | Workspace and job integration |

Never commit `.env` or credentials to GitHub.

### 3. Start infrastructure

Start the required Docker Compose services according to the pipeline being executed.

For Kafka:

```bash
docker compose up -d kafka
```

Initialize the Kafka topic:

```bash
docker compose run --rm kafka-init
```

For Airflow infrastructure:

```bash
docker compose up -d postgres airflow-api airflow-dag-processor airflow-scheduler
```

### 4. Run the streaming pipeline

Start the market data producer:

```bash
docker compose up -d market-data-producer
```

Start the streaming engine:

```bash
docker compose up -d streaming-engine
```

Inspect logs:

```bash
docker compose logs -f market-data-producer
```

```bash
docker compose logs -f streaming-engine
```

### 5. Run the batch pipeline

Start the Airflow services and trigger:

```text
atlas_stock_price
```

Use the Airflow interface/API to monitor task execution.

### 6. Run unified analytics

Configure the Databricks workspace and job integration, then trigger:

```text
atlas_unified_analytics
```

Monitor the Databricks execution and Airflow task results.

### 7. Start the API and frontend

Follow the API and frontend startup instructions described above.

## Data Quality and Reliability

Atlas incorporates data quality and processing controls across its pipelines.

- API ingestion validation.
- Retry handling for ingestion failures.
- Quarantine storage for invalid records.
- Separate Bronze, Silver, and Gold processing layers.
- Delta Lake checkpoints for streaming recovery.
- Snowflake MERGE operations for repeatable streaming delivery.
- Airflow task orchestration and monitoring.

## Cloud Storage and Cost Management

Atlas uses AWS S3 as its cloud storage layer for historical datasets and Delta Lake data.

The project is designed to keep cloud usage manageable during development.

Recommended cost controls:

- Stop Docker Compose services when not in use.
- Avoid leaving Databricks compute or SQL warehouses running.
- Avoid unnecessary Snowflake warehouse execution.
- Monitor AWS S3 storage and request costs.
- Avoid unnecessary cloud resources such as NAT Gateways and idle compute instances.
- Keep local development services stopped when the project is not being tested.

Stopping local Docker services does not delete persisted S3 data or Snowflake tables.

## Validation Evidence

The following results were verified during Atlas execution on December 30–31, 2026:

| Pipeline | Verified result |
|---|---|
| Batch | 541 historical stock records across AAPL, MSFT and NVDA |
| Batch distribution | AAPL: 181, MSFT: 180, NVDA: 180 |
| Batch latest date | 2026-12-30 |
| Batch data quality | 5,900 input rows; 5,900 valid; 0 quarantined |
| dbt | 9 tests passed |
| Streaming ingestion | Live Alpaca trade events received through Kafka |
| Streaming processing | Spark Structured Streaming processed Bronze, Silver and Gold |
| Streaming delivery | Gold market metrics successfully delivered to Snowflake |
| Streaming dashboard | All three tickers displayed successfully |
| Unified analytics | 543 records across AAPL, MSFT and NVDA |
| Unified distribution | AAPL: 183, MSFT: 180, NVDA: 180 |
| Unified latest date | 2026-12-30 |
| S3 backup | Unified Parquet export successfully written to S3 |
| API | All 7 endpoints verified |
| React dashboard | Batch, streaming and unified views verified |

These results represent successful execution and validation during development. Cloud services and local infrastructure may be stopped when the platform is not in use.

## Future Improvements

Potential extensions include:

- Additional financial market data sources.
- Expanded historical and real-time analytics.
- Improved alerting and monitoring.
- Automated data quality reporting.
- More advanced financial indicators.
- Production-grade infrastructure deployment.

## Author

**Atlas — Market Data Engineering Platform**

GitHub: [Abdulaziz768/Atlas](https://github.com/Abdulaziz768/Atlas)

Built to demonstrate practical data engineering across batch ingestion, real-time streaming, distributed processing, cloud storage, analytics engineering, and API-driven applications.