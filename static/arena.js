const boardEl = document.getElementById("board");
const errorEl = document.getElementById("error");
const runBtn = document.getElementById("run");
const marketSvg = document.getElementById("market");
const historyEl = document.getElementById("history");
let currentId = null;
let latestId = null;
let nextRoundAt = null;
let checking = false;
const nextEl = document.getElementById("next-round");
const HOUSE_COUNT = 4;

function settingsText(bot) {
  const entries = Object.entries(bot.params || {});
  if (!entries.length) return "Default settings";
  return entries.map(([k, v]) => `${PARAM_INFO[k] ? PARAM_INFO[k][0] : k}: ${v}`).join(" · ");
}

function row(bot, rank) {
  const rankCell = rank <= 3 ? `<span class="rank-${rank}">${rank}</span>` : rank;
  const halted = bot.error
    ? `<span class="tag red" title="${esc(bot.error)}">Crashed</span>`
    : bot.halted ? `<span class="tag red" title="Hit its risk limit and was stopped">Halted</span>` : "";
  return `
    <tr class="bot-row">
      <td>${rankCell}</td>
      <td><span class="bot-name">${esc(bot.name)}</span>${halted}</td>
      <td>${esc(bot.owner || "—")}</td>
      <td>${esc(strategyLabel(bot))}</td>
      <td class="num">${bot.sharpe.toFixed(2)}</td>
      <td class="num ${signClass(bot.return_pct)}">${pct(bot.return_pct)}</td>
      <td class="num neg">${bot.max_drawdown_pct > 0 ? "−" + bot.max_drawdown_pct.toFixed(2) + "%" : "0.00%"}</td>
      <td class="num">${bot.trades}</td>
    </tr>
    <tr class="details" hidden><td></td><td colspan="7">
      ${esc(STRATEGY_INFO[bot.strategy] ? STRATEGY_INFO[bot.strategy].desc : "")}<br>
      <span class="mono">${esc(settingsText(bot))}</span>
      ${bot.error ? `<br><span class="neg">${esc(bot.error)}</span>` : ""}
    </td></tr>`;
}

function benchmarkRow(bot) {
  return `
    <tr class="benchmark">
      <td>–</td>
      <td><strong>Buy &amp; Hold</strong><span class="tag">The bar to beat</span></td>
      <td>—</td>
      <td>Buy and hold the market</td>
      <td class="num">${bot.sharpe.toFixed(2)}</td>
      <td class="num ${signClass(bot.return_pct)}">${pct(bot.return_pct)}</td>
      <td class="num neg">${bot.max_drawdown_pct > 0 ? "−" + bot.max_drawdown_pct.toFixed(2) + "%" : "0.00%"}</td>
      <td class="num">${bot.trades}</td>
    </tr>`;
}

function showRound(data) {
  currentId = data.id;
  document.getElementById("seed").textContent = data.seed;
  document.getElementById("round-label").textContent = `Round #${data.id} · ${when(data.created_at)}`;
  const mr = document.getElementById("market-return");
  mr.textContent = pct(data.market_return_pct);
  mr.className = signClass(data.market_return_pct);
  replaceChart(marketSvg, data.prices);

  const bots = data.results.filter(r => r.strategy !== "buy_and_hold");
  const bench = data.results.find(r => r.strategy === "buy_and_hold");
  boardEl.innerHTML = bots.map((b, i) => row(b, i + 1)).join("") + (bench ? benchmarkRow(bench) : "");

  const saved = data.results.length - HOUSE_COUNT;
  document.getElementById("board-note").textContent = saved > 0
    ? `${saved} saved ${saved === 1 ? "bot" : "bots"} played against the house bots.`
    : "Only house bots played. Build your own on Get Started.";
  history.replaceState(null, "", `/?round=${data.id}`);
  markActive();
}

function markActive() {
  historyEl.querySelectorAll("tr.round-row").forEach(tr => {
    tr.classList.toggle("active", Number(tr.dataset.id) === currentId);
  });
}

async function renderHistory() {
  const rounds = await listRounds();
  historyEl.innerHTML = rounds.length
    ? rounds.map(r => `
      <tr class="round-row" data-id="${r.id}">
        <td>#${r.id}</td>
        <td>${esc(when(r.created_at))}</td>
        <td class="mono">${r.seed}</td>
        <td>${esc(r.winner || "—")}</td>
        <td class="num">${r.bots}</td>
        <td class="num ${signClass(r.market_return_pct)}">${pct(r.market_return_pct)}</td>
      </tr>`).join("")
    : `<tr><td colspan="6" class="empty">No rounds yet.</td></tr>`;
  latestId = rounds.length ? rounds[0].id : null;
  markActive();
  return rounds;
}

async function guard(task) {
  runBtn.disabled = true;
  errorEl.textContent = "";
  try {
    await task();
  } catch (e) {
    errorEl.textContent = "Couldn't load the round: " + e.message;
  } finally {
    runBtn.disabled = false;
  }
}

function play() {
  return guard(async () => {
    showRound(await runRound());
    await renderHistory();
  });
}

function openRound(id) {
  return guard(async () => showRound(await getRound(id)));
}

async function loadSchedule() {
  try {
    const s = await getSchedule();
    nextRoundAt = s.seconds_left === null ? null : Date.now() + s.seconds_left * 1000;
  } catch {
    nextRoundAt = null;
  }
  tick();
}

async function checkForNewRound() {
  const wasOnLatest = currentId === latestId;
  try {
    const rounds = await renderHistory();
    if (rounds.length && wasOnLatest && rounds[0].id !== currentId) await openRound(rounds[0].id);
  } catch {}
  await loadSchedule();
  checking = false;
}

function tick() {
  if (nextRoundAt === null) {
    nextEl.textContent = "";
    return;
  }
  const left = Math.max(0, Math.round((nextRoundAt - Date.now()) / 1000));
  const m = Math.floor(left / 60);
  const s = String(left % 60).padStart(2, "0");
  nextEl.textContent = left > 0 ? `Next round in ${m}:${s}` : "Next round starting…";
  if (left === 0 && !checking) {
    checking = true;
    setTimeout(checkForNewRound, 1500);
  }
}

setInterval(tick, 1000);

async function start() {
  const wanted = new URLSearchParams(location.search).get("round");
  const rounds = await renderHistory().catch(() => []);
  if (wanted) return openRound(wanted);
  if (rounds.length) return openRound(rounds[0].id);
  return play();
}

historyEl.addEventListener("click", e => {
  const tr = e.target.closest("tr.round-row");
  if (tr) {
    openRound(tr.dataset.id);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
});

boardEl.addEventListener("click", e => {
  const tr = e.target.closest("tr.bot-row");
  if (tr) tr.nextElementSibling.hidden = !tr.nextElementSibling.hidden;
});

runBtn.addEventListener("click", play);
start().then(loadSchedule);
