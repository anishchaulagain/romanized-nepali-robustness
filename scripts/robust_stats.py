"""Question-level estimates with question-clustered uncertainty: the numbers reported in Paper 1.

Every accuracy is a question-level mean: each question counts once, and for R-nat a question's score is the mean
over the writers who typed it. Differences between conditions (Δ) are taken on the same questions, so Δ equals the
difference of the accuracies shown next to it. Uncertainty comes from resampling questions (cluster bootstrap), so
writer versions and writer pairs of one question always move together. p-values come from sign-flipping the
per-question differences.

  1  accuracy per model and condition, Δ with 95% CI and p
  2  R-nat vs R-tool and R-std vs R-tool
  3  writer pairs: different letter / one right one wrong, with 95% CI
  4  per writer R-nat - R-tool, on all their questions and on the balanced subset typed by all four writers
  5  category table
  6  hierarchical models: condition effect with crossed random effects; variance of R-nat answers by question,
     question x model, writer, writer x model and typed version
  7  conditional logit odds ratios with question-clustered bootstrap intervals
  8  shared version difficulty: permutation of writer labels within question and model
  9  sampling design: Belebele passages as resampling clusters, Belebele alone, NeCCo reweighted to the
     category sizes it was sampled from

Usage: python scripts/robust_stats.py [--boot 4000] [--clogit-boot 300] [--json paper1/stats.json]
"""
import argparse
import json
import math
import os
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.discrete.conditional_models import ConditionalLogit
from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM

from analyze_results import load

ROOT = Path(__file__).resolve().parents[1]
CORE = ['W8', 'W4', 'W5', 'W7']                          # platform codes of the four writers
PAPER = dict(zip(CORE, ['W1', 'W2', 'W3', 'W4']))        # codes used in the paper
CONDS = ['D', 'R_iso', 'R_tool', 'R_std', 'R_nat']
rng = np.random.default_rng(0)


def answers():
    exclude = set(os.environ.get('EXCLUDE_MODELS', 'gemini-3.5-flash').split())
    rows, _ = load({'W1', 'W2'}, exclude)
    rows = [r for r in rows if r['condition'] not in ('R_nat', 'R_rep') or r['writer'] in CORE]
    return pd.DataFrame([{'model': r['model'], 'item': r['item_id'], 'category': r['category'],
                          'condition': r['condition'],
                          'writer': r['writer'] if r['condition'] in ('R_nat', 'R_rep') else '-',
                          'pred': r.get('pred'), 'correct': int(bool(r['correct']))} for r in rows])


def cube(df, items, models, writers=None):
    """models x questions arrays: D, R_iso, R_tool, R_std (nan where missing), R_nat (mean over writers)."""
    out = {}
    for c in ['D', 'R_iso', 'R_tool', 'R_std']:
        p = df[df.condition == c].pivot_table(index='model', columns='item', values='correct')
        out[c] = p.reindex(index=models, columns=items).values
    n = df[df.condition == 'R_nat']
    if writers is not None:
        n = n[n.writer.isin(writers)]
    p = n.groupby(['model', 'item']).correct.mean().unstack()
    out['R_nat'] = p.reindex(index=models, columns=items).values
    return out


def boot_ci(diff, reps):
    """diff: models x questions (nan allowed). Mean over models of per-model question means, CI over questions."""
    q = diff.shape[1]
    est = np.nanmean(np.nanmean(diff, axis=1))
    idx = rng.integers(0, q, size=(reps, q))
    bs = np.array([np.nanmean(np.nanmean(diff[:, i], axis=1)) for i in idx])
    return est, np.percentile(bs, 2.5), np.percentile(bs, 97.5)


def signflip_p(diff, reps=20000):
    """Two-sided p for mean per-question difference = 0, flipping the sign of each question's difference."""
    d = np.nanmean(diff, axis=0) if diff.ndim == 2 else diff
    d = d[~np.isnan(d)]
    obs = abs(d.mean())
    flips = rng.choice([-1, 1], size=(reps, len(d)))
    null = np.abs((flips * d).mean(axis=1))
    return (1 + np.sum(null >= obs - 1e-12)) / (reps + 1)


def fmt_p(p):
    return 'p < 0.001' if p < 0.001 else f'p = {p:.3f}'


