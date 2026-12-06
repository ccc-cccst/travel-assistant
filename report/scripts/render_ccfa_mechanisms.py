"""Render Figure 3 (experiment_mechanisms.pdf) using authentic CCFA-Skills primitives."""
from pathlib import Path
import json, os, sys

REPORT_ROOT = Path(__file__).resolve().parent.parent
DATA_SUPP = REPORT_ROOT / 'materials' / 'evidence' / 'supplement_20261205'
PRES_JSON = REPORT_ROOT / 'materials' / 'evidence' / 'presentation_experiments.json'
STYLE_DIR = REPORT_ROOT / 'materials' / 'figure_style'
OUT_PDF_DIR = REPORT_ROOT / 'latex' / 'figures'
OUT_EXP_DIR = REPORT_ROOT / 'materials' / 'figure_exports'

os.environ.setdefault('MPLCONFIGDIR', str(REPORT_ROOT / 'archive' / 'mpl_cache'))
sys.path.insert(0, str(STYLE_DIR / 'CCFA-Skills'))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import ccfa_analysis_panels as p
import ccfa_semantic_panels as sp
from ccfa_plot_recipes import PALETTES

S = json.loads((DATA_SUPP / 'SUMMARY.json').read_text(encoding='utf-8'))
P = json.loads(PRES_JSON.read_text(encoding='utf-8'))

TEAL, ORANGE, PURPLE, GREEN = PALETTES['ccfa'][:4]
INK = p.INK
MUTED = '#65727C'

