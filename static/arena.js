import { mountEditor } from "/static/vendor/editor.js";

const $ = id => document.getElementById(id);
const form = $("tester"), strategy = $("strategy"), market = $("market"), kind = $("test-kind");
const run = $("run"), stop = $("stop"), resultEl = $("result"), errorEl = $("error");
const marketNames = { bull: "Bull", bear: "Bear", sideways: "Sideways" };
const runNames = { single: "Run bot", robustness: "Run 20 markets", daily: "Run daily challenge" };
let starters = [], currentStarter = "", loaded = false, busy = false, worker = null, task = null;
let runSerial = 0, modeSerial = 0, runTimer = null, controller = null, lastResult = null, lastCode = "";
let draftTimer = null, logs = [], resultContext = "";
const DRAFT_PREFIX = "botarena.python-draft.v1.";
const LAST_STARTER_KEY = "botarena.last-starter.v1";

function addLog(message) {
  const value = String(message).slice(0, 1000);
  logs.push(value);
  logs = logs.slice(-60);
  $("run-console").textContent = logs.join("\n") || "No output yet.";
  $("console-count").textContent = logs.length ? `${logs.length} lines` : "";
}
function status(message, state = "ready") {
  $("execution-label").textContent = message;
  $("execution-status").className = `execution-status ${state}`;
}
function showError(message, line = null) {
  errorEl.textContent = message;
  errorEl.hidden = false;
  status("Test could not finish. Check the message above.", "failed");
  if (line) editor.markError(line);
  addLog(`Error${line ? ` · line ${line}` : ""}: ${message}`);
}
function clearError() {
  errorEl.hidden = true;
  errorEl.textContent = "";
  editor.clearError();
}
function saveDraft() {
  if (!loaded || !currentStarter) return;
  try {
    localStorage.setItem(DRAFT_PREFIX + currentStarter, JSON.stringify({ code: editor.getCode(), savedAt: new Date().toISOString() }));
    $("draft-status").textContent = "Draft saved on this device";
  } catch {
    $("draft-status").textContent = "Browser storage unavailable";
  }
}
function changed() {
  clearTimeout(draftTimer);
  $("draft-status").textContent = "Saving draft…";
  const starter = starters.find(item => item.id === currentStarter);
  $("file-dot").hidden = !starter || editor.getCode() === starter.code;
  if (lastResult && editor.getCode() !== lastCode) {
    resultEl.classList.add("stale");
    $("result-context").textContent = `Previous code · ${resultContext}`;
  } else if (lastResult) {
    resultEl.classList.remove("stale");
    $("result-context").textContent = resultContext;
  }
  draftTimer = setTimeout(saveDraft, 450);
}
const editor = mountEditor($("code-editor"), { code: "# Loading your Python workspace…", onChange: changed, onRun: () => { if (loaded && !busy) runBot(); } });
// A small public interface lets browser tests and assistive tooling edit actual code.
window.botArenaEditor = { getCode: () => editor.getCode(), setCode: code => { editor.setCode(String(code)); changed(); }, focus: () => editor.focus() };

async function api(path, body, signal) {
  const response = await fetch(path, { method: body === undefined ? "GET" : "POST", headers: body === undefined ? {} : { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body), signal });
  let data;
  try { data = await response.json(); } catch { throw new Error("The app returned an unreadable response. Please try again."); }
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check the request and try again.");
  return data;
}
function loadStarter(id, reset = false) {
  const starter = starters.find(item => item.id === id);
  if (!starter) return;
  if (loaded && currentStarter && !reset) saveDraft();
  currentStarter = id;
  try { localStorage.setItem(LAST_STARTER_KEY, id); } catch { /* Browser storage is optional. */ }
  let code = starter.code, restored = false;
  if (!reset) {
    try {
      const draft = JSON.parse(localStorage.getItem(DRAFT_PREFIX + id));
      if (draft && typeof draft.code === "string" && draft.code.length <= 20000) { code = draft.code; restored = true; }
    } catch { /* The starter remains usable when storage is blocked or malformed. */ }
  }
  editor.setCode(code);
  strategy.value = id;
  $("strategy-note").textContent = starter.description || "Edit the rules, then test them on a generated market.";
  $("draft-status").textContent = restored ? "Restored your local draft" : "Draft stays on this device";
  $("file-dot").hidden = code === starter.code;
  lastResult = null;
  resultEl.hidden = true;
  $("result-empty").hidden = false;
  $("result-context").textContent = "No test yet";
  clearError();
  if (reset) { saveDraft(); editor.focus(); }
}
strategy.addEventListener("change", () => loadStarter(strategy.value));
$("reset-code").addEventListener("click", () => loadStarter(currentStarter, true));
$("download-code").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([editor.getCode()], { type: "text/x-python;charset=utf-8" }));
  const link = document.createElement("a"); link.href = url; link.download = "bot.py"; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