def section_accuracy(df, models, items, reps, res):
    c = cube(df, items, models)
    print('1. Question-level accuracy (%) and Δ = R-nat - D on the same questions [95% question-bootstrap CI]')
    print(f"{'model':<24}{'D':>7}{'R_iso':>8}{'R_tool':>8}{'R_std':>8}{'R_nat':>8}   {'Δ':>6} {'CI':>16}  p")
    res['models'] = {}
    for i, m in enumerate(models + ['POOLED']):
        sl = slice(None) if m == 'POOLED' else slice(i, i + 1)
        acc = {k: 100 * np.nanmean(np.nanmean(v[sl], axis=1)) for k, v in c.items()}
        diff = c['R_nat'][sl] - c['D'][sl]
        est, lo, hi = boot_ci(diff, reps)
        p = signflip_p(diff)
        res['models'][m] = {**{k: round(v, 1) for k, v in acc.items()},
                            'delta': round(100 * est, 1), 'ci': [round(100 * lo, 1), round(100 * hi, 1)], 'p': p}
        print(f"{m:<24}{acc['D']:7.1f}{acc['R_iso']:8.1f}{acc['R_tool']:8.1f}{acc['R_std']:8.1f}{acc['R_nat']:8.1f}   "
              f"{100 * est:+6.1f} [{100 * lo:+5.1f}, {100 * hi:+5.1f}]  {fmt_p(p)}")
    print('   R_std is defined for 211 questions; the other columns for all 241.\n')
    return c


def section_contrasts(c, models, reps, res):
    print('2. Other contrasts on the same questions, pooled over models [95% CI]')
    res['contrasts'] = {}
    for name, a, b in [('R_iso - D', 'R_iso', 'D'), ('R_tool - R_iso', 'R_tool', 'R_iso'),
                       ('R_nat - R_tool', 'R_nat', 'R_tool'), ('R_std - R_tool', 'R_std', 'R_tool'),
                       ('R_tool - D', 'R_tool', 'D'), ('R_std - D', 'R_std', 'D'), ('R_nat - R_iso', 'R_nat', 'R_iso')]:
        diff = c[a] - c[b]
        est, lo, hi = boot_ci(diff, reps)
        p = signflip_p(diff)
        per = {m: round(100 * np.nanmean(diff[i]), 1) for i, m in enumerate(models)}
        res['contrasts'][name] = {'est': round(100 * est, 1), 'ci': [round(100 * lo, 1), round(100 * hi, 1)],
                                  'p': p, 'per_model': per}
        print(f'   {name:<16}{100 * est:+6.1f} [{100 * lo:+5.1f}, {100 * hi:+5.1f}]  {fmt_p(p)}')
        if name in ('R_iso - D', 'R_tool - R_iso', 'R_nat - R_tool', 'R_std - R_tool', 'R_tool - D'):
            ps = {}
            for i, m in enumerate(models):
                ps[m] = signflip_p(diff[i])
            res['contrasts'][name]['per_model_p'] = ps
            print('      per model: ' + ', '.join(f'{m} {per[m]:+.1f} ({fmt_p(ps[m])})' for m in models))
    print()


def section_pairs(df, models, items, reps, res):
    """For each question: number of writer pairs, pairs with different letters, pairs split right/wrong."""
    print('3. Writer pairs (two writers, same question): % different letter / % one right one wrong [95% CI]')
    n = df[df.condition == 'R_nat']
    res['pairs'] = {}
    tot = np.zeros((len(models), len(items), 3))
    for mi, m in enumerate(models):
        g = n[n.model == m]
        for qi, (it, h) in enumerate(g.groupby('item')):
            pass
        by = {it: h for it, h in g.groupby('item')}
        for qi, it in enumerate(items):
            h = by.get(it)
            if h is None:
                continue
            recs = list(h[['pred', 'correct']].itertuples(index=False))
            for a, b in combinations(recs, 2):
                tot[mi, qi] += [1, a.pred != b.pred, a.correct != b.correct]
    q = len(items)
    idx = rng.integers(0, q, size=(reps, q))
    for mi, m in enumerate(models + ['POOLED']):
        t = tot.sum(axis=0) if m == 'POOLED' else tot[mi]
        diff_rate, split_rate = t[:, 1].sum() / t[:, 0].sum(), t[:, 2].sum() / t[:, 0].sum()
        bs = np.array([t[i, 2].sum() / t[i, 0].sum() for i in idx])
        lo, hi = np.percentile(bs, [2.5, 97.5])
        res['pairs'][m] = {'pairs': int(t[:, 0].sum()), 'different': round(100 * diff_rate),
                           'split': round(100 * split_rate), 'split_ci': [round(100 * lo), round(100 * hi)]}
        print(f'   {m:<24} pairs {int(t[:, 0].sum()):>5}  different {100 * diff_rate:4.0f}%  '
              f'split {100 * split_rate:4.1f}% [{100 * lo:4.1f}, {100 * hi:4.1f}]')
    print()


