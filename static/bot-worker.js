/* Executes only in a disposable browser Worker. The page owns its hard timeout. */
let runtimePromise;
let busy = false;

async function runtime(id) {
  if (!runtimePromise) {
    runtimePromise = (async () => {
      postMessage({ id, type: "status", phase: "loading", message: "Loading local Python runtime…" });
      importScripts("/static/vendor/pyodide/pyodide.js");
      const python = await loadPyodide({ indexURL: "/static/vendor/pyodide/" });
      const response = await fetch("/static/runner.py", { credentials: "same-origin" });
      if (!response.ok) throw new Error("The Python runner could not be loaded. Refresh and try again.");
      python.runPython(await response.text());
      return python;
    })();
  }
  try {
    return await runtimePromise;
  } catch (error) {
    runtimePromise = undefined;
    throw error;
  }
}

onmessage = async (event) => {
  const request = event.data;
  const id = request && request.id;
  if (busy) {
    postMessage({ id, type: "error", error: "A test is already running in this editor.", line: null });
    return;
  }
  busy = true;
  try {
    if (!request || typeof request.code !== "string" || request.code.length > 20000) {
      throw new Error("Write a bot under20,000 characters before testing.");
    }
    const python = await runtime(id);
    postMessage({ id, type: "status", phase: "ready", message: "Python is ready." });
    python.globals.set("_arena_payload", JSON.stringify(request));
    python.globals.set("_arena_progress", (completed, total) => {
      postMessage({ id, type: "progress", completed, total, message: `Tested ${completed} of ${total} markets.` });
    });
    postMessage({ id, type: "status", phase: "running", message: "Running your bot…" });
    const encoded = python.runPython("run_browser_json(_arena_payload, _arena_progress)");
    const output = JSON.parse(encoded);
    python.globals.delete("_arena_payload");
    python.globals.delete("_arena_progress");
    if (!output.ok) {
      postMessage({ id, type: "error", error: output.error, line: output.line });
    } else {
      postMessage({ id, type: "result", result: output.result });
    }
  } catch (error) {
    postMessage({ id, type: "error", error: String(error.message || error).slice(0, 800), line: null });
  } finally {
    busy = false;
  }
};
