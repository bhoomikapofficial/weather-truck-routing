# Loom walkthrough outline (target 7 to 8 minutes)

1. **0:00 Problem and result (30 s).** Show the finished app and state the goal: pick the safest of three truck routes.
2. **0:30 Live demo (2 min).** Enter Dallas to Denver, 42,000 lb, a departure tomorrow, 25-mile checkpoints. Show the recommendation banner and reason, the three route cards and their route strips, then click routes on the map.
3. **2:30 Checkpoints and risk (1.5 min).** Open a checkpoint: ETA, forecast hour used, wind / rain / snow levels. Re-run with a heavier load to show a load rule changing a result.
4. **4:00 Heatmap (1 min).** Scrub the 0 to 48 h slider, switch layers, point out the grey "no data" state.
5. **5:00 Logic (1.5 min).** Open `backend/risk/rules.py`, `metrics.py`, `recommend.py`: boundary convention, mile-based allocation, lexicographic ranking, No Travel policy.
6. **6:30 Architecture and trade-offs (1 min).** HERE for truck routing, Open-Meteo for weather, one batched and cached weather pass, heatmap precomputed server-side. Mention the tests (`python -m unittest discover -s tests -t .`), known limitations and what you would do next.