def section_writers(df, models, items, reps, res):
    print('4. Per writer, pooled over models: R-nat - R-tool on the questions they typed [95% CI]')
    n = df[df.condition == 'R_nat']
    all4 = [it for it, g in n.groupby('item') if set(g.writer) == set(CORE)]
    res['balanced_questions'] = len(all4)
    res['writers'] = {}
    for label, its in [('all questions', items), (f'balanced subset ({len(all4)} questions)', all4)]:
        print(f'   {label}')
        for w in CORE:
            c = cube(df, its, models, writers=[w])
            diff = c['R_nat'] - c['R_tool']
            est, lo, hi = boot_ci(diff, reps)
            dd = c['R_nat'] - c['D']
            e2, l2, h2 = boot_ci(dd, reps)
            p = signflip_p(diff)
            res['writers'].setdefault(label.split(' (')[0], {})[PAPER[w]] = {
                'questions': int((~np.isnan(c['R_nat'][0])).sum()),
                'nat_minus_tool': round(100 * est, 1), 'ci': [round(100 * lo, 1), round(100 * hi, 1)], 'p': p,
                'nat_minus_D': round(100 * e2, 1), 'ci_D': [round(100 * l2, 1), round(100 * h2, 1)]}
            print(f'     {PAPER[w]} ({w}) R-nat - R-tool {100 * est:+5.1f} [{100 * lo:+5.1f}, {100 * hi:+5.1f}] '
                  f'{fmt_p(p)}   R-nat - D {100 * e2:+5.1f} [{100 * l2:+5.1f}, {100 * h2:+5.1f}]')
        c = cube(df, its, models)
        acc = {k: round(100 * np.nanmean(np.nanmean(v, axis=1)), 1) for k, v in c.items()}
        est, lo, hi = boot_ci(c['R_nat'] - c['D'], reps)
        res.setdefault('subsets', {})[label.split(' (')[0]] = {**acc, 'delta': round(100 * est, 1),
                                                               'ci': [round(100 * lo, 1), round(100 * hi, 1)]}
        print(f'     pooled: D {acc["D"]}  R_tool {acc["R_tool"]}  R_std {acc["R_std"]}  R_nat {acc["R_nat"]}  '
              f'Δ {100 * est:+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}]')
    print()


def section_categories(df, models, res):
    print('5. Question-level accuracy (%) by category, pooled over models')
    res['categories'] = {}
    for cat, g in df.groupby('category'):
        its = sorted(g.item.unique())
        c = cube(g, its, models)
        acc = {k: 100 * np.nanmean(np.nanmean(v, axis=1)) if not np.all(np.isnan(v)) else float('nan')
               for k, v in c.items()}
        d = 100 * np.nanmean(np.nanmean(c['R_nat'] - c['D'], axis=1))
        res['categories'][cat] = {'n': len(its), **{k: round(v, 1) for k, v in acc.items()}, 'delta': round(d, 1)}
        print(f"   {cat:<12} n={len(its):>3}  D {acc['D']:5.1f}  R_tool {acc['R_tool']:5.1f}  "
              f"R_std {acc['R_std']:5.1f}  R_nat {acc['R_nat']:5.1f}  Δ {d:+5.1f}")
    print()