window.addEventListener("pagehide", () => {
  saveDraft();
  if (busy) stopRun();
  else killWorker();
});

function setBusy(value) {
  busy = value;
  strategy.disabled = kind.disabled = value || !loaded;
  market.disabled = value || kind.value === "daily";
  $("reset-code").disabled = value || !loaded;
  run.disabled = value || !loaded;
  stop.disabled = !value;
  editor.setEditable(!value);
  $("run-label").textContent = value ? "Running…" : runNames[kind.value];
}
function killWorker() {
  if (worker) worker.terminate();
  worker = null;
}
function failTask(error) {
  clearTimeout(runTimer);
  const previous = task; task = null;
  if (previous) previous.reject(error);
}
function executionDeadline(milliseconds, message) {
  clearTimeout(runTimer);
  runTimer = setTimeout(() => { killWorker(); failTask(new Error(message)); }, milliseconds);
}
function execute(payload) {
  return new Promise((resolve, reject) => {
    task = { id: payload.id, kind: payload.kind, resolve, reject };
    executionDeadline(60000, "Python took too long to start. Try running the bot again.");
    if (!worker) {
      worker = new Worker("/static/bot-worker.js");
      worker.onmessage = event => {
        const message = event.data;
        if (!task || message.id !== task.id) return;
        if (message.type === "status") {
          status(message.message || "Preparing Python…", "running");
          addLog(message.message || "Preparing Python…");
          if (message.phase === "running") executionDeadline(task.kind === "robustness" ? 30000 : 20000, "Your bot exceeded the run limit. Check for an endless loop or reduce its work.");
        } else if (message.type === "progress") {
          status(message.message || `Market ${message.completed} of ${message.total}`, "running");
        } else if (message.type === "result") {
          clearTimeout(runTimer);
          const previous = task; task = null; previous.resolve(message.result);
        } else if (message.type === "error") {
          const error = new Error(message.error || "The bot could not complete its run.");
          error.line = message.line;
          failTask(error);
        }
      };
      worker.onerror = event => {
        event.preventDefault();
        killWorker();
        failTask(new Error("Python could not start in this browser. Reload the page and try again."));
      };
    }
    worker.postMessage(payload);
  });
}
function stopRun() {
  ++runSerial;
  if (controller) controller.abort();
  killWorker();
  const error = new Error("Run stopped."); error.name = "AbortError";
  failTask(error);
  setBusy(false);
  status("Run stopped. Your code is still here.");
  addLog("Run stopped.");
}
stop.addEventListener("click", stopRun);

