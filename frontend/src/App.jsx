
import { useCallback, useEffect, useState } from "react";
import {
  BarChart,
  Bar,
  LineChart,
  Line,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import "./App.css";

const API_URL = "http://localhost:8000";
const REFRESH_INTERVAL = 30000;

function App() {
  const [page, setPage] = useState("batch");

  return (
    <div className="app">
      <header className="header">
        <div>
          <h1>ATLAS</h1>
          <p>Financial Data Platform</p>
        </div>

        <nav className="navigation">
          <button
            className={page === "batch" ? "nav-button active" : "nav-button"}
            onClick={() => setPage("batch")}
          >
            Batch Analytics
          </button>

          <button
            className={page === "streaming" ? "nav-button active" : "nav-button"}
            onClick={() => setPage("streaming")}
          >
            Market Live
          </button>

          <button
            className={page === "unified" ? "nav-button active" : "nav-button"}
            onClick={() => setPage("unified")}
          >
            Unified Analytics
          </button>
        </nav>
      </header>

      {page === "batch" && <BatchDashboard />}
      {page === "streaming" && <StreamingDashboard />}
      {page === "unified" && <UnifiedDashboard />}
    </div>
  );
}

function BatchDashboard() {
  const [stocks, setStocks] = useState([]);
  const [selectedTicker, setSelectedTicker] = useState("AAPL");
  const [stock, setStock] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetch(`${API_URL}/stocks`)
      .then((response) => {
        if (!response.ok) throw new Error("Failed to fetch stocks");
        return response.json();
      })
      .then((data) => {
        setStocks(data);

        if (data.length > 0) {
          setSelectedTicker(data[0].ticker);
        } else {
          setLoading(false);
        }
      })
      .catch((err) => {
        setError(err.message);
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    if (!selectedTicker) return;

    fetch(`${API_URL}/stocks/${selectedTicker}`)
      .then((response) => {
        if (!response.ok) throw new Error("Failed to fetch stock data");
        return response.json();
      })
      .then((data) => {
        setStock(data);
        setError(null);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [selectedTicker]);

  if (loading && !stock) {
    return <div className="status">Loading Atlas...</div>;
  }

  if (error) {
    return <div className="status error">{error}</div>;
  }

  if (!stock) {
    return <div className="status">No stock data available.</div>;
  }

  const chartData = [
    { name: "First Close", value: Number(stock.first_close) },
    { name: "Latest Close", value: Number(stock.latest_close) },
  ];

  return (
    <main>
      <section className="page-heading">
        <div>
          <h2>Batch Analytics</h2>
          <p>Historical stock performance and daily OHLC analytics</p>
        </div>

        <select
          value={selectedTicker}
          onChange={(event) => {
            setLoading(true);
            setError(null);
            setSelectedTicker(event.target.value);
          }}
        >
          {stocks.map((item) => (
            <option key={item.ticker} value={item.ticker}>
              {item.ticker}
            </option>
          ))}
        </select>
      </section>

      <section className="hero">
        <h2>{stock.ticker}</h2>
        <p>{stock.first_date} → {stock.latest_date}</p>
      </section>

      <section className="metrics">
        <MetricCard
          title="Latest Close"
          value={`$${Number(stock.latest_close).toFixed(2)}`}
        />
        <MetricCard
          title="Total Return"
          value={`${Number(stock.total_return_pct).toFixed(2)}%`}
        />
        <MetricCard title="Trading Days" value={stock.trading_days} />
        <MetricCard
          title="Total Volume"
          value={Number(stock.total_volume).toLocaleString()}
        />
      </section>

      <section className="content-grid">
        <div className="card chart-card">
          <h3>Price Comparison</h3>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="name" />
              <YAxis />
              <Tooltip />
              <Bar dataKey="value" fill="#2563eb" />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="card">
          <h3>Performance</h3>
          <Stat
            label="First Close"
            value={`$${Number(stock.first_close).toFixed(2)}`}
          />
          <Stat
            label="Latest Close"
            value={`$${Number(stock.latest_close).toFixed(2)}`}
          />
          <Stat
            label="Average Daily Return"
            value={`${Number(stock.average_daily_return_pct).toFixed(2)}%`}
          />
          <Stat
            label="Best Day"
            value={`${Number(stock.best_day_return_pct).toFixed(2)}%`}
          />
          <Stat
            label="Worst Day"
            value={`${Number(stock.worst_day_return_pct).toFixed(2)}%`}
          />
        </div>
      </section>
    </main>
  );
}

function StreamingDashboard() {
  const [summary, setSummary] = useState([]);
  const [selectedTicker, setSelectedTicker] = useState("AAPL");
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastChecked, setLastChecked] = useState(null);
  const [currentTime, setCurrentTime] = useState(0);

  const fetchStreamingData = useCallback(async () => {
    try {
      const summaryResponse = await fetch(`${API_URL}/streaming/summary`);

      if (!summaryResponse.ok) {
        throw new Error("Failed to fetch streaming summary");
      }

      const summaryData = await summaryResponse.json();
      setSummary(summaryData);

      const ticker = summaryData.some(
        (item) => item.symbol === selectedTicker
      )
        ? selectedTicker
        : summaryData[0]?.symbol;

      if (!ticker) {
        setHistory([]);
        setError("No streaming data available.");
        return;
      }

      if (ticker !== selectedTicker) {
        setSelectedTicker(ticker);
      }

      const historyResponse = await fetch(`${API_URL}/streaming/${ticker}`);

      if (!historyResponse.ok) {
        throw new Error("Failed to fetch ticker history");
      }

      const historyData = await historyResponse.json();

      setHistory(historyData);
      setError(null);
      setLastChecked(new Date());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedTicker]);

  useEffect(() => {
    const initialFetch = setTimeout(() => {
      fetchStreamingData();
    }, 0);

    const interval = setInterval(
      fetchStreamingData,
      REFRESH_INTERVAL
    );

    return () => {
      clearTimeout(initialFetch);
      clearInterval(interval);
    };
  }, [fetchStreamingData]);

  useEffect(() => {
    const interval = setInterval(() => {
      setCurrentTime(Date.now());
    }, 1000);

    return () => clearInterval(interval);
  }, []);

  const selected = summary.find(
    (item) => item.symbol === selectedTicker
  );

  const chartData = [...history].reverse().map((item) => ({
    time: new Date(item.window_end).toLocaleString(),
    price: Number(item.average_price),
    quantity: Number(item.total_quantity),
    trades: Number(item.total_trades),
  }));

  const latestTimestamp = selected?.latest_window_end
    ? new Date(selected.latest_window_end)
    : null;

  const isStale = latestTimestamp
    ? currentTime === 0 ||
      currentTime - latestTimestamp.getTime() > 5 * 60 * 1000
    : true;

  if (loading && summary.length === 0) {
    return <div className="status">Loading streaming analytics...</div>;
  }

  if (error && summary.length === 0) {
    return <div className="status error">{error}</div>;
  }

  if (!selected) {
    return <div className="status">No streaming metrics available.</div>;
  }

  return (
    <main>
      <section className="page-heading">
        <div>
          <h2>Market Live</h2>
          <p>Kafka-powered market trade analytics</p>
        </div>

        <select
          value={selectedTicker}
          onChange={(event) => {
            setLoading(true);
            setSelectedTicker(event.target.value);
          }}
        >
          {summary.map((item) => (
            <option key={item.symbol} value={item.symbol}>
              {item.symbol}
            </option>
          ))}
        </select>
      </section>

      <section className="stream-status">
        <div className="status-indicator">
          <span className={isStale ? "status-dot stale" : "status-dot"} />
          <strong>{isStale ? "Data is stale" : "Recently updated"}</strong>
          <span>
            {latestTimestamp
              ? latestTimestamp.toLocaleString()
              : "No timestamp"}
          </span>
        </div>

        <span className="refresh-text">
          Last checked: {lastChecked ? lastChecked.toLocaleTimeString() : "Checking..."}
        </span>
      </section>

      {error && (
        <p className="inline-error">
          {error} — showing last available data.
        </p>
      )}

      <section className="hero">
        <h2>{selected.symbol}</h2>
        <p>Aggregated market trade metrics</p>
      </section>

      <section className="metrics">
        <MetricCard
          title="Latest Average Price"
          value={`$${Number(selected.latest_average_price).toFixed(2)}`}
        />
        <MetricCard
          title="Total Trades"
          value={Number(selected.total_trades).toLocaleString()}
        />
        <MetricCard
          title="Total Quantity"
          value={Number(selected.total_quantity).toLocaleString()}
        />
        <MetricCard
          title="Aggregation Windows"
          value={selected.total_windows}
        />
      </section>

      <section className="content-grid streaming-charts">
        <div className="card chart-card">
          <h3>Average Trade Price</h3>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="time" tick={{ fontSize: 11 }} />
              <YAxis domain={["auto", "auto"]} />
              <Tooltip />
              <Line
                type="monotone"
                dataKey="price"
                stroke="#2563eb"
                strokeWidth={2}
                dot={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <div className="card chart-card">
          <h3>Trade Quantity by Window</h3>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="time" tick={{ fontSize: 11 }} />
              <YAxis />
              <Tooltip />
              <Bar dataKey="quantity" fill="#0d9488" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card activity-card">
        <h3>Recent Market Activity</h3>
        <div className="table-wrapper">
          <table>
            <thead>
              <tr>
                <th>Window End</th>
                <th>Average Price</th>
                <th>Quantity</th>
                <th>Trades</th>
              </tr>
            </thead>
            <tbody>
              {history.map((item) => (
                <tr key={`${item.symbol}-${item.window_start}`}>
                  <td>{new Date(item.window_end).toLocaleString()}</td>
                  <td>${Number(item.average_price).toFixed(2)}</td>
                  <td>{Number(item.total_quantity).toLocaleString()}</td>
                  <td>{item.total_trades}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}

function UnifiedDashboard() {
  const [summary, setSummary] = useState([]);
  const [selectedTicker, setSelectedTicker] = useState("AAPL");
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastChecked, setLastChecked] = useState(null);

  const fetchUnifiedData = useCallback(async () => {
    try {
      const summaryResponse = await fetch(`${API_URL}/unified/summary`);

      if (!summaryResponse.ok) {
        throw new Error("Failed to fetch unified summary");
      }

      const summaryData = await summaryResponse.json();
      setSummary(summaryData);

      const ticker = summaryData.some(
        (item) => item.ticker === selectedTicker
      )
        ? selectedTicker
        : summaryData[0]?.ticker;

      if (!ticker) {
        setHistory([]);
        setError("No unified analytics available.");
        return;
      }

      if (ticker !== selectedTicker) {
        setSelectedTicker(ticker);
      }

      const historyResponse = await fetch(`${API_URL}/unified/${ticker}`);

      if (!historyResponse.ok) {
        throw new Error("Failed to fetch unified ticker history");
      }

      const historyData = await historyResponse.json();

      setHistory(historyData);
      setError(null);
      setLastChecked(new Date());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedTicker]);

  useEffect(() => {
    const initialFetch = setTimeout(() => {
      fetchUnifiedData();
    }, 0);

    const interval = setInterval(
      fetchUnifiedData,
      REFRESH_INTERVAL
    );

    return () => {
      clearTimeout(initialFetch);
      clearInterval(interval);
    };
  }, [fetchUnifiedData]);

  const selected = summary.find(
    (item) => item.ticker === selectedTicker
  );

  const chartData = [...history].reverse().map((item) => ({
    date: item.date,
    close: Number(item.close),
    streamingPrice:
      item.average_stream_price == null
        ? null
        : Number(item.average_stream_price),
  }));

  if (loading && summary.length === 0) {
    return <div className="status">Loading unified analytics...</div>;
  }

  if (error && summary.length === 0) {
    return <div className="status error">{error}</div>;
  }

  if (!selected) {
    return <div className="status">No unified analytics available.</div>;
  }

  return (
    <main>
      <section className="page-heading">
        <div>
          <h2>Unified Analytics</h2>
          <p>Combined historical stock and streaming market analytics</p>
        </div>

        <select
          value={selectedTicker}
          onChange={(event) => {
            setLoading(true);
            setSelectedTicker(event.target.value);
          }}
        >
          {summary.map((item) => (
            <option key={item.ticker} value={item.ticker}>
              {item.ticker}
            </option>
          ))}
        </select>
      </section>

      <section className="stream-status">
        <div className="status-indicator">
          <span
            className={
              Number(selected.days_with_streaming) > 0
                ? "status-dot"
                : "status-dot stale"
            }
          />
          <strong>
            {Number(selected.days_with_streaming) > 0
              ? "Streaming data integrated"
              : "No streaming data available"}
          </strong>
          <span>{selected.days_with_streaming} days with streaming data</span>
        </div>

        <span className="refresh-text">
          Last checked: {lastChecked ? lastChecked.toLocaleTimeString() : "Checking..."}
        </span>
      </section>

      {error && (
        <p className="inline-error">
          {error} — showing last available data.
        </p>
      )}

      <section className="hero">
        <h2>{selected.ticker}</h2>
        <p>{selected.first_date} → {selected.latest_date}</p>
      </section>

      <section className="metrics">
        <MetricCard
          title="Latest Historical Close"
          value={`$${Number(selected.latest_close).toFixed(2)}`}
        />
        <MetricCard
          title="Total Historical Volume"
          value={Number(selected.total_volume).toLocaleString()}
        />
        <MetricCard
          title="Streaming Trades"
          value={Number(selected.total_streaming_trades).toLocaleString()}
        />
        <MetricCard
          title="Streaming Quantity"
          value={Number(selected.total_streaming_quantity).toLocaleString()}
        />
      </section>

      <section className="metrics">
        <MetricCard title="Trading Days" value={selected.trading_days} />
        <MetricCard
          title="Streaming Windows"
          value={Number(selected.total_streaming_windows).toLocaleString()}
        />
        <MetricCard
          title="Days With Streaming"
          value={selected.days_with_streaming}
        />
        <MetricCard
          title="Average Streaming Price"
          value={
            selected.avg_streaming_price == null
              ? "N/A"
              : `$${Number(selected.avg_streaming_price).toFixed(2)}`
          }
        />
      </section>

      <section className="content-grid streaming-charts">
        <div className="card chart-card">
          <h3>Historical Close vs Streaming Price</h3>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis domain={["auto", "auto"]} />
              <Tooltip />
              <Line
                type="monotone"
                dataKey="close"
                name="Historical Close"
                stroke="#2563eb"
                strokeWidth={2}
                dot={false}
                connectNulls
              />
              <Line
                type="monotone"
                dataKey="streamingPrice"
                name="Average Streaming Price"
                stroke="#0d9488"
                strokeWidth={2}
                dot
                connectNulls={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <div className="card">
          <h3>Unified Pipeline Summary</h3>
          <Stat label="First Trading Date" value={selected.first_date} />
          <Stat label="Latest Trading Date" value={selected.latest_date} />
          <Stat
            label="Latest Historical Close"
            value={`$${Number(selected.latest_close).toFixed(2)}`}
          />
          <Stat
            label="Average Streaming Price"
            value={
              selected.avg_streaming_price == null
                ? "N/A"
                : `$${Number(selected.avg_streaming_price).toFixed(2)}`
            }
          />
          <Stat
            label="Streaming Coverage"
            value={`${selected.days_with_streaming} / ${selected.trading_days} days`}
          />
        </div>
      </section>

      <section className="card activity-card">
        <h3>Unified Daily Analytics</h3>
        <div className="table-wrapper">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Close</th>
                <th>Volume</th>
                <th>Streaming Price</th>
                <th>Streaming Trades</th>
                <th>Streaming Quantity</th>
                <th>Windows</th>
              </tr>
            </thead>
            <tbody>
              {history.map((item) => (
                <tr key={`${item.ticker}-${item.date}`}>
                  <td>{item.date}</td>
                  <td>${Number(item.close).toFixed(2)}</td>
                  <td>{Number(item.volume).toLocaleString()}</td>
                  <td>
                    {item.average_stream_price == null
                      ? "—"
                      : `$${Number(item.average_stream_price).toFixed(2)}`}
                  </td>
                  <td>
                    {Number(item.streaming_total_trades || 0).toLocaleString()}
                  </td>
                  <td>
                    {Number(item.streaming_total_quantity || 0).toLocaleString()}
                  </td>
                  <td>{Number(item.streaming_window_count || 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}

function MetricCard({ title, value }) {
  return (
    <div className="metric-card">
      <span>{title}</span>
      <strong>{value}</strong>
    </div>
  );
}

function Stat({ label, value }) {
  return (
    <div className="stat">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

export default App;
