"""Figures for Paper 1 (print, one IEEE column wide), from the same answers as analyze_results.py.

  fig_accuracy.png  accuracy per model in Devanagari and as typed by writers (R-nat), sorted by Devanagari accuracy
  fig_writers.png   per model, % of pairs of two writers' versions of a question answered one right, one wrong

Numbers come from paper1/stats.json (scripts/robust_stats.py).

Usage: python scripts/make_figures.py [--out paper1/figures]
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
BLUE, ORANGE = '#2a78d6', '#eb6834'          # validated categorical slots 1-2 (dataviz reference palette)
INK, MUTED, GRID = '#0b0b0b', '#52514e', '#e4e3df'
NAMES = {'gpt-6-luna': 'GPT-6 Luna', 'gemini-3.1-flash-lite': 'Gemini 3.1 Flash-Lite',
         'gemma-4-26b-a4b': 'Gemma 4 26B-A4B', 'nemotron-3-ultra': 'Nemotron 3 Ultra', 'qwen3.8-27b': 'Qwen3.8-27B',
         'Qwen3-8B': 'Qwen3-8B', 'gpt-oss-20b': 'gpt-oss-20b', 'ministral-8b': 'Ministral 3 8B',
         'Phi-4-mini-instruct': 'Phi-4-mini', 'Qwen2.5-7B-Instruct': 'Qwen2.5-7B'}

plt.rcParams.update({'font.family': 'serif', 'font.serif': ['Times New Roman', 'DejaVu Serif'], 'font.size': 7.5,
                     'axes.edgecolor': MUTED, 'axes.labelcolor': INK, 'xtick.color': MUTED, 'ytick.color': INK,
                     'axes.spines.top': False, 'axes.spines.right': False})


def accuracy_figure(stats, out):
    """Question-level accuracy on D, R-iso and R-tool, labelled with the pure script effect R-iso - D."""
    ms = {m: v for m, v in stats['models'].items() if m != 'POOLED'}
    order = sorted(ms, key=lambda m: ms[m]['D'])
    y = range(len(order))
    fig, ax = plt.subplots(figsize=(3.4, 2.5), dpi=300)
    ax.axvline(25, color=MUTED, lw=0.8, ls=(0, (3, 3)), zorder=0)
    ax.text(25.8, len(order) - 0.45, 'chance', color=MUTED, fontsize=6.5, va='top')
    for i, m in zip(y, order):
        ax.plot([ms[m]['R_iso'], ms[m]['D']], [i, i], color='#c3c2b7', lw=2, solid_capstyle='round', zorder=1)
    ax.scatter([ms[m]['D'] for m in order], y, s=22, color=BLUE, edgecolor='white', linewidth=0.8, zorder=3,
               label='D (Devanagari)')
    ax.scatter([ms[m]['R_iso'] for m in order], y, s=22, color=ORANGE, edgecolor='white', linewidth=0.8, zorder=3,
               label='R-iso (strict ISO)')
    ax.scatter([ms[m]['R_tool'] for m in order], y, s=9, marker='D', facecolor='none', edgecolor=INK, linewidth=0.6,
               zorder=4, label='R-tool (typing)')
    for i, m in zip(y, order):
        gap = stats['contrasts']['R_iso - D']['per_model'][m]
        ax.text(max(ms[m]['D'], ms[m]['R_tool']) + 1.8, i, f'{gap:+.1f}'.replace('-', '−'), va='center',
                fontsize=6.5, color=MUTED)
    ax.set_yticks(list(y), [NAMES.get(m, m) for m in order])
    ax.set_xlim(20, 90)
    ax.set_xlabel('Accuracy (%)')
    ax.grid(axis='x', color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.legend(loc='lower center', bbox_to_anchor=(0.42, 1.0), ncol=3, frameon=False, fontsize=6.3,
              handletextpad=0.2, columnspacing=1.0)
    fig.tight_layout(pad=0.3)
    fig.savefig(out / 'fig_accuracy.png')
    plt.close(fig)
    return order


def writer_figure(stats, order, out):
    """Per model, % of writer pairs answered one right, one wrong, with 95% question-bootstrap intervals."""
    pr = stats['pairs']
    vals = [pr[m]['split'] for m in order]
    lo = [pr[m]['split'] - pr[m]['split_ci'][0] for m in order]
    hi = [pr[m]['split_ci'][1] - pr[m]['split'] for m in order]
    fig, ax = plt.subplots(figsize=(3.4, 2.2), dpi=300)
    ax.barh(range(len(order)), vals, height=0.62, color=BLUE, edgecolor='white', linewidth=0.8)
    ax.errorbar(vals, range(len(order)), xerr=[lo, hi], fmt='none', ecolor=INK, elinewidth=0.7, capsize=1.5)
    for i, m in enumerate(order):
        ax.text(pr[m]['split_ci'][1] + 0.6, i, f'{vals[i]:.0f}%', va='center', fontsize=6.5, color=MUTED)
    ax.set_yticks(range(len(order)), [NAMES.get(m, m) for m in order])
    ax.set_xlim(0, 37)
    ax.set_xlabel('Writer pairs answered one right, one wrong (%)')
    ax.grid(axis='x', color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    fig.tight_layout(pad=0.3)
    fig.savefig(out / 'fig_writers.png')
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'paper1' / 'figures'))
    out = Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    stats = json.loads((ROOT / 'paper1' / 'stats.json').read_text(encoding='utf-8'))
    order = accuracy_figure(stats, out)
    writer_figure(stats, order, out)
    print('wrote', out / 'fig_accuracy.png', out / 'fig_writers.png')


if __name__ == '__main__':
    main()
