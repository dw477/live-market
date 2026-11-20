const { createApp, ref, computed, onMounted } = Vue;
const { createChart, CandlestickSeries, HistogramSeries, LineSeries, createSeriesMarkers } = LightweightCharts;

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const usd = value => money.format(value);
const utc = value => value == null ? "—" : new Date(value).toISOString().slice(0, 19).replace("T", " ");

const AccountSummary = {
  props: ["account"],
  setup: () => ({ usd }),
  template: `
    <dl v-if="account" class="account">
      <div><dt>Cash</dt><dd>{{ usd(account.cash) }}</dd></div>
      <div><dt>Position</dt><dd>{{ account.position.toFixed(2) }} BTC</dd></div>
      <div><dt>Equity</dt><dd>{{ usd(account.equity) }}</dd></div>
      <div><dt>Realized P&amp;L</dt><dd>{{ usd(account.realized) }}</dd></div>
      <div><dt>Unrealized P&amp;L</dt><dd>{{ usd(account.unrealized) }}</dd></div>
      <div><dt>Return</dt><dd>{{ account.return_pct.toFixed(2) }}%</dd></div>
    </dl>`,
};

const OrderHistory = {
  props: ["orders"],
  setup: () => ({ usd, utc }),
  template: `
    <div v-if="orders.length" class="order-scroll">
      <table>
        <caption>Orders and fills · UTC</caption>
        <thead><tr><th scope="col">Order</th><th scope="col">Signal</th><th scope="col">Placed</th>
          <th scope="col">Fill</th><th scope="col">Status</th></tr></thead>
        <tbody><tr v-for="order in orders" :key="order.id">
          <th scope="row">#{{ order.id }} {{ order.side }} {{ order.quantity }} BTC</th>
          <td>{{ utc(order.signal_ms) }}<small>{{ usd(order.signal_price) }} · Observation #{{ order.signal_observation_id }}</small></td>
          <td>{{ utc(order.order_ms) }}</td>
          <td>{{ utc(order.fill_ms) }}<small v-if="order.fill_ms != null">{{ usd(order.fill_price) }} · Observation #{{ order.fill_observation_id }}</small></td>
          <td class="order-status">{{ order.status }}<small v-if="order.reason">{{ order.reason }}</small></td>
        </tr></tbody>
      </table>
    </div>
    <p v-else class="detail">No orders yet.</p>`,
};