def section_hierarchical(df, res):
    print('6. Hierarchical logistic models (variational Bayes; 95% posterior intervals)')
    if 'glmm_condition' not in res:  # model a
        d = df.assign(condition=pd.Categorical(df.condition, CONDS), qm=df.item + '|' + df.model)
        vc = {'question': '0 + C(item)', 'question x model': '0 + C(qm)'}
        glmm = BinomialBayesMixedGLM.from_formula('correct ~ C(condition) + C(model)', vc, d)
        fit = glmm.fit_vb()
        res['glmm_condition'] = {}
        print('   a) all conditions; random intercepts for question and question x model')
        for i, n in enumerate(glmm.exog_names):
            if n.startswith('C(condition)'):
                m, s = fit.fe_mean[i], fit.fe_sd[i]
                k = n.split('T.')[1].rstrip(']')
                res['glmm_condition'][k] = [round(math.exp(m), 2), round(math.exp(m - 1.96 * s), 2),
                                            round(math.exp(m + 1.96 * s), 2)]
                print(f'      {k:<8} OR {math.exp(m):.2f} [{math.exp(m - 1.96 * s):.2f}, {math.exp(m + 1.96 * s):.2f}]')
        for name, m in zip(glmm.vcp_names, fit.vcp_mean):
            print(f'      SD {name}: {math.exp(m):.2f}')
        res['glmm_condition_sd'] = {n: round(math.exp(m), 2) for n, m in zip(glmm.vcp_names, fit.vcp_mean)}

    n = df[df.condition == 'R_nat'].copy()
    n['version'] = n.item + '|' + n.writer
    n['qm'] = n.item + '|' + n.model
    n['wm'] = n.writer + '|' + n.model
    # question x model (2,410 levels) is estimated in model a; leaving it out here keeps the fit tractable
    vc = {'question': '0 + C(item)', 'writer': '0 + C(writer)', 'writer x model': '0 + C(wm)',
          'typed version': '0 + C(version)'}
    glmm = BinomialBayesMixedGLM.from_formula('correct ~ C(model)', vc, n)
    fit = glmm.fit_vb()
    res['glmm_rnat_sd'] = {}
    print('   b) R-nat only: where does the variation come from? (SD on the logit scale)')
    for name, m, s in zip(glmm.vcp_names, fit.vcp_mean, fit.vcp_sd):
        res['glmm_rnat_sd'][name] = [round(math.exp(m), 2), round(math.exp(m - 1.96 * s), 2),
                                     round(math.exp(m + 1.96 * s), 2)]
        print(f'      {name:<17} SD {math.exp(m):.2f} [{math.exp(m - 1.96 * s):.2f}, {math.exp(m + 1.96 * s):.2f}]')
    print()


def clogit(d):
    x = pd.get_dummies(pd.Categorical(d.condition, CONDS), drop_first=True).astype(float)
    fit = ConditionalLogit(d.correct.values, x.values, groups=d.group.values).fit(disp=0)
    pair = []
    for a, b in [('R_tool', 'R_nat'), ('R_iso', 'R_tool')]:  # b vs a directly
        sub = d.condition.isin([a, b]).values
        f = ConditionalLogit(d.correct.values[sub], (d.condition.values[sub] == b).astype(float)[:, None],
                             groups=d.group.values[sub]).fit(disp=0)
        pair.append(f.params[0])
    return np.r_[fit.params, pair]


def section_clogit(df, reps, res):
    print(f'7. Conditional logit within (question, model): odds ratio vs D, question-cluster bootstrap ({reps} reps)')
    d = df.assign(group=(df.item + '|' + df.model).factorize()[0])
    est = clogit(d)
    items = d.item.unique()
    by = {it: g for it, g in d.groupby('item')}
    bs = []
    for r in range(reps):
        pick = rng.choice(items, len(items))
        parts = []
        for k, it in enumerate(pick):
            g = by[it].copy()
            g['group'] = g.group.astype(str) + f'_{k}'
            parts.append(g)
        b = pd.concat(parts)
        b['group'] = b.group.factorize()[0]
        bs.append(clogit(b))
    bs = np.array(bs)
    res['clogit'] = {}
    for i, name in enumerate(CONDS[1:] + ['R_nat vs R_tool', 'R_tool vs R_iso']):
        lo, hi = np.percentile(bs[:, i], [2.5, 97.5])
        res['clogit'][name] = [round(math.exp(est[i]), 2), round(math.exp(lo), 2), round(math.exp(hi), 2)]
        print(f'   {name:<16} OR {math.exp(est[i]):.2f} [{math.exp(lo):.2f}, {math.exp(hi):.2f}]')
    print()