function formatPct(number) { return `${number >= 0 ? "+" : ""}${number.toFixed(2)}%`; }
function showValue(id, number, suffix = "%") {
  const element = $(id);
  element.textContent = suffix === "%" ? formatPct(number) : `${number >= 0 ? "+" : ""}${number.toFixed(2)} ${suffix}`;
  element.className = number >= 0 ? "positive" : "negative";
}
function svgElement(tag, attributes = {}, text = "") {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, String(value));
  if (text) element.textContent = text;
  return element;
}
function drawChart(data) {
  const chart = data.chart;
  const svg = $("result-chart"); svg.replaceChildren();
  if (!chart || !Array.isArray(chart.strategy) || chart.strategy.length < 2 || !Array.isArray(chart.benchmark)) { $("chart-wrapper").hidden = true; return; }
  const arrays = [chart.strategy, chart.benchmark];
  const finite = arrays.flat().filter(Number.isFinite);
  if (finite.length !== arrays[0].length + arrays[1].length) { $("chart-wrapper").hidden = true; return; }
  const low = Math.min(100, ...finite), high = Math.max(100, ...finite), span = high - low || 1;
  const x = index => 43 + index / Math.max(1, chart.strategy.length - 1) * 705;
  const y = value => 157 - (value - low) / span * 139;
  for (let i = 0; i <= 3; i++) {
    const value = low + span * i / 3;
    svg.append(svgElement("line", { x1: 43, x2: 748, y1: y(value), y2: y(value), stroke: "#e8edf3", "stroke-width": 1 }));
    svg.append(svgElement("text", { x: 35, y: y(value) + 3, "text-anchor": "end" }, value.toFixed(0)));
  }
  for (const [values, color, dashed] of [[chart.benchmark, "#a2acb8", true], [chart.strategy, "#3178b3", false]]) {
    const path = values.map((value, i) => `${i ? "L" : "M"}${x(i).toFixed(2)},${y(value).toFixed(2)}`).join(" ");
    svg.append(svgElement("path", { d: path, stroke: color, fill: "none", "stroke-width": 2, ...(dashed ? { "stroke-dasharray": "5 4" } : {}) }));
  }
  svg.append(svgElement("text", { x: 43, y: 177 }, "Start"));
  svg.append(svgElement("text", { x: 748, y: 177, "text-anchor": "end" }, "End"));
  $("chart-title").textContent = data.kind === "robustness" ? `First market only · seed ${data.seeds[0]} · starts at 100` : "Account value · starts at 100";
  $("chart-wrapper").hidden = false;
}
function showResult(data, code) {
  const summary = data.summary, robust = data.kind === "robustness";
  if (!summary || !Number.isFinite(summary.median_return_pct) || !Number.isFinite(summary.median_benchmark_return_pct)) throw new Error("The bot returned an invalid simulation result.");
  lastResult = data; lastCode = code;
  resultEl.classList.remove("stale");
  $("result-empty").hidden = true;
  resultEl.hidden = false;
  resultContext = data.challenge ? `${data.challenge.date} UTC · ${marketNames[data.market]}` : `${marketNames[data.market]} · ${robust ? "20 markets" : `seed ${data.seeds[0]}`}`;
  $("result-context").textContent = resultContext;
  showValue("strategy-return", summary.median_return_pct);
  showValue("benchmark-return", summary.median_benchmark_return_pct);
  if (robust) {
    $("third-stat-label").textContent = "Beat the baseline";
    $("difference-return").textContent = `${summary.win_rate_pct.toFixed(0)}%`;
    $("difference-return").className = "";
  } else {
    $("third-stat-label").textContent = "Difference";
    showValue("difference-return", summary.median_excess_pct, "pp");
  }
  $("result-title").textContent = robust ? "Median returns across 20 markets" : data.kind === "daily" ? "Daily challenge result" : "Single-market result";
  const excess = summary.median_excess_pct;
  $("comparison").textContent = robust
    ? `Your bot beat buy-and-hold in ${summary.wins} of ${summary.markets} markets; ${summary.ties} tied. The returns above are medians, not one combined account.`
    : Math.abs(excess) < .005 ? "Your bot matched the buy-and-hold return on this sample."
    : `Your bot finished ${Math.abs(excess).toFixed(2)} percentage points ${excess >= 0 ? "above" : "below"} buy-and-hold on this sample.`;
  $("risk-note").hidden = !summary.halted_markets;
  $("risk-note").textContent = robust ? `The 20% drawdown stop was triggered in ${summary.halted_markets} of 20 markets.` : "The bot hit its 20% drawdown limit and stopped trading before the market ended.";
  const returnSentence = summary.median_return_pct >= 0 ? "Your bot's return was positive." : "Your bot lost part of its starting account.";
  const relativeSentence = excess >= .005 ? "It outperformed buying and holding on this test." : excess <= -.005 ? "Buying and holding performed better on this test." : "Its return was close to buying and holding.";
  $("result-explanation").textContent = `${returnSentence} ${relativeSentence} ${robust ? "The win rate counts individual markets; a median return summarizes the middle outcome." : "One sample is not enough to judge a strategy. Try 20 markets before drawing a conclusion."}`;
  for (const line of data.console || []) addLog(line);
  addLog(`Completed ${summary.markets} market${summary.markets === 1 ? "" : "s"}. ${summary.wins} beat buy-and-hold.`);
  drawChart(data);
}

