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

function showPractice(data, mine) {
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
}

async function practice(bot, err, ok) {
  err.textContent = "";
  ok.hidden = true;
  try {
    const data = await runRound([bot, { name: "Buy & Hold", strategy: "buy_and_hold" }]);
    const mine = data.results.find(r => r.strategy !== "buy_and_hold");
    if (mine.error) {
      err.textContent = mine.error;
      return;
    }
    showPractice(data, mine);
  } catch (e) {
    err.textContent = e.message;
  }
}

async function submitBot(bot, err, ok) {
  err.textContent = "";
  ok.hidden = true;
  try {
    await addBot(bot);
  } catch (e) {
    err.textContent = e.message;
    return false;
  }
  await renderMyBots();
  ok.hidden = false;
  ok.innerHTML = `Added <strong>${esc(bot.name)}</strong>. It will play in the next Arena round. <a href="/">Go to the Arena &rarr;</a>`;
  return true;
}

function addToArena(e) {
  e.preventDefault();
  submitBot(currentBot(), errEl, okEl);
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
document.getElementById("test").addEventListener("click", () => practice(currentBot(), errEl, okEl));

const uploader = document.getElementById("uploader");
const codeEl = document.getElementById("code");
const upErrEl = document.getElementById("up-error");
const upOkEl = document.getElementById("up-ok");

codeEl.value = `import statistics


def decide(prices, position, state):
    if len(prices) < 50:
        return 0
    fast = statistics.fmean(prices[-10:])
    slow = statistics.fmean(prices[-50:])
    return 100 if fast > slow else -100
`;

codeEl.addEventListener("keydown", e => {
  if (e.key !== "Tab") return;
  e.preventDefault();
  const start = codeEl.selectionStart;
  codeEl.setRangeText("    ", start, codeEl.selectionEnd, "end");
});

document.getElementById("code-file").addEventListener("change", async e => {
  const file = e.target.files[0];
  if (!file) return;
  if (file.size > 20000) {
    upErrEl.textContent = "That file is too big (limit 20,000 characters).";
    return;
  }
  codeEl.value = await file.text();
  document.getElementById("file-label").textContent = `Loaded ${file.name}`;
  const nameEl = document.getElementById("up-name");
  if (!nameEl.value) nameEl.value = file.name.replace(/\.py$/, "").slice(0, 40);
});

function uploadedBot() {
  return {
    name: document.getElementById("up-name").value.trim() || "MyCodeBot",
    owner: document.getElementById("up-owner").value.trim(),
    strategy: "custom",
    params: {
      max_position: Number(document.getElementById("up-position").value),
      max_drawdown_pct: Number(document.getElementById("up-risk").value),
    },
    code: codeEl.value,
  };
}

document.getElementById("up-test").addEventListener("click", () => practice(uploadedBot(), upErrEl, upOkEl));
uploader.addEventListener("submit", e => {
  e.preventDefault();
  submitBot(uploadedBot(), upErrEl, upOkEl);
});
form.addEventListener("submit", addToArena);