with p.paper_style(font='serif', font_size=8.8):
    fig = p.new_figure(width_mm=158, height_mm=104)

    # ------------------------------------------------------------------
    # (a) Batch sketch efficiency vs. Stepwise DFS (E5, n=12)
    # ------------------------------------------------------------------
    ax = fig.add_axes([0.165, 0.60, 0.30, 0.28])
    ax.set_title('(a) Batch sketch savings (E5, 12/12 same plan)', loc='left', fontsize=9.2, pad=18, weight='bold')
    labels_a = ['Input tokens', 'Model calls', 'First valid (s)', 'Final time (s)']
    # Stepwise DFS = 100%, ShortTrip Batch = % of Stepwise
    dfs_raw = [52073.0, 3.5, 11.0, 12.3]
    bat_raw = [14535.5, 1.0, 4.6, 7.2]
    before_pct = [100.0] * 4
    after_pct = [b / d * 100.0 for b, d in zip(bat_raw, dfs_raw)]
    sp.dumbbell(ax, labels=labels_a, before=before_pct, after=after_pct,
                colors=(ORANGE, TEAL), endpoints=('Stepwise DFS', 'ShortTrip Batch'),
                xlabel='Relative resource / latency (%)')
    raw_notes = ['14.5k (-72.1%)', '1.0 (-71.4%)', '4.6s (-58.2%)', '7.2s (-42.2%*)']
    for i, (aft, txt) in enumerate(zip(after_pct, raw_notes)):
        if i < 3:
            ax.annotate(txt, (aft, i), xytext=(-2, -9.0), textcoords='offset points',
                        ha='left', va='center', fontsize=7.2, color=TEAL, weight='bold')
        else:
            ax.annotate(txt, (aft, i), xytext=(-6, 0), textcoords='offset points',
                        ha='right', va='center', fontsize=7.2, color=TEAL, weight='bold')
    ax.set_xlim(0, 114)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_ylim(3.55, -0.55)
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0)
    ax.legend(handles=[
        Line2D([], [], marker='o', ls='', color=ORANGE, ms=4.5, label='Stepwise DFS (100%)'),
        Line2D([], [], marker='o', ls='', color=TEAL, ms=4.5, label='ShortTrip Batch')
    ], loc='lower left', bbox_to_anchor=(-0.03, 1.01), ncol=2, fontsize=7.4, columnspacing=0.9, handletextpad=0.3)

    # ------------------------------------------------------------------
    # (b) Five-component experience scores (E6, jointly valid)
    # ------------------------------------------------------------------
    ax = fig.add_axes([0.655, 0.60, 0.31, 0.28])
    ax.set_title('(b) Experience profile (E6)', loc='left', fontsize=9.2, pad=18, weight='bold')
    exp_labels = ['Transport $S_T$', 'Density $S_D$', 'Daytime $S_U$', 'Hotel $S_H$', 'No-repeat $S_R$', 'Overall $Q$']
    ct_vals = [75.4, 58.7, 80.0, 100.0, 100.0, 80.5]
    st_vals = [84.1, 91.1, 100.0, 100.0, 100.0, 93.8]
    sp.grouped_dot(ax, labels=exp_labels, values=[ct_vals, st_vals],
                   series_labels=['ChinaTravel', 'ShortTrip'],
                   colors=[ORANGE, TEAL], xlabel='Experience score (0-100)')
    for i, (cv, sv) in enumerate(zip(ct_vals, st_vals)):
        if sv > cv:
            ax.annotate(f'{sv:.1f}', (sv, i + 0.16), xytext=(4, 0), textcoords='offset points',
                        va='center', fontsize=7.3, color=TEAL, weight='bold')
            ax.annotate(f'{cv:.1f}', (cv, i - 0.16), xytext=(-4, 0), textcoords='offset points',
                        ha='right', va='center', fontsize=7.1, color=ORANGE)
    ax.set_xlim(46, 112)
    ax.set_xticks([50, 75, 100])
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0)
    ax.legend(handles=[
        Line2D([], [], marker='o', ls='', color=ORANGE, ms=4.5, label='ChinaTravel'),
        Line2D([], [], marker='o', ls='', color=TEAL, ms=4.5, label='ShortTrip')
    ], loc='lower left', bbox_to_anchor=(-0.03, 1.01), ncol=2, fontsize=7.4, columnspacing=1.0, handletextpad=0.3)

    # ------------------------------------------------------------------
    # (c) Archive & layout expansion from search modules (Ablations)
    # ------------------------------------------------------------------
    ax = fig.add_axes([0.165, 0.09, 0.30, 0.28])
    ax.set_title('(c) Archive expansion (paired ablations)', loc='left', fontsize=9.2, pad=18, weight='bold')
    keys = ['no_extension', 'no_model', 'no_visit', 'no_meal']
    names = ['Extended search', 'Model sketches', 'Visit refinement', 'Meal refinement']
    rcols = [ORANGE, TEAL, GREEN, PURPLE]
    v_cand = [S['ablation']['paired'][k]['metrics']['internally_valid_candidates'] for k in keys]
    ds = [x['delta_full_minus_removed'] for x in v_cand]
    lo = [x['ci95'][0] for x in v_cand]
    hi = [x['ci95'][1] for x in v_cand]
    p.forest_intervals(ax, labels=names, estimates=ds, lower=lo, upper=hi,
                       colors=rcols, reference=0, xlabel='Δ Verified candidates (95% CI)')
    extra_notes = ['+7.7 (+6.5 layouts)', '+2.3 (+2.3 layouts)', '+0.4 (+28m visits)', '-0.1 (+27m visits)']
    for i, (d, c, note) in enumerate(zip(ds, rcols, extra_notes)):
        xpos = max(d, hi[i]) if d >= 0 else hi[i]
        ax.annotate(note, (xpos, i), xytext=(5, 0), textcoords='offset points',
                    ha='left', va='center', fontsize=7.1, color=c, weight='bold' if i < 2 else 'normal')
    ax.set_xlim(-1.2, 14.8)
    ax.set_xticks([0, 5, 10])
    ax.set_ylim(3.65, -0.55)
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0)
    for tick, color in zip(ax.get_yticklabels(), rcols):
        tick.set_color(color)

    # ------------------------------------------------------------------
    # (d) Cloud DeepSeek vs. Local Qwen-4B backend parity
    # ------------------------------------------------------------------
    ax = fig.add_axes([0.655, 0.09, 0.31, 0.28])
    ax.set_title('(d) Cloud vs. Local 4B backend', loc='left', fontsize=9.2, pad=18, weight='bold')
    b_labels = ['Parse latency (s)', 'First valid (s)', 'Final plan (s)', 'Experience $Q$']
    cloud_v = [3.1, 9.6, 15.7, 96.4]
    local_v = [10.8, 39.1, 45.0, 96.4]
    sp.grouped_dot(ax, labels=b_labels, values=[cloud_v, local_v],
                   series_labels=['Cloud DeepSeek', 'Local Qwen-4B'],
                   colors=[TEAL, PURPLE], xlabel='Seconds (rows 1-3) / Score Q (row 4)')
    for i, (cv, lv) in enumerate(zip(cloud_v, local_v)):
        if i < 3:
            ax.annotate(f'{cv:.1f}s', (cv, i - 0.16), xytext=(4, 0), textcoords='offset points',
                        va='center', fontsize=7.1, color=TEAL)
            ax.annotate(f'{lv:.1f}s', (lv, i + 0.16), xytext=(4, 0), textcoords='offset points',
                        va='center', fontsize=7.1, color=PURPLE)
        else:
            ax.annotate('96.4 = 96.4 (identical plan)', (96.4, i), xytext=(-6, 8.5),
                        textcoords='offset points', ha='right', va='center',
                        fontsize=7.3, color=INK, weight='bold')
    ax.set_xlim(0, 108)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_ylim(3.65, -0.55)
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0)
    ax.legend(handles=[
        Line2D([], [], marker='o', ls='', color=TEAL, ms=4.5, label='Cloud API'),
        Line2D([], [], marker='o', ls='', color=PURPLE, ms=4.5, label='Local Qwen-4B')
    ], loc='lower left', bbox_to_anchor=(-0.03, 1.01), ncol=2, fontsize=7.4, columnspacing=1.0, handletextpad=0.3)

    out_pdf = OUT_PDF_DIR / 'experiment_mechanisms.pdf'
    out_png = OUT_EXP_DIR / 'experiment_mechanisms.png'
    out_svg = OUT_EXP_DIR / 'experiment_mechanisms.svg'
    fig.savefig(out_pdf, bbox_inches='tight', pad_inches=0.03)
    fig.savefig(out_png, dpi=240, bbox_inches='tight', pad_inches=0.03)
    fig.savefig(out_svg, bbox_inches='tight', pad_inches=0.03)
    plt.close(fig)
    print('Successfully rendered experiment_mechanisms.pdf/.png/.svg')
