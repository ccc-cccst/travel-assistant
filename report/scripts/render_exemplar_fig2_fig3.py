"""Render Figure 2 (experiment_system.pdf) and Figure 3 (experiment_mechanisms.pdf)
in the unified Exemplar Slate-Navy-Teal & Muted-Terracotta visual style."""
from pathlib import Path
import csv, json, os, sys

REPORT_ROOT = Path(__file__).resolve().parent.parent
DATA_SUPP = REPORT_ROOT / 'materials' / 'evidence' / 'supplement_20261205'
PRES_JSON = REPORT_ROOT / 'materials' / 'evidence' / 'presentation_experiments.json'
STYLE_DIR = REPORT_ROOT / 'materials' / 'figure_style'
OUT_PDF_DIR = REPORT_ROOT / 'latex' / 'figures'
OUT_EXP_DIR = REPORT_ROOT / 'materials' / 'figure_exports'
SCRATCH = Path(r'C:\Users\c\.gemini\antigravity\brain\049ca1d7-5945-440b-a6f4-bd02d6673eb3\scratch')

os.environ.setdefault('MPLCONFIGDIR', str(REPORT_ROOT / 'archive' / 'mpl_cache'))
sys.path.insert(0, str(STYLE_DIR / 'CCFA-Skills'))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, FancyBboxPatch
from matplotlib.markers import MarkerStyle
import numpy as np
import ccfa_analysis_panels as p
import ccfa_semantic_panels as sp

S = json.loads((DATA_SUPP / 'SUMMARY.json').read_text(encoding='utf-8'))
with (DATA_SUPP / 'TRIALS.csv').open(encoding='utf-8-sig', newline='') as f:
    ROWS = list(csv.DictReader(f))

# Exemplar Palette ('The Illusion of Success' cool slate-navy-teal + muted terracotta)
NAVY   = '#1B364D'   # Primary ShortTrip dark
TEAL   = '#2A6F8E'   # Primary ShortTrip medium
ICE    = '#6BA3BE'   # Light steel-blue
CORAL  = '#B85D57'   # ChinaTravel / conflict baseline (muted terracotta)
SLATE  = '#7B8A97'   # Direct LLM / neutral baseline
STEEL  = '#467899'   # Local 4B accent
INK    = '#1E293B'
MUTED  = '#64748B'
GRID   = '#E2E8F0'

# 4-tone cool slate-navy ramp matching Exemplar Fig. 1a stacked bars!
RAMP = ['#EDF2F7', '#BDD4E7', '#5A8FB8', '#1B364D']
matplotlib.colormaps.register(ListedColormap(RAMP), name='exemplar_repeat', force=True)

def add_badge(fig, x, y, text, bg='#E3EFF6', fg='#245870'):
    fig.text(x, y, f' {text} ', fontsize=6.8, weight='bold', color=fg, va='center', ha='right',
             bbox=dict(boxstyle='round,pad=0.24,rounding_size=0.35', facecolor=bg, edgecolor='#9BB8CD', linewidth=0.6))

def style_rc():
    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.sans-serif': ['Arial', 'Helvetica', 'DejaVu Sans'],
        'axes.edgecolor': '#334155',
        'axes.linewidth': 0.75,
        'grid.color': GRID,
        'grid.linewidth': 0.6,
        'xtick.color': INK,
        'ytick.color': INK,
        'text.color': INK,
    })

