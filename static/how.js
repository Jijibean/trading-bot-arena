(async () => {
  try {
    const data = await runRound([
      { name: "Momentum", strategy: "momentum" },
      { name: "Mean Reversion", strategy: "mean_reversion" },
      { name: "Breakout", strategy: "breakout" },
    ]);
    chart(document.getElementById("deco"), data.prices, { axes: false });
    chart(document.getElementById("demo"), data.prices.slice(0, 600), { axes: false });
    const top = data.results.filter(r => r.strategy !== "buy_and_hold");
    const best = top[0];
    const tag = document.getElementById("demo-return");
    tag.textContent = pct(best.return_pct);
    tag.className = "tag " + (best.return_pct >= 0 ? "green" : "red");
    document.getElementById("demo-board").innerHTML = top.slice(0, 3).map((b, i) => `
      <tr><td>${i + 1}</td><td>${esc(STRATEGY_INFO[b.strategy].label)}</td>
      <td class="num ${signClass(b.return_pct)}">${pct(b.return_pct)}</td>
      <td class="num">${b.sharpe.toFixed(2)}</td></tr>`).join("");
  } catch {}
})();
