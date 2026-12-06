"""Render publication figures and integrate them into the report."""
from pathlib import Path
import re, shutil, runpy, sys
from organize_appendices import organize_appendices
ROOT=Path(__file__).resolve().parent
if '--skip-plots' not in sys.argv:runpy.run_path(str(ROOT/'ccfa_experiment_figures.py'))

# Rebuild from the preceding text edition so that repeated execution is idempotent.
backup=ROOT/'qa_final'/'before_experiment_figures.tex'
if not backup.exists():shutil.copyfile(ROOT/'ShortTrip_Final_Report.tex',backup)
s=backup.read_text(encoding='utf-8')
tables=[]
specs=[('tab:repeated','fig:system-results','experiment_system',r'Repeated system comparison. (a) Official (filled circles) and strict (open circles) pass rates over 90 runs per method. (b) Small points summarize each request: mean input tokens and median attempt time over three repeats. Large markers summarize all 90 attempts, including failures. (c) Strict successes out of three repeats, with requests ordered within each subset.'),
 ('tab:new-ablation','fig:ablation-results','experiment_ablation',r'Paired module contributions: full system minus the variant without the named module. Colored markers and labels show request-averaged differences; whiskers show request-bootstrap 95\% intervals over ten jointly successful requests (29 run pairs). Rows share the same module across all four panels; each panel retains its native units.')]
for tab,figlabel,name,caption in specs:
 matches=[m for m in re.finditer(r'\\begin\{table\}.*?\\end\{table\}',s,re.S) if '\\label{'+tab+'}' in m.group()]
 assert len(matches)==1
 m=matches[0];tables.append(m.group())
 figure='\\begin{figure}[htbp]\n\\centering\n\\includegraphics[width=\\linewidth]{figures/'+name+'.pdf}\n\\caption{'+caption+'}\n\\label{'+figlabel+'}\n\\end{figure}'
 s=s[:m.start()]+figure+s[m.end():]
 # References in the main text point at figures; the appendix keeps numeric tables.
 a=s.index('\\appendix');s=s[:a].replace('Table~\\ref{'+tab+'}','Figure~\\ref{'+figlabel+'}')+s[a:]
s=s.replace('Figure~\\ref{fig:ablation-results} compares generation time and the selected itineraries;', 'Figure~\\ref{fig:ablation-results} compares candidate coverage and the selected itineraries;')
s=s.replace('\\subsection{Component Ablations and Itinerary Trade-offs}', '\\clearpage\n\\subsection{Component Ablations and Itinerary Trade-offs}',1)
s=s.replace('\\subsection{Sensitivity to Travel Budget}', '\\clearpage\n\\subsection{Sensitivity to Travel Budget}',1)
s=s.replace('The package retains only the architecture figure, with its editable PowerPoint source.', 'The package retains the architecture figure with its editable PowerPoint source, plus two experiment figures in PDF, SVG, and PNG formats.')
s=s.replace('\\end{document}', '\\clearpage\n\\section{Detailed Tables for the Main Experiments}\n\\label{app:experiment-tables}\nThe following tables provide the numerical summaries for Figures~\\ref{fig:system-results} and~\\ref{fig:ablation-results}. Budget-sensitivity results appear in Table~\\ref{tab:new-budget} in the main text.\n\n'+'\n\n'.join(tables)+'\n\\end{document}')
s=s.replace('Table~\\ref{tab:new-budget} reports all three repeats per route.', 'Table~\\ref{tab:new-budget} reports run-level success counts and the number of routes passing all three repeats.')
s=organize_appendices(s)
(ROOT/'ShortTrip_Final_Report.tex').write_text(s,encoding='utf-8')
print('Retained Figures 2–3, restored the budget table in Section 4.4, and organized seven appendices.')
