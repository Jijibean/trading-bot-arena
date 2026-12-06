// Get Started page: build a bot from a strategy's settings, test it, add it.
const form = document.getElementById("builder");
const strategySel = document.getElementById("strategy");
const paramsEl = document.getElementById("params");
const errEl = document.getElementById("build-error");
const okEl = document.getElementById("build-ok");
const RISK_KEYS = ["max_position", "max_drawdown_pct"]; // shared settings go last
let schemas = {};

function stepFor(prop) {
  if (prop.type === "integer") return 1;
  const span = prop.maximum - prop.minimum;
  return span <= 5 ? 0.05 : span <= 30 ? 0.1 : 0.5;
}

// One slider + number box per setting, using the defaults and limits
// from the Pydantic classes (so the form can never drift from the backend).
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

// Keep each slider and its number box in sync.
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
  const bot = currentBot();
  const mine = loadMyBots();
  const taken = [...HOUSE_BOTS, ...mine].some(b => b.name.toLowerCase() === bot.name.toLowerCase());
  if (taken) { errEl.textContent = `There's already a bot called "${bot.name}". Pick another name.`; return; }
  try {
    await runRound([bot]); // let the server validate the settings first
  } catch (err) {
    errEl.textContent = err.message;
    return;
  }
  mine.push(bot);
  saveMyBots(mine);
  renderMyBots();
  okEl.hidden = false;
  okEl.innerHTML = `Added <strong>${esc(bot.name)}</strong>. It will play in the next Arena round. <a href="/">Go to the Arena &rarr;</a>`;
}

function renderMyBots() {
  const bots = loadMyBots();
  const list = document.getElementById("my-bots");
  list.innerHTML = bots.length
    ? bots.map((b, i) => `<li><span><strong>${esc(b.name)}</strong> <span class="muted">· ${esc(strategyLabel(b))}</span></span>
        <button class="link-btn" data-i="${i}">Remove</button></li>`).join("")
    : `<li class="muted">No bots yet.</li>`;
}

document.getElementById("my-bots").addEventListener("click", e => {
  if (e.target.dataset.i === undefined) return;
  const bots = loadMyBots();
  bots.splice(Number(e.target.dataset.i), 1);
  saveMyBots(bots);
  renderMyBots();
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
