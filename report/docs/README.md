# ShortTrip Final Report

The final manuscript is `latex/ShortTrip_Final_Report.tex`, compiled as `latex/ShortTrip_Final_Report.pdf` (12 pages total).

- **Main Text**: Pages 1–9 (exact 9-page main-text budget, 99% filled on Page 9 without large blank spaces).
- **References & Appendices A–D**: Pages 10–12, covering embedded references, standalone seven-directory repository mapping (`app/`, `config/`, `docs/`, `项目材料/`, `tools/`, `vendor/`, `runtime/`), refinement operators and selection thresholds, separate protocols for the December repeated/ablation suite and November E1/E5/E6 suite, 2026-12-06 standalone delivery acceptance, and course attribution (`曹凌玮 202464870027`, `季昱行 202430380180`, `谢楚睿 202464871131`).
- **Figures & Tables in Main Text**:
  - `Table 1`: Empirical motivation across `TravelPlanner`, `ChinaTravel`, and ShortTrip's repeated 30-request study, paired with concrete scheduling/arithmetic failure traces (*Fluency Illusion* & *Backtracking Call Cascade*).
  - `Figure 1` (`latex/figures/architecture.pdf`): Large-font vector system architecture integrating the 4-stage neuro-symbolic pipeline with the **12-City Traceable Data Catalog (V20)** and **PC & Mobile Atlas Workbench** closed-loop re-verification.
  - `Figure 2` (`latex/figures/dataset_distribution.pdf`): Spatial distribution and entity breakdown of curated V20 city catalogs across **Xi'an** (`6,901` points), **Xiamen** (`8,221` points), and **Guangzhou** (`3,986` points), alongside the 12-city V20 curation schema.
  - `Figure 3` (`latex/figures/experiment_system.pdf`): Repeated 30-request evaluation (90 runs/method) across official/strict pass rates, per-request token-vs-latency Pareto scatter, and 3-run subset stability heatmaps.
  - `Table 2`: Proposal-granularity efficiency (batch whole-day sketches vs. stepwise DFS) and common-valid-plan itinerary experience ($Q$, sightseeing, transfer walking, cost).
  - `Figure 4` (`latex/figures/experiment_mechanisms.pdf`): Four-panel mechanism and backend evaluation (granularity dumbbell, 5-component experience profile, component-ablation forest intervals, and cloud vs. local `Qwen3.5-4B` paired case).
  - `Table 3`: Sub-30 s interactive delivery and cloud (`deepseek-flash`) vs. local 4B (`Qwen3.5-4B-Q8_0`) paired Nanjing–Shanghai execution.
  - `Table 4`: Dual qualitative case studies (Nanjing–Shanghai 4-day DSL grounding and Chongqing–Wuhan comfort–cost trade-off).
  - `Figure 5` (`latex/figures/workbench_showcase.pdf`): Curated 5-panel cross-device showcase from `05_界面截图` covering PC 4K weather-themed route map, candidate trade-off comparison, pre-adoption Gate-A edit preview, Retina mobile booking lock, and official `amap.com/ssr/embed/dir` route handoff.

## Build

Upload `latex/` as a ZIP to Overleaf (select **XeLaTeX**) or build locally from `latex/`:

```powershell
xelatex ShortTrip_Final_Report.tex
xelatex ShortTrip_Final_Report.tex
xelatex ShortTrip_Final_Report.tex
```