async function runBot() {
  if (!loaded || busy) return;
  const code = editor.getCode();
  if (!code.trim()) { showError("Write a decide(prices, position, state) function first."); return; }
  if (code.length > 20000) { showError("Keep your bot below 20,000 characters."); return; }
  saveDraft(); clearError();
  logs = []; addLog("Preparing the selected market…");
  const serial = ++runSerial;
  setBusy(true); status("Loading the market…", "running");
  controller = new AbortController();
  const fetchTimer = setTimeout(() => controller?.abort(), 30000);
  try {
    const request = { market: market.value, kind: kind.value };
    if (kind.value === "daily") {
      const challenge = await api("/api/challenge", undefined, controller.signal);
      request.challenge_id = challenge.id; request.market = challenge.market;
      market.value = challenge.market;
      $("test-note").textContent = `${challenge.date} UTC · same market for everyone.`;
    }
    const data = await api("/api/markets", request, controller.signal);
    clearTimeout(fetchTimer);
    if (serial !== runSerial) return;
    const result = await execute({ ...data, id: serial, code });
    if (serial !== runSerial) return;
    showResult(result, code);
    status(`Finished · ${result.summary.markets} market${result.summary.markets === 1 ? "" : "s"} evaluated`);
  } catch (failure) {
    if (serial !== runSerial) return;
    if (failure.name === "AbortError") showError("The market request timed out. Please try again.");
    else showError(failure.message || "The bot could not complete its run.", failure.line);
  } finally {
    clearTimeout(fetchTimer);
    if (serial === runSerial) { controller = null; setBusy(false); }
  }
}
form.addEventListener("submit", event => { event.preventDefault(); runBot(); });
market.addEventListener("change", () => { clearError(); });
kind.addEventListener("change", async () => {
  clearError();
  const serial = ++modeSerial;
  const daily = kind.value === "daily";
  market.disabled = daily;
  $("run-label").textContent = runNames[kind.value];
  $("test-note").textContent = daily ? "Loading today's shared market…" : kind.value === "robustness" ? "20 fixed market samples. Check whether your idea is consistent." : "Same seed, same market. Change one rule and compare the result.";
  if (!daily) { run.disabled = !loaded; return; }
  run.disabled = true;
  try {
    const challenge = await api("/api/challenge");
    if (serial !== modeSerial) return;
    market.value = challenge.market;
    $("test-note").textContent = `${challenge.date} UTC · ${marketNames[challenge.market]} · same market for everyone.`;
  } catch (failure) {
    if (serial === modeSerial) showError(failure.message);
  } finally { if (serial === modeSerial) run.disabled = !loaded; }
});
async function start() {
  try {
    const workspace = await api("/api/workspace");
    if (!Array.isArray(workspace.starters) || !workspace.starters.length) throw new Error("No starter examples are available yet.");
    starters = workspace.starters;
    strategy.replaceChildren(...starters.map(starter => { const option = document.createElement("option"); option.value = starter.id; option.textContent = starter.name; return option; }));
    let lastStarter;
    try { lastStarter = localStorage.getItem(LAST_STARTER_KEY); } catch { /* Use the first example. */ }
    loadStarter(starters.some(item => item.id === lastStarter) ? lastStarter : starters[0].id);
    loaded = true;
    $("download-code").disabled = false;
    setBusy(false);
    status("Ready. Run the example, or edit a rule first.");
  } catch (failure) {
    editor.setCode("# Workspace setup is unavailable. Reload the page to try again.");
    showError(failure.message || "Could not load the workspace.");
  }
}
start();