def section_shared(df, reps, res):
    """Null: within a question, which writer's version a model gets right is exchangeable across writers. Permute
    writer labels within each (question, model), which keeps every question's and model's accuracy fixed and keeps
    pairs from the same question together."""
    print('8. Do models agree on which version is harder? (writer labels permuted within question and model)')
    n = df[df.condition == 'R_nat']
    mats = []
    for _, g in n.groupby('item'):
        piv = g.pivot_table(index='model', columns='writer', values='correct').dropna()
        if piv.shape[1] >= 2:
            mats.append(piv.values)

    def stat(ms):
        agree = []
        for m in ms:
            for a, b in combinations(range(m.shape[1]), 2):
                d = m[:, a] - m[:, b]
                d = d[d != 0]
                if len(d) >= 3:
                    agree.append(max((d > 0).sum(), (d < 0).sum()) / len(d))
        return np.mean(agree), len(agree)

    obs, k = stat(mats)
    null = np.array([stat([np.array([rng.permutation(row) for row in m]) for m in mats])[0] for _ in range(reps)])
    p = (1 + np.sum(null >= obs)) / (reps + 1)
    res['shared'] = {'pairs_3plus': k, 'agree': round(100 * obs), 'chance': round(100 * null.mean()), 'p': p}
    print(f'   pairs with 3+ models split: {k}; agreeing on the harder version {100 * obs:.0f}% '
          f'(permutation mean {100 * null.mean():.0f}%, {fmt_p(p)})\n')


def passage_of():
    """item -> resampling cluster: the passage for Belebele questions, the question itself for NeCCo."""
    out = {}
    for line in open(ROOT / 'data' / 'collected' / 'eval_items.jsonl', encoding='utf-8'):
        r = json.loads(line)
        out[r['item_id']] = 'P:' + r['D']['passage'] if r['source'] == 'belebele' else r['item_id']
    return out


# NeCCo questions the sample was drawn from, per category: those with a released romanization (all festivals,
# which have none). Counted from data/raw/necco with scripts/prepare_annotation.py's loader.
NECCO_POP = {'kinship': 235, 'festivals': 223, 'etiquette': 199, 'proverbs': 190, 'geography': 174, 'agriculture': 124}
CONTRASTS = [('R_iso - D', 'R_iso', 'D'), ('R_tool - R_iso', 'R_tool', 'R_iso'), ('R_tool - D', 'R_tool', 'D'), ('R_nat - D', 'R_nat', 'D'), ('R_std - R_tool', 'R_std', 'R_tool'),
             ('R_nat - R_tool', 'R_nat', 'R_tool')]


def wmean(diff, w):
    """Mean over models of each model's weighted mean over questions (nan questions dropped)."""
    ok = ~np.isnan(diff)
    return np.mean(np.nansum(np.where(ok, diff, 0) * w, axis=1) / np.sum(ok * w, axis=1))