# ==============================================================================
# FIGURE 2: Repeated 30-request System Evaluation (experiment_system.pdf)
# ==============================================================================
with p.paper_style(font='sans-serif', font_size=8.6):
    style_rc()
    ARMS = ['ours', 'chinatravel', 'direct_model']
    LABELS = ['ShortTrip (Ours)', 'ChinaTravel', 'Direct LLM']
    COLORS = [NAVY, CORAL, SLATE]

    main = [r for r in ROWS if r['experiment'] == 'main']
    bases = []
    for split in ['easy', 'medium', 'human']:
        bases += sorted({r['base'] for r in main if r['split'] == split}, key=lambda s: int(s.rsplit('_', 1)[1]))

    fig = p.new_figure(width_mm=162, height_mm=98)

    # (a) Official vs. Strict Pass Rates
    ax = fig.add_axes([0.165, 0.53, 0.315, 0.32])
    ax.set_title('(a) Pass rates', loc='left', fontsize=9.3, pad=24, weight='bold', color=NAVY)
    add_badge(fig, 0.48, 0.945, 'RELIABILITY')

    vals = [[S['main'][a][m] / 90 * 100 for a in ARMS] for m in ['official_success', 'strict_success']]
    # Subtle highlight band on ShortTrip row (y=0)
    ax.axhspan(-0.42, 0.42, color='#EAF2F8', zorder=0)
    art = sp.grouped_dot(ax, labels=LABELS, values=vals, series_labels=['Official', 'Strict'],
                         colors=[TEAL, NAVY], xlabel='Pass rate (% of 90 runs)')
    for j, coll in enumerate(art['points']):
        coll.set_edgecolors(COLORS)
        coll.set_linewidths(1.35)
        coll.set_facecolors(COLORS if j == 0 else 'white')
        coll.set_sizes([38] * 3)
        for i, v in enumerate(vals[j]):
            dy = -0.20 if j == 0 else 0.22
            ax.annotate(f'{v:.1f}%', (v, i + dy), xytext=(5, 0), textcoords='offset points',
                        va='center', fontsize=7.6, color=COLORS[i], weight='bold' if i == 0 else 'normal')
    ax.set_xlim(-4, 84)
    ax.set_xticks([0, 20, 40, 60, 80])
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0)
    for idx_t, (tick, c) in enumerate(zip(ax.get_yticklabels(), COLORS)):
        tick.set_color(c)
        if idx_t == 0:
            tick.set_weight('bold')
    ax.legend(handles=[
        Line2D([], [], marker='o', ls='', color=INK, ms=4.5, label='Official check'),
        Line2D([], [], marker='o', ls='', mfc='white', mec=INK, mew=1.2, ms=4.5, label='Strict check')
    ], loc='lower left', bbox_to_anchor=(-0.02, 1.01), ncol=2, fontsize=7.5, columnspacing=1.0, handletextpad=0.3)

    # (b) Per-request Resource & Latency Trade-off
    ax = fig.add_axes([0.635, 0.53, 0.335, 0.32])
    ax.set_title('(b) Token-latency cost', loc='left', fontsize=9.3, pad=24, weight='bold', color=NAVY)
    add_badge(fig, 0.97, 0.945, 'EFFICIENCY')

    # Subtle shaded low-cost target zone
    ax.axvspan(0, 6.5, ymin=0, ymax=0.52, color='#EAF2F8', alpha=0.75, zorder=0)
    for arm, label, color, marker in zip(ARMS, LABELS, COLORS, ['o', 's', '^']):
        pts = []
        for base in bases:
            r3 = [r for r in main if r['arm'] == arm and r['base'] == base]
            pts.append([float(np.mean([float(r['prompt_tokens']) for r in r3])) / 1000.0,
                        float(np.median([float(r['end_to_end_seconds']) for r in r3]))])
        art = p.pareto_scatter(ax, x=[v[0] for v in pts], y=[v[1] for v in pts],
                               labels=[f'{arm}:{b}' for b in bases], colors=[color] * 30,
                               x_direction='min', y_direction='min', connect=False, annotate=False,
                               sizes=[16] * 30, xlabel='Input tokens (×1,000)', ylabel='Attempt time (s)')
        m = MarkerStyle(marker)
        art['scatter'].set_paths([m.get_path().transformed(m.get_transform())])
        art['scatter'].set_alpha(0.35)
        art['scatter'].set_linewidths(0)
        v = S['main'][arm]
        cx, cy = v['input_tokens_mean'] / 1000.0, v['end_to_end_median']
        ax.scatter(cx, cy, s=62, c=color, marker=marker, edgecolor='white', linewidth=1.1, zorder=6)
        dx, dy = {'ours': (5, 16), 'chinatravel': (6, -13), 'direct_model': (6, -9)}[arm]
        ax.annotate(label, (cx, cy), xytext=(dx, dy), textcoords='offset points',
                    ha='left', color=color, weight='bold', fontsize=7.6)
    ax.set(xlim=(0, 38), ylim=(0, 96))
    ax.set_xticks([0, 10, 20, 30])
    ax.set_yticks([0, 30, 60, 90])

    # (c) Repeat Stability Heatmaps
    fig.text(0.165, 0.365, '(c) Three-repeat strict stability across 30 stratified requests', weight='bold', fontsize=9.3, color=NAVY)
    add_badge(fig, 0.97, 0.368, 'STABILITY')

    M = np.array([[sum(r['strict_pass'] == 'True' for r in main if r['base'] == b and r['arm'] == a)
                   for b in bases] for a in ARMS])
    for k, split in enumerate(['Easy (10)', 'Medium (10)', 'Human (10)']):
        ax = fig.add_axes([0.165 + k * 0.275, 0.115, 0.255, 0.175])
        p.matrix_heatmap(ax, values=M[:, k * 10:(k + 1) * 10].tolist(),
                         row_labels=LABELS, col_labels=[str(i) for i in range(1, 11)],
                         cmap='exemplar_repeat', vmin=0, vmax=3, annotate=True, fmt='.0f')
        for t in ax.texts:
            t.set_fontsize(7.5)
            t.set_weight('bold' if t.get_text() == '3' else 'normal')
        if k > 0:
            ax.set_yticklabels([])
        else:
            for idx_t, (tick, c) in enumerate(zip(ax.get_yticklabels(), COLORS)):
                tick.set_color(c)
                if idx_t == 0:
                    tick.set_weight('bold')
        ax.set_title(split, fontsize=8.5, pad=4, weight='bold', color=INK)

    fig.legend(handles=[Patch(facecolor=c, edgecolor='#94A3B8', linewidth=0.6, label=f'{i}/3 strict passes') for i, c in enumerate(RAMP)],
               loc='lower center', bbox_to_anchor=(0.565, 0.005), ncol=4, fontsize=7.6, handlelength=1.2, columnspacing=1.6)

    fig.savefig(OUT_PDF_DIR / 'experiment_system.pdf', bbox_inches='tight', pad_inches=0.03)
    fig.savefig(OUT_EXP_DIR / 'experiment_system.png', dpi=220, bbox_inches='tight', pad_inches=0.03)
    fig.savefig(SCRATCH / 'fig2_exemplar.png', dpi=180, bbox_inches='tight', pad_inches=0.03)
    plt.close(fig)

