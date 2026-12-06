// Shared helpers used by every page.

// The house bots that play every round. Users' bots are added next to them.
const HOUSE_BOTS = [
  { name: "HouseMomentum", owner: "arena", strategy: "momentum", params: {} },
  { name: "HouseMeanRevert", owner: "arena", strategy: "mean_reversion", params: {} },
  { name: "HouseBreakout", owner: "arena", strategy: "breakout", params: {} },
  { name: "Buy & Hold", owner: "", strategy: "buy_and_hold", params: {} },
];

const STRATEGY_INFO = {
  momentum: {
    label: "Momentum",
    desc: "Follows the trend: buys after the price rises, shorts after it falls.",
    key: "lookback",
  },
  mean_reversion: {
    label: "Mean Reversion",
    desc: "Bets that prices snap back: shorts when the price is far above its average, buys when far below.",
    key: "entry_z",
  },
  breakout: {
    label: "Breakout",
    desc: "Waits for the price to escape its recent high-low range, then rides the move with a stop loss.",
    key: "channel",
  },
  buy_and_hold: {
    label: "Buy and hold",
    desc: "Buys on the first tick and never sells. The benchmark every bot should beat.",
    key: null,
  },
};

const PARAM_INFO = {
  lookback: ["Lookback", "How many ticks back to measure the trend."],
  threshold_pct: ["Trend threshold (%)", "How big a move counts as a trend."],
  window: ["Average window", "How many ticks to average over."],
  entry_z: ["Entry distance (z)", "How far from average (in std devs) before trading."],
  exit_z: ["Exit distance (z)", "Close the trade once the price is this close to average."],
  channel: ["Channel length", "How many ticks define the recent high-low range."],
  stop_loss_pct: ["Stop loss (%)", "Exit if a trade moves this much against you."],
  max_position: ["Position size (shares)", "How many shares the bot holds when fully in."],
  max_drawdown_pct: ["Risk limit (%)", "Stop the bot if it loses this much from its peak."],
};

// ---------- your bots (kept in this browser until the database step) ----------
function loadMyBots() {
  try { return JSON.parse(localStorage.getItem("myBots") || "[]"); } catch { return []; }
}
function saveMyBots(bots) {
  try { localStorage.setItem("myBots", JSON.stringify(bots)); } catch { /* private mode */ }
}

// ---------- API ----------
async function runRound(bots, seed) {
  const body = { bots };
  if (seed !== undefined) body.seed = seed;
  const res = await fetch("/api/round", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail));
  return data;
}

async function getStrategies() {
  const res = await fetch("/api/strategies");
  return res.json();
}

// ---------- formatting ----------
function pct(x) { return (x >= 0 ? "+" : "") + x.toFixed(2) + "%"; }
function signClass(x) { return x >= 0 ? "pos" : "neg"; }
function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
function strategyLabel(bot) {
  const info = STRATEGY_INFO[bot.strategy];
  if (!info) return bot.strategy;
  if (!info.key) return info.label;
  const value = bot.params && bot.params[info.key] !== undefined ? bot.params[info.key] : "default";
  return `${info.label} (${PARAM_INFO[info.key][0].toLowerCase()} ${value})`;
}

// ---------- price chart (plain SVG, no library) ----------
function drawChart(svg, prices, opts = {}) {
  const w = svg.clientWidth || 800;
  const h = svg.clientHeight || 260;
  const pad = opts.axes === false ? { l: 0, r: 0, t: 6, b: 6 } : { l: 44, r: 8, t: 10, b: 28 };
  const min = Math.min(...prices), max = Math.max(...prices);
  const span = max - min || 1;
  const x = i => pad.l + (i / (prices.length - 1)) * (w - pad.l - pad.r);
  const y = p => pad.t + (1 - (p - min) / span) * (h - pad.t - pad.b);
  const id = "g" + Math.random().toString(36).slice(2, 8);
  const color = prices[prices.length - 1] >= prices[0] ? "#3ddc84" : "#ff6b6b"; // green up, red down

  let line = "";
  const step = Math.max(1, Math.floor(prices.length / w)); // ~1 point per pixel
  for (let i = 0; i < prices.length; i += step) line += (i ? "L" : "M") + x(i).toFixed(1) + "," + y(prices[i]).toFixed(1);
  line += "L" + x(prices.length - 1).toFixed(1) + "," + y(prices[prices.length - 1]).toFixed(1);
  const area = line + `L${x(prices.length - 1)},${h - pad.b}L${x(0)},${h - pad.b}Z`;

  let axes = "";
  if (opts.axes !== false) {
    for (let k = 0; k <= 4; k++) {
      const p = min + (span * k) / 4, yy = y(p);
      axes += `<line class="grid" x1="${pad.l}" x2="${w - pad.r}" y1="${yy}" y2="${yy}"/>`;
      axes += `<text x="${pad.l - 8}" y="${yy + 4}" text-anchor="end">${p.toFixed(0)}</text>`;
    }
    const every = prices.length > 1200 ? 250 : prices.length > 300 ? 100 : 50;
    for (let i = 0; i < prices.length; i += every) {
      axes += `<text x="${x(i)}" y="${h - 8}" text-anchor="middle">${i.toLocaleString()}</text>`;
    }
  }

  svg.innerHTML = `
    <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="${color}" stop-opacity="0.28"/>
      <stop offset="1" stop-color="${color}" stop-opacity="0"/>
    </linearGradient></defs>
    ${axes}
    <path d="${area}" fill="url(#${id})"/>
    <path d="${line}" fill="none" stroke="${color}" stroke-width="1.6" stroke-linejoin="round"/>`;
}

// Redraw charts when the window is resized.
const _charts = [];
function chart(svg, prices, opts) { _charts.push([svg, prices, opts]); drawChart(svg, prices, opts); }
function replaceChart(svg, prices, opts) {
  const i = _charts.findIndex(c => c[0] === svg);
  if (i >= 0) _charts.splice(i, 1);
  chart(svg, prices, opts);
}
window.addEventListener("resize", () => _charts.forEach(([s, p, o]) => drawChart(s, p, o)));

// Highlight the current page in the nav.
document.querySelectorAll(".nav-links a").forEach(a => {
  if (a.dataset.page === document.body.dataset.page) a.classList.add("active");
});