def section_design(df, models, items, reps, res):
    print('9. Sampling design: passage-clustered bootstrap, Belebele alone, NeCCo reweighted to its categories')
    c = cube(df, items, models)
    cl = passage_of()
    clusters = sorted({cl[i] for i in items})
    members = {k: [j for j, i in enumerate(items) if cl[i] == k] for k in clusters}
    src = np.array(['belebele' if cl[i].startswith('P:') else 'necco' for i in items])
    cat = dict(zip(df.item, df.category))
    res['design'] = {'clusters': len(clusters), 'belebele_passages': sum(k.startswith('P:') for k in clusters)}
    print(f"   {len(items)} questions in {len(clusters)} clusters "
          f"({res['design']['belebele_passages']} Belebele passages, {sum(src == 'necco')} NeCCo questions)")

    def report(label, cols, boot_idx, weights=None):
        out = {}
        for name, a, b in CONTRASTS:
            diff = (c[a] - c[b])[:, cols]
            w = np.ones(len(cols)) if weights is None else weights
            est = wmean(diff, w)
            bs = np.array([wmean(diff[:, ix], w[ix]) for ix in boot_idx])
            lo, hi = np.percentile(bs, [2.5, 97.5])
            out[name] = {'est': round(100 * est, 1), 'ci': [round(100 * lo, 1), round(100 * hi, 1)]}
            print(f'     {name:<15}{100 * est:+6.1f} [{100 * lo:+5.1f}, {100 * hi:+5.1f}]')
        res['design'][label] = out

    # a) all questions, resampling clusters (a Belebele passage carries all its questions)
    print('   a) all 241 questions, clusters resampled')
    pick = rng.integers(0, len(clusters), size=(reps, len(clusters)))
    idx = [np.concatenate([members[clusters[k]] for k in row]) for row in pick]
    report('all_clustered', np.arange(len(items)), idx)
    # b) Belebele alone, passages resampled
    bel = np.where(src == 'belebele')[0]
    pas = sorted({cl[items[j]] for j in bel})
    pos = {j: n for n, j in enumerate(bel)}
    pick = rng.integers(0, len(pas), size=(reps, len(pas)))
    idx = [np.concatenate([[pos[j] for j in members[pas[k]]] for k in row]) for row in pick]
    print(f'   b) Belebele alone ({len(bel)} questions, {len(pas)} passages resampled)')
    report('belebele_passage', bel, idx)
    # c) NeCCo, equal weight per category (as sampled) and reweighted to the category sizes it was drawn from
    nec = np.where(src == 'necco')[0]
    cats = np.array([cat[items[j]] for j in nec])
    strata = {k: np.where(cats == k)[0] for k in sorted(set(cats))}

    def strat_idx():
        return [np.concatenate([rng.choice(v, len(v)) for v in strata.values()]) for _ in range(reps)]
    print(f'   c) NeCCo alone ({len(nec)} questions), resampled within category; equal weight per category')
    report('necco_sample', nec, strat_idx())
    w = np.array([NECCO_POP[k] / len(strata[k]) for k in cats], dtype=float)
    print(f'   d) NeCCo reweighted to the {sum(NECCO_POP.values())} questions it was sampled from '
          f'({", ".join(f"{k} {v}" for k, v in NECCO_POP.items())})')
    report('necco_population', nec, strat_idx(), w)
    print()


def section_repeats(everything, models, reps, res):
    """Same writer, same question, typed twice (hidden repeats) versus two different writers on the same questions."""
    print('10. Hidden repeats: answer changes within a writer versus between writers, on the same questions')
    rep = everything[everything.condition == 'R_rep']
    nat = everything[everything.condition == 'R_nat']
    if rep.empty:
        print('   no answers for R_rep yet\n')
        return
    m = rep.merge(nat, on=['model', 'item', 'writer'], suffixes=('_rep', '_orig'))
    items = sorted(m.item.unique())
    mods = set(m.model)
    within = {it: [] for it in items}
    for r in m.itertuples():
        within[r.item].append((r.pred_rep != r.pred_orig, r.correct_rep != r.correct_orig))
    between = {it: [] for it in items}
    for (mod, it), g in nat[nat.item.isin(items)].groupby(['model', 'item']):
        if mod in mods:
            recs = list(g[['pred', 'correct']].itertuples(index=False))
            between[it] += [(a.pred != b.pred, a.correct != b.correct) for a, b in combinations(recs, 2)]

    def rate(d, its, k):
        v = [x[k] for it in its for x in d[it]]
        return np.mean(v) if v else np.nan
    out = {'questions': len(items), 'versions': int(m[['item', 'writer']].drop_duplicates().shape[0]),
           'models': len(mods)}
    idx = rng.integers(0, len(items), size=(reps, len(items)))
    for k, label in [(0, 'different letter'), (1, 'one right, one wrong')]:
        w, b = rate(within, items, k), rate(between, items, k)
        bs = np.array([[rate(within, [items[j] for j in ix], k), rate(between, [items[j] for j in ix], k)]
                       for ix in idx])
        d = bs[:, 1] - bs[:, 0]
        out[label] = {'within': round(100 * w, 1), 'between': round(100 * b, 1),
                      'within_ci': [round(100 * x, 1) for x in np.percentile(bs[:, 0], [2.5, 97.5])],
                      'between_ci': [round(100 * x, 1) for x in np.percentile(bs[:, 1], [2.5, 97.5])],
                      'diff_ci': [round(100 * x, 1) for x in np.percentile(d, [2.5, 97.5])]}
        print(f"   {label:<22} within writer {100 * w:4.1f}% {out[label]['within_ci']}   "
              f"between writers {100 * b:4.1f}% {out[label]['between_ci']}   difference CI {out[label]['diff_ci']}")
    res['repeats'] = out
    print(f"   {out['versions']} repeated versions of {out['questions']} questions, {out['models']} models\n")