# ==============================================================================
# FIGURE 3: 4-Panel Mechanism, Experience & Local 4B Evaluation
# ==============================================================================
with p.paper_style(font='sans-serif', font_size=8.6):
    style_rc()
    fig = p.new_figure(width_mm=162, height_mm=102)

    # (a) Batch Sketch vs. Stepwise DFS
    ax = fig.add_axes([0.150, 0.60, 0.295, 0.27])
    ax.set_title('(a) Batch cost', loc='left', fontsize=9.1, pad=22, weight='bold', color=NAVY)
    add_badge(fig, 0.455, 0.952, 'GRANULARITY')
    labels_a = ['Input tokens', 'Model calls', 'First valid (s)', 'Final time (s)']
    dfs_raw = [52073.0, 3.5, 11.0, 12.3]
    bat_raw = [14535.5, 1.0, 4.6, 7.2]
    after_pct = [b / d * 100.0 for b, d in zip(bat_raw, dfs_raw)]
    sp.dumbbell(ax, labels=labels_a, before=[100.0]*4, after=after_pct,
                colors=(CORAL, NAVY), endpoints=('Stepwise DFS', 'ShortTrip Batch'),
                xlabel='Relative cost vs. Stepwise DFS (%)')
    raw_notes = ['14.5k (-72.1%)', '1.0 (-71.4%)', '4.6s (-58.2%)', '7.2s (-42.2%*)']
    for i, (aft, txt) in enumerate(zip(after_pct, raw_notes)):
        if i < 3:
            ax.annotate(txt, (aft, i), xytext=(-1, -8.8), textcoords='offset points',
                        ha='left', va='center', fontsize=7.1, color=NAVY, weight='bold')
        else:
            ax.annotate(txt, (aft, i), xytext=(-6, 0), textcoords='offset points',
                        ha='right', va='center', fontsize=7.1, color=NAVY, weight='bold')
    ax.set_xlim(0, 113)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_ylim(3.55, -0.55)
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0)
    ax.legend(handles=[
        Line2D([], [], marker='o', ls='', color=CORAL, ms=4.5, label='Stepwise DFS (100%)'),
        Line2D([], [], marker='o', ls='', color=NAVY, ms=4.5, label='ShortTrip Batch')
    ], loc='lower left', bbox_to_anchor=(-0.02, 1.01), ncol=2, fontsize=7.3, columnspacing=0.9, handletextpad=0.3)

    # (b) 5-Component Experience Profile
    ax = fig.add_axes([0.660, 0.60, 0.31, 0.27])
    ax.set_title('(b) Experience scores', loc='left', fontsize=9.1, pad=22, weight='bold', color=NAVY)
    add_badge(fig, 0.975, 0.952, 'EXPERIENCE')
    exp_labels = ['Transport $S_T$', 'Density $S_D$', 'Daytime $S_U$', 'Hotel $S_H$', 'No-repeat $S_R$', 'Overall $Q$']
    ct_vals = [75.4, 58.7, 80.0, 100.0, 100.0, 80.5]
    st_vals = [84.1, 91.1, 100.0, 100.0, 100.0, 93.8]
    ax.axhspan(4.55, 5.45, color='#EAF2F8', zorder=0)
    sp.grouped_dot(ax, labels=exp_labels, values=[ct_vals, st_vals],
                   series_labels=['ChinaTravel', 'ShortTrip'],
                   colors=[CORAL, NAVY], xlabel='Experience score (0-100)')
    for i, (cv, sv) in enumerate(zip(ct_vals, st_vals)):
        if sv > cv:
            ax.annotate(f'{sv:.1f}', (sv, i + 0.16), xytext=(4, 0), textcoords='offset points',
                        va='center', fontsize=7.2, color=NAVY, weight='bold')
            ax.annotate(f'{cv:.1f}', (cv, i - 0.16), xytext=(-4, 0), textcoords='offset points',
                        ha='right', va='center', fontsize=7.0, color=CORAL)
    ax.set_xlim(46, 112)
    ax.set_xticks([50, 75, 100])
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0)
    ax.get_yticklabels()[-1].set_weight('bold')
    ax.legend(handles=[
        Line2D([], [], marker='o', ls='', color=CORAL, ms=4.5, label='ChinaTravel'),
        Line2D([], [], marker='o', ls='', color=NAVY, ms=4.5, label='ShortTrip (Ours)')
    ], loc='lower left', bbox_to_anchor=(-0.02, 1.01), ncol=2, fontsize=7.3, columnspacing=1.0, handletextpad=0.3)

    # (c) Archive Expansion & Module Roles
    ax = fig.add_axes([0.150, 0.09, 0.295, 0.27])
    ax.set_title('(c) Archive gains', loc='left', fontsize=9.1, pad=18, weight='bold', color=NAVY)
    add_badge(fig, 0.450, 0.432, 'ABLATION')
    keys = ['no_extension', 'no_model', 'no_visit', 'no_meal']
    names = ['Extended search', 'Model sketches', 'Visit refinement', 'Meal refinement']
    rcols = [NAVY, TEAL, STEEL, SLATE]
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
                    ha='left', va='center', fontsize=7.0, color=c, weight='bold' if i < 2 else 'normal')
    ax.set_xlim(-1.2, 16.8)
    ax.set_xticks([0, 5, 10])
    ax.set_ylim(3.55, -0.55)
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0)
    for idx_t, (tick, color) in enumerate(zip(ax.get_yticklabels(), rcols)):
        tick.set_color(color)
        if idx_t < 2:
            tick.set_weight('bold')

    # (d) Cloud vs. Local 4B Backend Parity
    ax = fig.add_axes([0.660, 0.09, 0.31, 0.27])
    ax.set_title('(d) Cloud vs. local 4B', loc='left', fontsize=9.1, pad=22, weight='bold', color=NAVY)
    add_badge(fig, 0.970, 0.432, 'LOCAL 4B')
    b_labels = ['Parse latency (s)', 'First valid (s)', 'Final plan (s)', 'Experience $Q$']
    cloud_v = [3.1, 9.6, 15.7, 96.4]
    local_v = [10.8, 39.1, 45.0, 96.4]
    ax.axhspan(2.55, 3.45, color='#EAF2F8', zorder=0)
    sp.grouped_dot(ax, labels=b_labels, values=[cloud_v, local_v],
                   series_labels=['Cloud API', 'Local Qwen-4B'],
                   colors=[NAVY, ICE], xlabel='Seconds (rows 1-3) / Score Q (row 4)')
    for i, (cv, lv) in enumerate(zip(cloud_v, local_v)):
        if i < 3:
            ax.annotate(f'{cv:.1f}s', (cv, i - 0.16), xytext=(4, 0), textcoords='offset points',
                        va='center', fontsize=7.0, color=NAVY, weight='bold')
            ax.annotate(f'{lv:.1f}s', (lv, i + 0.16), xytext=(4, 0), textcoords='offset points',
                        va='center', fontsize=7.0, color=TEAL)
        else:
            ax.annotate('96.4 = 96.4 (identical plan)', (96.4, i), xytext=(-6, 8.5),
                        textcoords='offset points', ha='right', va='center',
                        fontsize=7.2, color=NAVY, weight='bold')
    ax.set_xlim(0, 108)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_ylim(3.55, -0.55)
    ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y', length=0)
    ax.get_yticklabels()[-1].set_weight('bold')
    ax.legend(handles=[
        Line2D([], [], marker='o', ls='', color=NAVY, ms=4.5, label='Cloud DeepSeek'),
        Line2D([], [], marker='o', ls='', color=ICE, mec=TEAL, mew=0.9, ms=4.5, label='Local Qwen-4B')
    ], loc='lower left', bbox_to_anchor=(-0.02, 1.01), ncol=2, fontsize=7.3, columnspacing=0.9, handletextpad=0.3)

    fig.savefig(OUT_PDF_DIR / 'experiment_mechanisms.pdf', bbox_inches='tight', pad_inches=0.03)
    fig.savefig(OUT_EXP_DIR / 'experiment_mechanisms.png', dpi=220, bbox_inches='tight', pad_inches=0.03)
    fig.savefig(SCRATCH / 'fig3_exemplar.png', dpi=180, bbox_inches='tight', pad_inches=0.03)
    plt.close(fig)
    print('Rendered Exemplar-style Figures 2 & 3 successfully')
