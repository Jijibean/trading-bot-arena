# Trading Bot Arena

A simulator where trading bots compete on the same seeded fake market. No real money, no
real market data, no database, no secrets.

- `arena/simulator.py` — seeded price path (trending/choppy regimes), bot loop, fees, drawdown halt
- `arena/strategies.py` — momentum, mean_reversion, breakout, buy_and_hold
- `arena/leaderboard.py` — runs every bot on one market, ranks by Sharpe
- `arena/metrics.py` — Prometheus metrics recorded per round
- `main.py` — FastAPI: `/`, `/api/round`, `/api/strategies`, `/healthz`, `/metrics`

## Azure layout (subscription PROVELIS, resource group `tba-rg`, westus2)

```
GitHub repo (source only)         your laptop: az acr build
        |                                  |
        +------------ source ------------> ACR  tba01.azurecr.io
                                            |  images: tba, tba-prometheus, tba-grafana
                                            v  (pulled with each app's managed identity, role AcrPull)
        Container Apps environment  tba-env  (logs -> Log Analytics tba-logs)
          tba             public   FastAPI app, serves /metrics        min=max=1
          tba-prometheus  internal scrapes tba every 15s, keeps 7 days
          tba-grafana     public   reads tba-prometheus, dashboard pre-loaded
```

## Deploy / redeploy

```bash
SUB=08db4425-7774-4fb0-ab9a-65d61db8d121; RG=tba-rg; ACR=tba01
az acr build -r $ACR -g $RG --subscription $SUB -t tba:<tag> .
az containerapp update -n tba -g $RG --subscription $SUB --image $ACR.azurecr.io/tba:<tag>

# monitoring images
az acr build -r $ACR -g $RG --subscription $SUB -t tba-prometheus:<tag> monitoring/prometheus
az acr build -r $ACR -g $RG --subscription $SUB -t tba-grafana:<tag> monitoring/grafana
az containerapp update -n tba-prometheus -g $RG --subscription $SUB --image $ACR.azurecr.io/tba-prometheus:<tag>
az containerapp update -n tba-grafana -g $RG --subscription $SUB --image $ACR.azurecr.io/tba-grafana:<tag>
```

## Notes

- `tba` is pinned to one replica so Prometheus counters are consistent.
- Grafana allows anonymous read-only viewing. The admin password is a Container Apps
  secret (`admin-password`) and also sits in the git-ignored `.env`.
- `monitoring/prometheus/prometheus.yml` has the environment's internal hostname baked in.
  Recreating the Container Apps environment means editing that line.
- Prometheus data is on ephemeral disk: a restart of `tba-prometheus` clears history.
- Tear down everything: `az group delete -n tba-rg --subscription <sub> --yes`