def section_typing(df, reps, res):
    """Which part of a writer's typing matters: spelling distance or word-splitting distance from R-tool?
    Per (model, version): y = correct on R-nat minus correct on R-tool. Predictors (standardized):
    spelling distance = 1 - character similarity to R-tool with spaces removed; splitting distance =
    |words in R-nat / words in D - 1|. Linear probability model, CI from resampling questions."""
    from check_responses import similarity
    print('11. Human typing: spelling distance versus word-splitting distance (R-nat - R-tool, per version)')

    def texts(v):
        return [v['question'], *v['options'].values()] + ([v['passage']] if v.get('passage') else [])
    feats = {}
    for line in open(ROOT / 'data' / 'collected' / 'eval_items.jsonl', encoding='utf-8'):
        r = json.loads(line)
        if r['writer'] not in CORE:
            continue
        nat, tool, dev = ' '.join(texts(r['R_nat'])), ' '.join(texts(r['R_tool'])), ' '.join(texts(r['D']))
        feats[(r['item_id'], r['writer'])] = (1 - similarity(nat, tool),
                                              abs(len(nat.split()) / max(1, len(dev.split())) - 1))
    tool = df[df.condition == 'R_tool'].set_index(['model', 'item']).correct
    n = df[df.condition == 'R_nat']
    rows = [(r.item, r.correct - tool[(r.model, r.item)], *feats[(r.item, r.writer)]) for r in n.itertuples()
            if (r.item, r.writer) in feats]
    t = pd.DataFrame(rows, columns=['item', 'y', 'spell', 'split'])
    raw = (t.spell.mean(), t.split.mean())
    for c in ['spell', 'split']:
        t[c] = (t[c] - t[c].mean()) / t[c].std()
    print(f'   mean spelling distance {raw[0]:.2f}, mean splitting distance {raw[1]:.2f} (raw, per answer)')

    def fit(d):
        x = np.c_[np.ones(len(d)), d.spell.values, d.split.values]
        return np.linalg.lstsq(x, d.y.values, rcond=None)[0][1:]
    est = fit(t)
    items = t.item.unique()
    by = {it: g for it, g in t.groupby('item')}
    bs = np.array([fit(pd.concat([by[it] for it in rng.choice(items, len(items))])) for _ in range(reps)])
    res['typing'] = {'raw_means': [round(raw[0], 3), round(raw[1], 3)]}
    for i, name in enumerate(['spelling distance', 'splitting distance']):
        lo, hi = np.percentile(bs[:, i], [2.5, 97.5])
        res['typing'][name] = [round(100 * est[i], 2), round(100 * lo, 2), round(100 * hi, 2)]
        print(f'   {name:<20} {100 * est[i]:+.2f} points per SD [{100 * lo:+.2f}, {100 * hi:+.2f}]')
    print()


