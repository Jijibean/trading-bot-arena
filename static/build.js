const form = document.getElementById("builder");
const strategySel = document.getElementById("strategy");
const paramsEl = document.getElementById("params");
const errEl = document.getElementById("build-error");
const okEl = document.getElementById("build-ok");
const RISK_KEYS = ["max_position", "max_drawdown_pct"];
let schemas = {};

function stepFor(prop) {
  if (prop.type === "integer") return 1;
  const span = prop.maximum - prop.minimum;
  return span <= 5 ? 0.05 : span <= 30 ? 0.1 : 0.5;
}

function renderParams() {
  const schema = schemas[strategySel.value];
  document.getElementById("strategy-desc").textContent = STRATEGY_INFO[strategySel.value].desc;
  const keys = Object.keys(schema.properties);
  keys.sort((a, b) => RISK_KEYS.includes(a) - RISK_KEYS.includes(b));
  paramsEl.innerHTML = keys.map(key => {
    const p = schema.properties[key];
    const [label, help] = PARAM_INFO[key] || [p.title, ""];
    const attrs = `min="${p.minimum}" max="${p.maximum}" step="${stepFor(p)}" value="${p.default}"`;
    return `
      <div class="field">
        <label for="p-${key}">${esc(label)}</label>
        <div class="slider-row">
          <input type="range" data-key="${key}" ${attrs} aria-label="${esc(label)}">
          <input type="number" id="p-${key}" data-key="${key}" ${attrs}>
        </div>
        <div class="help">${esc(help)} (${p.minimum}–${p.maximum})</div>
      </div>`;
  }).join("");
}

paramsEl.addEventListener("input", e => {
  const key = e.target.dataset.key;
  if (!key) return;
  paramsEl.querySelectorAll(`[data-key="${key}"]`).forEach(el => { if (el !== e.target) el.value = e.target.value; });
});

function currentBot() {
  const params = {};
  paramsEl.querySelectorAll('input[type="number"]').forEach(el => { params[el.dataset.key] = Number(el.value); });
  return {
    name: document.getElementById("bot-name").value.trim() || "MyBot",
    owner: document.getElementById("owner").value.trim(),
    strategy: strategySel.value,
    params,
  };
}

async function practice() {
  errEl.textContent = "";
  okEl.hidden = true;
  const bot = currentBot();
  try {
    const data = await runRound([bot, { name: "Buy & Hold", strategy: "buy_and_hold" }]);
    const mine = data.results.find(r => r.strategy !== "buy_and_hold");
    const bench = data.results.find(r => r.strategy === "buy_and_hold");
    document.getElementById("test-result").hidden = false;
    document.getElementById("test-seed").textContent = `Practice market · seed ${data.seed}`;
    const verdict = document.getElementById("test-verdict");
    const beat = mine.sharpe > bench.sharpe;
    verdict.textContent = beat ? "Beat buy and hold" : "Lost to buy and hold";
    verdict.className = beat ? "pos" : "neg";
    replaceChart(document.getElementById("test-chart"), data.prices);
    const r = document.getElementById("r-return");
    r.textContent = pct(mine.return_pct);
    r.className = "value " + signClass(mine.return_pct);
    document.getElementById("r-sharpe").textContent = mine.sharpe.toFixed(2);
    document.getElementById("r-dd").textContent = "−" + mine.max_drawdown_pct.toFixed(2) + "%";
    document.getElementById("r-trades").textContent = mine.trades + (mine.halted ? " (halted)" : "");
    document.getElementById("test-result").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e) {
    errEl.textContent = e.message;
  }
}

async function addToArena(e) {
  e.preventDefault();
  errEl.textContent = "";
  okEl.hidden = true;
  const bot = currentBot();
  try {
    await addBot(bot);
  } catch (err) {
    errEl.textContent = err.message;
    return;
  }
  await renderMyBots();
  okEl.hidden = false;
  okEl.innerHTML = `Added <strong>${esc(bot.name)}</strong>. It will play in the next Arena round. <a href="/">Go to the Arena &rarr;</a>`;
}

async function renderMyBots() {
  const list = document.getElementById("my-bots");
  let bots;
  try {
    bots = await listBots();
  } catch (err) {
    list.innerHTML = `<li class="muted">Couldn't load bots: ${esc(err.message)}</li>`;
    return;
  }
  list.innerHTML = bots.length
    ? bots.map(b => `<li><span><strong>${esc(b.name)}</strong> <span class="muted">· ${esc(b.owner || "anonymous")} · ${esc(strategyLabel(b))}</span></span>
        <button class="link-btn" data-id="${b.id}">Remove</button></li>`).join("")
    : `<li class="muted">No bots yet.</li>`;
}

document.getElementById("my-bots").addEventListener("click", async e => {
  const id = e.target.dataset.id;
  if (id === undefined) return;
  e.target.disabled = true;
  try {
    await deleteBot(id);
  } catch (err) {
    errEl.textContent = err.message;
  }
  await renderMyBots();
});

(async () => {
  schemas = await getStrategies();
  strategySel.innerHTML = Object.keys(schemas)
    .filter(k => k !== "buy_and_hold")
    .map(k => `<option value="${k}">${STRATEGY_INFO[k] ? STRATEGY_INFO[k].label : k}</option>`)
    .join("");
  renderParams();
  renderMyBots();
})();

strategySel.addEventListener("change", renderParams);
document.getElementById("test").addEventListener("click", practice);
form.addEventListener("submit", addToArena);
