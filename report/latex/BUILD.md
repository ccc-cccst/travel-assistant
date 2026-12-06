# LaTeX Build Instructions

Main document: `ShortTrip_Final_Report.tex`.

Upload the `latex/` directory (as a ZIP) to Overleaf and select **XeLaTeX** as the compiler. Bibliography entries are embedded directly in the main document, so no separate BibTeX pass is needed.

Local build: run `xelatex ShortTrip_Final_Report.tex` twice (or `tectonic ShortTrip_Final_Report.tex`). All required style files (`iclr2026_conference.sty`), four figures (`figures/architecture.pdf`, `figures/experiment_system.pdf`, `figures/experiment_mechanisms.pdf`, `figures/workbench_showcase.pdf`), and freely distributable fonts (`TeX Gyre Termes`, `TeX Gyre Cursor`, and `FandolSong` for the author byline) are bundled inside `fonts/` and `figures/` with no dependency on Windows system fonts.