def holm(pvals):
    """Holm-Bonferroni adjusted p-values for a dict name -> p."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m, out, run = len(items), {}, 0.0
    for i, (k, pv) in enumerate(items):
        run = max(run, min(1.0, (m - i) * pv))
        out[k] = run
    return out


def section_equivalence(c, models, reps, res, margins=(2.0, 3.0)):
    """Claims of 'no effect' need equivalence tests, not non-significance. Two one-sided tests (TOST) at alpha 0.05
    are equivalent to the 90% question-bootstrap interval lying inside +-margin points. Per-model tests of the
    script effect get Holm-corrected p-values."""
    print('12. Equivalence tests (TOST via 90% question-bootstrap CI) and Holm-corrected per-model tests')
    res['equivalence'] = {}
    q = c['D'].shape[1]
    idx = rng.integers(0, q, size=(reps, q))
    for name, a, b in [('R_tool - R_iso', 'R_tool', 'R_iso'), ('R_nat - R_tool', 'R_nat', 'R_tool'),
                       ('R_nat - R_iso', 'R_nat', 'R_iso')]:
        diff = c[a] - c[b]
        est = np.nanmean(np.nanmean(diff, axis=1))
        bs = np.array([np.nanmean(np.nanmean(diff[:, i], axis=1)) for i in idx])
        lo, hi = np.percentile(bs, [5, 95])
        eq = {f'within_{m:g}': bool(-m / 100 < lo and hi < m / 100) for m in margins}
        res['equivalence'][name] = {'est': round(100 * est, 1), 'ci90': [round(100 * lo, 1), round(100 * hi, 1)], **eq}
        print(f'   {name:<16}{100 * est:+5.1f}, 90% CI [{100 * lo:+.1f}, {100 * hi:+.1f}]  ' +
              '  '.join(f'equivalent within +-{m:g}: {"yes" if eq[f"within_{m:g}"] else "no"}' for m in margins))
    res['holm'] = {}
    for name in ('R_iso - D', 'R_tool - R_iso', 'R_std - R_tool'):
        ps = res['contrasts'][name].get('per_model_p')
        if ps:
            adj = holm(ps)
            res['holm'][name] = {m: round(v, 4) for m, v in adj.items()}
            sig = [m for m, v in adj.items() if v < 0.05]
            print(f'   {name:<16} significant after Holm (10 tests): {len(sig)}  ' + ', '.join(sig))
    print()


def section_writer_model(df, models, items, reps, res):
    """Appendix table: for every writer and model, R-nat - R-tool on that writer's questions, with 95% CI."""
    print('13. Writer x model: R-nat - R-tool (points) on each writer\'s questions [95% question-bootstrap CI]')
    res['writer_model'] = {}
    for w in CORE:
        c = cube(df, items, models, writers=[w])
        row = {}
        for i, m in enumerate(models):
            diff = c['R_nat'][i:i + 1] - c['R_tool'][i:i + 1]
            est, lo, hi = boot_ci(diff, reps)
            row[m] = [round(100 * est, 1), round(100 * lo, 1), round(100 * hi, 1)]
        res['writer_model'][PAPER[w]] = row
        print(f'   {PAPER[w]}: ' + ', '.join(f'{m.split("-")[0]} {v[0]:+.1f}' for m, v in row.items()))
    n_sig = sum(1 for w in res['writer_model'].values() for v in w.values() if v[1] > 0 or v[2] < 0)
    res['writer_model_significant_cells'] = n_sig
    print(f'   cells whose interval excludes zero: {n_sig} of {len(CORE) * len(models)} '
          f'(about {0.05 * len(CORE) * len(models):.0f} expected by chance)\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--boot', type=int, default=4000)
    ap.add_argument('--clogit-boot', type=int, default=300)
    ap.add_argument('--perm', type=int, default=2000)
    ap.add_argument('--json', default=str(ROOT / 'paper1' / 'stats.json'))
    ap.add_argument('--resume', action='store_true', help='keep slow sections already in --json')
    args = ap.parse_args()
    everything = answers()
    df = everything[everything.condition.isin(CONDS)]
    models = sorted(df.model.unique())
    items = sorted(df.item.unique())
    print(f'{len(df)} answers, {len(models)} models, {len(items)} questions, '
          f'{df[df.condition == "R_nat"].groupby(["item", "writer"]).ngroups} typed versions\n')
    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    res = json.loads(out.read_text(encoding='utf-8')) if out.exists() and args.resume else {}

    def save():
        out.write_text(json.dumps(res, indent=1, default=float), encoding='utf-8')

    # sections 1-5 are fast and always rerun; the slow ones are skipped when --resume finds their results
    c = section_accuracy(df, models, items, args.boot, res)
    section_contrasts(c, models, args.boot, res)
    section_pairs(df, models, items, args.boot, res)
    section_writers(df, models, items, args.boot, res)
    section_categories(df, models, res)
    save()
    section_equivalence(c, models, args.boot, res)
    section_writer_model(df, models, items, 2000, res)
    section_repeats(everything, models, args.boot, res)
    section_typing(df, 1000, res)
    save()
    for key, run in [('design', lambda: section_design(df, models, items, args.boot, res)),
                     ('glmm_rnat_sd', lambda: section_hierarchical(df, res)),
                     ('shared', lambda: section_shared(df, args.perm, res)),
                     ('clogit', lambda: section_clogit(df, args.clogit_boot, res))]:
        if key in res:
            print(f'(skipping {key}: already in {out})\n')
            continue
        run()
        save()
    print('wrote', args.json)


if __name__ == '__main__':
    main()