createApp({
  components: { AccountSummary, OrderHistory },
  setup() {
    const chartElement = ref(null);
    const connected = ref(false);
    const status = ref({});
    const recorded = ref(null);
    const current = ref(null);
    const replaying = ref(false);
    const notice = ref("");
    const now = ref(Date.now());
    const liveRows = new Map();
    const replayRows = new Map();
    const replayAccount = ref(null);
    const replayOrders = ref(new Map());
    const backtestResult = ref(null);
    const backtestState = ref("");
    const backtestLoading = ref(false);
    const indicatorPoints = ref([]);
    let livePoints = [];
    let replayPoints = [];
    let chart, candles, volume, shortLine, longLine, crossoverMarkers, socket;
    let replayRun = 0;
    let indicatorRequest = 0;

    const feedState = computed(() => replaying.value ? "replay" :
      connected.value ? status.value.state || "connecting" : "local connection lost");
    const source = computed(() => replaying.value ? recorded.value?.source_ms : status.value.source_ms);
    const sourceTime = computed(() => source.value ?
      new Date(source.value).toISOString().slice(11, 23) : "—");
    const age = computed(() => {
      if (!source.value) return "—";
      const end = replaying.value ? recorded.value.receipt_ms : now.value;
      return Math.max(0, (end - source.value) / 1000).toFixed(1) + " s";
    });
    const observationLabel = computed(() => {
      const id = replaying.value ? recorded.value?.id : status.value.observation_id;
      return id ? "#" + id : "—";
    });
    const candleState = computed(() => current.value ?
      current.value.complete ? "Last candle complete" : "Open candle · awaiting close" : "");
    const lastIndicator = computed(() => indicatorPoints.value.at(-1));
    const lastCross = computed(() => indicatorPoints.value.findLast(point => point.crossover));
    const paperOrders = computed(() => Array.from(replayOrders.value.values()));

    function renderIndicators() {
      const points = replaying.value ? replayPoints : livePoints;
      const displayedRows = replaying.value ? replayRows : liveRows;
      indicatorPoints.value = points.filter(point => displayedRows.has(point.start_ms)).slice(-60);
      shortLine.setData(indicatorPoints.value.map(point => ({ time: point.start_ms / 1000, value: point.sma_short })));
      longLine.setData(indicatorPoints.value.map(point => ({ time: point.start_ms / 1000, value: point.sma_long })));
      crossoverMarkers.setMarkers(indicatorPoints.value.filter(point => point.crossover).map(point => ({
        time: point.start_ms / 1000,
        position: point.crossover === "up" ? "belowBar" : "aboveBar",
        shape: point.crossover === "up" ? "arrowUp" : "arrowDown",
        color: point.crossover === "up" ? "#61d6ae" : "#f17885",
        text: point.crossover === "up" ? "Up cross" : "Down cross",
      })));
    }

    async function refreshLiveIndicators() {
      const request = ++indicatorRequest;
      try {
        const response = await fetch("/api/strategy/indicators");
        if (!response.ok) return;
        const points = await response.json();
        if (request !== indicatorRequest) return;
        livePoints = points;
        if (!replaying.value) renderIndicators();
      } catch {
        // The WebSocket will request fresh indicators after reconnecting.
      }
    }

    function render(fit = false) {
      const rows = [...(replaying.value ? replayRows : liveRows).values()]
        .sort((a, b) => a.start_ms - b.start_ms).slice(-60);
      current.value = rows.at(-1);
      candles.setData(rows.map(row => ({
        time: row.start_ms / 1000, open: row.open, high: row.high, low: row.low, close: row.close,
      })));
      volume.setData(rows.map(row => {
        const time = row.start_ms / 1000;
        if (row.volume === null) return { time };
        return { time, value: row.volume, color: row.close >= row.open ? "#328974" : "#aa525f" };
      }));
      renderIndicators();
      if (fit) chart.timeScale().fitContent();
    }

    function connect() {
      socket = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
      socket.onopen = () => { connected.value = true; };
      socket.onclose = () => {
        connected.value = false;
        if (!replaying.value) notice.value = "Reconnecting to the local backend…";
        setTimeout(connect, 1500);
      };
      socket.onmessage = event => {
        const message = JSON.parse(event.data);
        if (message.type === "status") {
          status.value = message;
          if (!replaying.value) {
            notice.value = message.simulated ? "Simulated outage. The last chart remains visible." :
              message.state === "unavailable" ? "Yahoo quote connection unavailable. Retrying…" :
              message.state === "stale" ? "Latest Yahoo quote is more than 90 seconds old." : "";
          }
          return;
        }
        const firstBar = liveRows.size === 0;
        let refreshIndicators = message.type === "snapshot";
        if (message.type === "snapshot") {
          liveRows.clear();
          for (const row of message.observations) liveRows.set(row.start_ms, row);
          status.value = message.status;
        } else {
          const row = message.observation;
          const previous = liveRows.get(row.start_ms);
          refreshIndicators = Boolean(row.complete && (!previous?.complete || previous.close !== row.close));
          if (liveRows.size >= 60 && !liveRows.has(row.start_ms)) {
            const oldest = Math.min(...liveRows.keys());
            if (row.start_ms < oldest) return;
            liveRows.delete(oldest);
          }
          liveRows.set(row.start_ms, row);
        }
        if (!replaying.value) render(message.type === "snapshot" || firstBar);
        if (refreshIndicators) refreshLiveIndicators();
      };
    }

    async function toggleReplay() {
      const run = ++replayRun;
      replaying.value = !replaying.value;
      if (!replaying.value) {
        notice.value = "";
        render(true);
        return;
      }
      replayRows.clear();
      replayPoints = [];
      replayOrders.value.clear();
      replayAccount.value = null;
      recorded.value = null;
      render();
      notice.value = "Loading SQLite observations…";
      try {
        const response = await fetch("/api/strategy/replay");
        if (!response.ok) throw new Error("Replay request failed");
        const { initial_account: initialAccount, frames } = await response.json();
        if (run !== replayRun) return;
        replayAccount.value = initialAccount;
        notice.value = frames.length ? "Playing stored observations in receipt order at a fixed pace." :
          "No stored observations yet.";
        for (const { observation: row, strategy } of frames) {
          if (run !== replayRun) return;
          recorded.value = row;
          replayRows.set(row.start_ms, row);
          if (strategy) {
            if (strategy.indicator) replayPoints.push(strategy.indicator);
            replayAccount.value = strategy.account;
            for (const order of strategy.orders) replayOrders.value.set(order.id, order);
          }
          render(true);
          await new Promise(resolve => setTimeout(resolve, 100));
        }
        if (run === replayRun && frames.length) notice.value = "Replay finished (" + frames.length + " observations).";
      } catch {
        if (run === replayRun) notice.value = "SQLite replay is unavailable.";
      }
    }

    async function runBacktest() {
      backtestLoading.value = true;
      backtestResult.value = null;
      backtestState.value = "Running backtest…";
      try {
        const response = await fetch("/api/strategy/backtest");
        if (!response.ok) throw new Error("Backtest request failed");
        backtestResult.value = await response.json();
        backtestState.value = backtestResult.value.bars ? "" : "No completed candles are available.";
      } catch {
        backtestState.value = "Backtest unavailable. Try again.";
      } finally {
        backtestLoading.value = false;
      }
    }

    function toggleOutage() {
      if (socket?.readyState === WebSocket.OPEN) socket.send("toggle-outage");
    }

    onMounted(() => {
      chart = createChart(chartElement.value, {
        autoSize: true,
        layout: { background: { color: "#161e29" }, textColor: "#a3b1c4", attributionLogo: true },
        grid: { vertLines: { color: "#253140" }, horzLines: { color: "#253140" } },
        timeScale: { timeVisible: true, secondsVisible: false },
      });
      candles = chart.addSeries(CandlestickSeries, {
        upColor: "#61d6ae", downColor: "#f17885", borderVisible: false,
        wickUpColor: "#61d6ae", wickDownColor: "#f17885",
      });
      candles.priceScale().applyOptions({ scaleMargins: { top: .1, bottom: .25 } });
      volume = chart.addSeries(HistogramSeries, {
        priceFormat: { type: "volume" }, priceScaleId: "", lastValueVisible: false, priceLineVisible: false,
      });
      volume.priceScale().applyOptions({ scaleMargins: { top: .78, bottom: 0 } });
      shortLine = chart.addSeries(LineSeries, {
        color: "#67c5f6", lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
      });
      longLine = chart.addSeries(LineSeries, {
        color: "#f4bd73", lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
      });
      crossoverMarkers = createSeriesMarkers(candles, []);
      setInterval(() => { now.value = Date.now(); }, 250);
      connect();
    });

    return { chartElement, connected, status, replaying, notice, feedState, sourceTime,
      age, observationLabel, candleState, lastIndicator, lastCross, replayAccount, paperOrders,
      backtestResult, backtestState, backtestLoading, toggleReplay, toggleOutage, runBacktest, usd, utc };
  },
}).mount("#app");
