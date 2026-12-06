# Experiment figures: CCFA-Skills edition

Source: https://github.com/mikubaka88/CCFA-Skills
Pinned commit: 1789695887b62e2a04226e26ff5e127ec6212625

The workflow reads the repository humanization, common and visual-composer instructions, resolves preferences, classifies the input data and visual grammar separately, and routes compatible charts. The selected numerical primitives are rendered using unmodified upstream Python components with caller-owned axes. No demonstration data are used. The components and their MIT license are included under figure_style/CCFA-Skills.

## Visual system

Use the repository paper_style, clean_axes, finish_paper_style and save_figure functions. Times New Roman (available-font fallback supported), bold axes/ticks/legends, white canvas, light grid lines, CCFA teal/orange/purple/green categorical palette, and a four-level sequential blue matrix palette. PDF and SVG remain vector graphics, including individual heatmap cells. All charts use a 155 mm canvas width. No default Matplotlib color cycle is used.

## Figure 2: repeated system comparison

- grouped_dot: official filled circles and strict open circles, independently positioned for three methods. Both criteria use all 90 attempts per method.
- pareto_scatter: mean input tokens and median attempt duration over the three repeats of each of 30 requests. The optional frontier is disabled because this panel describes resource usage. Larger markers show the pooled 90-attempt mean-token / median-time summaries. Failures are included.
- matrix_heatmap: three panels with ten requests per subset; cells contain strict successes out of three repeats. All panels share the complete 0–3 scale, stable request order and explicit numeric labels.

## Figure 3: module contributions

Four forest_intervals panels compare the full system with each removed module, retaining the original units. The 2-by-2 arrangement improves label and interval readability. Points are full-minus-removed differences, averaging within each request first. Intervals are the supplied request-bootstrap 95% confidence intervals based on ten matched requests and 29 jointly successful run pairs. Zero reference lines support interpretation; no new significance claims or synthetic samples are added.

## Section 4.4: budget sensitivity table

Budget sensitivity is reported as a table in the main text. It lists the four budgets, success counts for both versions, and routes passing all three repeats. Both versions have identical official and strict counts. The former budget figure is no longer part of the report or source-package figures.

## Reproduction and validation

Run python build_final_experiment_figures.py, then compile ShortTrip_Final_Report.tex. The source package includes every plotted payload, numerical audit and selected chart contracts. Numerical audit objects for system, ablation and budget were checked for exact equality with the preceding report. Figure 1 remains unchanged. Main text must remain at most eight pages; font glyphs, clipping, cross-references and PDF layout are checked after rebuilding.
