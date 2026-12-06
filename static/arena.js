// Arena page: run a round with the house bots plus your bots, then show it.
const boardEl = document.getElementById("board");
const errorEl = document.getElementById("error");
const runBtn = document.getElementById("run");
const marketSvg = document.getElementById("market");
let roundCount = 0;

function settingsText(bot) {
  const entries = Object.entries(bot.params || {});
  if (!entries.length) return "Default settings";
  return entries.map(([k, v]) => `${PARAM_INFO[k] ? PARAM_INFO[k][0] : k}: ${v}`).join(" · ");
}

function row(bot, rank) {
  const rankCell = rank <= 3 ? `<span class="rank-${rank}">${rank}</span>` : rank;
  const halted = bot.halted ? `<span class="tag red" title="Hit its risk limit and was stopped">Halted</span>` : "";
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

async function play() {
  runBtn.disabled = true;
  errorEl.textContent = "";
  const myBots = loadMyBots();
  try {
    const data = await runRound([...HOUSE_BOTS, ...myBots]);
    roundCount += 1;
    document.getElementById("seed").textContent = data.seed;
    document.getElementById("round-label").textContent = `Round ${roundCount} · market move`;
    const mr = document.getElementById("market-return");
    mr.textContent = pct(data.market_return_pct);
    mr.className = signClass(data.market_return_pct);
    replaceChart(marketSvg, data.prices);

    // Rank the competitors; show the benchmark separately at the bottom.
    const bots = data.results.filter(r => r.strategy !== "buy_and_hold");
    const bench = data.results.find(r => r.strategy === "buy_and_hold");
    boardEl.innerHTML = bots.map((b, i) => row(b, i + 1)).join("") + (bench ? benchmarkRow(bench) : "");

    document.getElementById("board-note").textContent = myBots.length
      ? `Includes ${myBots.length === 1 ? "your bot" : `your ${myBots.length} bots`} from this browser.`
      : "Only house bots are playing. Build your own on Get Started.";
  } catch (e) {
    errorEl.textContent = "Couldn't run the round: " + e.message;
  } finally {
    runBtn.disabled = false;
  }
}

// Click a bot row to show or hide its settings.
boardEl.addEventListener("click", e => {
  const tr = e.target.closest("tr.bot-row");
  if (tr) tr.nextElementSibling.hidden = !tr.nextElementSibling.hidden;
});

runBtn.addEventListener("click", play);
play();
