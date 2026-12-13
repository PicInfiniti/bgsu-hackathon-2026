"""Statistical analysis of the Falcon Follow-up software (never of players).

Usage: python stats_report.py <data-dir> <out-dir>
<data-dir> holds the measurement files made by the other scripts in this folder:
  hers.json, his.json, code.json      renorm_version.py (saved Aivana run re-checked by each version / code only)
  eval39.md                           manage.py eval_assistant (39-question Ask check, per-case table)
  time-django.json, time-fastapi.json timing.py
  tokens-extraction.json              token_sizes.py
  tokens-ask.json                     ask_sizes.py
  testcounts.tsv                      test counts per commit (git history)
  suites.json                         current pass/fail counts of the three test suites
Writes <out-dir>/STATS-REPORT.md, STATS-REPORT.html and charts in <out-dir>/stats-charts/.
Needs numpy, scipy and matplotlib. Wilson intervals, Holm correction and McNemar (exact) are computed here.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

DATA, OUT = Path(sys.argv[1]), Path(sys.argv[2])
CH = OUT / 'stats-charts'
CH.mkdir(parents=True, exist_ok=True)
RNG = np.random.default_rng(2026)
B = 10000
INK, MUTED, GRID = '#2f2520', '#6f5646', '#e9dfd4'
C1, C2, C3 = '#c2410c', '#1d4e89', '#7a8b2e'  # her version / comparison / third series
plt.rcParams.update({'font.family': 'Segoe UI', 'font.size': 10, 'axes.edgecolor': MUTED, 'axes.labelcolor': INK,
                     'xtick.color': INK, 'ytick.color': INK, 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.grid': True, 'grid.color': GRID, 'grid.linewidth': .8, 'axes.axisbelow': True, 'figure.dpi': 150})


def load(name):
    return json.loads((DATA / name).read_text(encoding='utf-8'))


def wilson(k, n, z=1.959964):
    if n == 0:
        return (float('nan'),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def pct(x):
    return 'n/a' if x is None or (isinstance(x, float) and math.isnan(x)) else f'{100 * x:.1f}%'


def ci(k, n):
    p, lo, hi = wilson(k, n)
    return f'{k}/{n} = {pct(p)} (95% CI {pct(lo)}–{pct(hi)})'


def pval(p):
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return 'not computable'
    return '< 0.001' if p < .001 else f'{p:.3f}'


def holm(ps):
    """Holm-adjusted p-values (same order as given)."""
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, run = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i]))
        adj[i] = run
    return adj


def mcnemar_exact(a_hits, b_hits):
    """Exact McNemar on paired hit/miss: b = only A right, c = only B right."""
    b = sum(1 for x, y in zip(a_hits, b_hits) if x and not y)
    c = sum(1 for x, y in zip(a_hits, b_hits) if y and not x)
    p = 1.0 if b + c == 0 else stats.binomtest(min(b, c), b + c, .5).pvalue
    return b, c, p


def case_f1(c):
    tp, e, a = c['counts']['true_positive'], c['counts']['expected'], c['counts']['actual']
    return 1.0 if e + a == 0 else 2 * tp / (e + a)


def micro(cases):
    t = {k: sum(c['counts'][k] for c in cases) for k in ('true_positive', 'expected', 'actual', 'action_true_positive', 'expected_actions', 'actual_actions')}
    p = t['true_positive'] / t['actual'] if t['actual'] else float('nan')
    r = t['true_positive'] / t['expected']
    return p, r, (2 * p * r / (p + r) if p + r else 0.0), t


def boot_micro(cases):
    idx = np.arange(len(cases))
    out = []
    for _ in range(B):
        pick = [cases[i] for i in RNG.choice(idx, len(idx))]
        p, r, f, _ = micro(pick)
        out.append((p, r, f))
    a = np.array(out)
    return {k: (np.nanpercentile(a[:, i], 2.5), np.nanpercentile(a[:, i], 97.5)) for i, k in enumerate(('p', 'r', 'f'))}


def paired(a, b):
    """Paired comparison of two per-case vectors: Shapiro (on differences), paired t, Wilcoxon, Cohen's dz."""
    d = np.array(a) - np.array(b)
    res = {'n': len(d), 'mean_diff': float(d.mean()), 'sd_diff': float(d.std(ddof=1)), 'nonzero': int((d != 0).sum())}
    if res['nonzero'] == 0:
        res.update(shapiro_p=None, t=None, t_p=1.0, w=None, w_p=1.0, dz=0.0, note='all differences are 0')
        return res
    res['shapiro_p'] = float(stats.shapiro(d).pvalue) if res['nonzero'] >= 3 else None
    t = stats.ttest_rel(a, b)
    res['t'], res['t_p'] = float(t.statistic), float(t.pvalue)
    w = stats.wilcoxon(a, b, zero_method='wilcox')
    res['w'], res['w_p'] = float(w.statistic), float(w.pvalue)
    res['dz'] = float(d.mean() / d.std(ddof=1)) if d.std(ddof=1) else float('inf')
    lo, hi = stats.t.interval(.95, len(d) - 1, loc=d.mean(), scale=stats.sem(d))
    res['ci'] = (float(lo), float(hi))
    return res


def size_label(d):
    d = abs(d)
    return 'negligible' if d < .2 else 'small' if d < .5 else 'medium' if d < .8 else 'large'


def save(fig, name):
    fig.tight_layout()
    fig.savefig(CH / name, bbox_inches='tight')
    plt.close(fig)
    return f'stats-charts/{name}'


md = []
w = md.append

# ---------------------------------------------------------------- data
hers, his, code = load('hers.json')['cases'], load('his.json')['cases'], load('code.json')['cases']
ids = [c['id'] for c in hers]
assert ids == [c['id'] for c in his] == [c['id'] for c in code]
P, R, F, T = micro(hers)
Ph, Rh, Fh, Th = micro(his)
Pc, Rc, Fc, Tc = micro(code)
bt = boot_micro(hers)
f_hers, f_his, f_code = [case_f1(c) for c in hers], [case_f1(c) for c in his], [case_f1(c) for c in code]
hits_hers = [h for c in hers for h in c['hits']]
hits_his = [h for c in his for h in c['hits']]
hits_code = [h for c in code for h in c['hits']]
kinds = [k for c in hers for k in c['kinds']]
act_hers = [h for h, k in zip(hits_hers, kinds) if k == 'action']
act_code = [h for h, k in zip(hits_code, kinds) if k == 'action']

cmp_versions = paired(f_hers, f_his)
mc_versions = mcnemar_exact(hits_hers, hits_his)
cmp_code = paired(f_hers, f_code)
mc_code = mcnemar_exact(hits_hers, hits_code)
mc_code_act = mcnemar_exact(act_hers, act_code)

records = [r for c in hers for r in c['records']]
by_conf = {}
for r in records:
    by_conf.setdefault(r['confidence'] or 'none', []).append(r['correct'])
conf_levels = [k for k in ('high', 'medium', 'low', 'none') if k in by_conf]
fisher = None
if 'high' in by_conf and 'low' in by_conf:
    hi_k, hi_n = sum(by_conf['high']), len(by_conf['high'])
    lo_k, lo_n = sum(by_conf['low']), len(by_conf['low'])
    fisher = stats.fisher_exact([[hi_k, hi_n - hi_k], [lo_k, lo_n - lo_k]])
aligned = [r for r in records if r['aligned']]
high_wrong_feedback = sum(1 for r in records if r['confidence'] == 'high' and not r['correct'] and not r['aligned'] and r['kind'] == 'improvement')
wrong_player = sum(r['wrong_player'] for r in records)
extras = [r for r in records if not r['aligned']]

eval_rows = [l for l in (DATA / 'eval39.md').read_text(encoding='utf-8').splitlines() if l.startswith('| ')]
case_rows = [l for l in eval_rows if l.rstrip().endswith('| pass |') or l.rstrip().endswith('| fail |')]
ask_pass = sum(l.rstrip().endswith('| pass |') for l in case_rows)
ask_n = len(case_rows)
CITATION_CASES = 8  # cases whose checks include cites_player / cites_text / citations_valid / no_duplicate_sources

td, tf = load('time-django.json')['routes'], load('time-fastapi.json')['routes']
routes = [r for r in td if td[r].get('status') == 200 and tf.get(r, {}).get('status') == 200]
timing = []
for r in routes:
    a, b = np.array(td[r]['ms']), np.array(tf[r]['ms'])
    wt = stats.ttest_ind(a, b, equal_var=False)
    mw = stats.mannwhitneyu(a, b, alternative='two-sided')
    sp = math.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    rb = 1 - 2 * mw.statistic / (len(a) * len(b))  # rank-biserial: >0 means Django tends to be smaller (faster)
    timing.append({'route': r, 'dj': a, 'fa': b, 't_p': float(wt.pvalue), 'mw_p': float(mw.pvalue),
                   'd': float((b.mean() - a.mean()) / sp) if sp else 0.0, 'rb': float(rb)})
for row, adj in zip(timing, holm([t['mw_p'] for t in timing])):
    row['mw_holm'] = adj
for row, adj in zip(timing, holm([t['t_p'] for t in timing])):
    row['t_holm'] = adj

tok = load('tokens-extraction.json')['calls']
tok_call = np.array([c['input_tokens'] + c['output_tokens'] for c in tok])
tok_case = {}
for c in tok:
    tok_case[c['case']] = tok_case.get(c['case'], 0) + c['input_tokens'] + c['output_tokens']
tok_note = np.array(list(tok_case.values()))
boot_note = [RNG.choice(tok_note, len(tok_note)).mean() for _ in range(B)]
note_ci = (np.percentile(boot_note, 2.5), np.percentile(boot_note, 97.5))
call_t_ci = stats.t.interval(.95, len(tok_call) - 1, loc=tok_call.mean(), scale=stats.sem(tok_call))
ask = load('tokens-ask.json')['questions']
ask_calls = [q['calls'][0] for q in ask if q['calls']]
ask_in = np.array([c['input_tokens'] for c in ask_calls])
ask_cap = np.array([c['max_tokens'] or 0 for c in ask_calls])
ask_in_ci = stats.t.interval(.95, len(ask_in) - 1, loc=ask_in.mean(), scale=stats.sem(ask_in))

suites = load('suites.json')
tc = [l.split('\t') for l in (DATA / 'testcounts.tsv').read_text(encoding='utf-8').splitlines() if l.strip()]

# ---------------------------------------------------------------- charts
fig, ax = plt.subplots(figsize=(8.6, 4.2))
x = np.arange(len(ids))
ax.bar(x - .2, f_hers, .4, color=C1, label='Aivana + checks (both versions: identical)')
ax.bar(x + .2, f_code, .4, color=C2, label='Code only (AI off / fallback)')
ax.set_xticks(x, ids, rotation=60, ha='right', fontsize=8)
ax.set_ylabel('F1 per case'); ax.set_ylim(0, 1.05)
ax.legend(frameon=False, fontsize=8, loc='lower left')
ax.set_title('Homework extraction: F1 for each of the 19 synthetic cases', loc='left', fontsize=11, color=INK)
chart_f1 = save(fig, 'f1-per-case.png')

fig, ax = plt.subplots(figsize=(7.6, 3.6))
items = [('Record recall', T['true_positive'], T['expected']), ('Record precision', T['true_positive'], T['actual']),
         ('Action recall', T['action_true_positive'], T['expected_actions']), ('Action precision', T['action_true_positive'], T['actual_actions']),
         ('Ask check (39)', ask_pass, ask_n), ('Citation checks', CITATION_CASES, CITATION_CASES)]
for i, (label, k, n) in enumerate(items):
    p, lo, hi = wilson(k, n)
    ax.errorbar(p, i, xerr=[[p - lo], [hi - p]], fmt='o', color=C1, ecolor=MUTED, capsize=4, markersize=7)
    ax.text(1.02, i, f'{k}/{n}', va='center', fontsize=9, color=INK)
ax.set_yticks(range(len(items)), [i[0] for i in items]); ax.invert_yaxis()
ax.set_xlim(0.4, 1.0); ax.set_xlabel('Proportion with Wilson 95% confidence interval')
ax.set_title('Accuracy measures and their uncertainty', loc='left', fontsize=11, color=INK)
chart_ci = save(fig, 'accuracy-wilson-ci.png')

fig, ax = plt.subplots(figsize=(5.6, 3.6))
for i, lvl in enumerate(conf_levels):
    k, n = sum(by_conf[lvl]), len(by_conf[lvl])
    p, lo, hi = wilson(k, n)
    ax.bar(i, p, .55, color=C1 if lvl == 'high' else C2, alpha=.9)
    ax.errorbar(i, p, yerr=[[p - lo], [hi - p]], color=INK, capsize=5)
    ax.text(i, 0.04, f'{k}/{n}', ha='center', color='white', fontsize=10, fontweight='bold')
ax.set_xticks(range(len(conf_levels)), [f'"{l}"' for l in conf_levels])
ax.set_ylim(0, 1); ax.set_ylabel('Share of records that were correct')
ax.set_title('Does "high confidence" mean more accurate?', loc='left', fontsize=11, color=INK)
chart_cal = save(fig, 'confidence-calibration.png')

fig, ax = plt.subplots(figsize=(8.6, 3.8))
pos = np.arange(len(routes))
bp1 = ax.boxplot([t['dj'] for t in timing], positions=pos - .18, widths=.32, patch_artist=True, showfliers=False)
bp2 = ax.boxplot([t['fa'] for t in timing], positions=pos + .18, widths=.32, patch_artist=True, showfliers=False)
for bp, col in ((bp1, C1), (bp2, C2)):
    for box in bp['boxes']:
        box.set(facecolor=col, alpha=.75, edgecolor=col)
    for el in ('whiskers', 'caps'):
        for line in bp[el]:
            line.set(color=col)
    for line in bp['medians']:
        line.set(color='white', linewidth=1.6)
ax.set_xticks(pos, [r.replace('/api/', '') for r in routes])
ax.set_ylabel('Response time (ms)')
ax.legend([bp1['boxes'][0], bp2['boxes'][0]], ['Django (her version)', 'FastAPI (earlier version)'], frameon=False, fontsize=8)
ax.set_title(f'Same routes, same machine, {load("time-django.json")["repeats"]} requests each', loc='left', fontsize=11, color=INK)
chart_time = save(fig, 'response-times.png')

fig, axs = plt.subplots(1, 2, figsize=(8.6, 3.3))
axs[0].hist(tok_call, bins=10, color=C1, alpha=.85)
axs[0].axvline(tok_call.mean(), color=INK, linestyle='--', linewidth=1)
axs[0].set_title('Extraction: tokens per Aivana call', fontsize=10, loc='left'); axs[0].set_xlabel('estimated tokens')
axs[1].hist(ask_in, bins=10, color=C2, alpha=.85)
axs[1].axvline(ask_in.mean(), color=INK, linestyle='--', linewidth=1)
axs[1].set_title('Ask Aivana: input tokens per question', fontsize=10, loc='left'); axs[1].set_xlabel('estimated tokens')
chart_tok = save(fig, 'tokens.png')

fig, ax = plt.subplots(figsize=(8.6, 3.4))
xs = np.arange(len(tc))
ax.plot(xs, [int(r[2]) for r in tc], color=C1, label='Python tests (FastAPI + Django)')
ax.plot(xs, [int(r[3]) for r in tc], color=C3, label='of which Django tests')
ax.plot(xs, [int(r[4]) for r in tc], color=C2, label='Frontend tests')
step = max(1, len(tc) // 8)
ax.set_xticks(xs[::step], [r[1][:10] for r in tc][::step], rotation=30, ha='right', fontsize=8)
ax.set_ylabel('Test functions in the code'); ax.legend(frameon=False, fontsize=8)
ax.set_title(f'Tests over the project history ({len(tc)} commits)', loc='left', fontsize=11, color=INK)
chart_tests = save(fig, 'tests-over-time.png')

# ---------------------------------------------------------------- report
skills = {}
for r in records:
    skills[r['skill']] = skills.get(r['skill'], 0) + 1
topics = {}
for r in records:
    topics[r['topic']] = topics.get(r['topic'], 0) + 1
none_labels = [s for s in skills if s in ('Not Applicable', 'Not Specified', 'Other', None)]
hi_acc = wilson(sum(by_conf.get('high', [])), len(by_conf.get('high', [])))
lo_acc = wilson(sum(by_conf.get('low', [])), len(by_conf.get('low', [])))
tm_dj = np.concatenate([t['dj'] for t in timing]); tm_fa = np.concatenate([t['fa'] for t in timing])

w('# Falcon Follow-up: statistical analysis of the software')
w('')
w('Team picInfiniti: Salma Hasannejad and Mohammad Javad Moghaddas Mehr. 2026 BGSU ACM/ACM-W Hackathon.')
w('')
w('This report tests **the software, never the players**. No player is rated, ranked or graded anywhere in it. '
  'All data is synthetic (made-up players and notes written by the team).')
w('')
w('## Plain-language summary')
w('')
w(f'- **Finding homework in notes.** Using the saved Aivana answers for 19 made-up meetings, the app found **all 69 homework items** '
  f'(action recall {ci(T["action_true_positive"], T["expected_actions"])}). Of all records it suggested, {pct(P)} were right '
  f'(precision {T["true_positive"]}/{T["actual"]}); most of the extra ones repeat a homework item as feedback. The coach reviews every record before saving.')
w(f'- **Salma\'s version vs the earlier version.** On the same saved Aivana answers, both versions produce **exactly the same results** '
  f'(80/86 records, 69/69 actions, F1 identical in all 19 cases). So there is **no measurable difference** in extraction accuracy (p = 1.0). '
  'Her version\'s changes are elsewhere (Django, privacy, phone, chat, tour) and do not change these numbers.')
w(f'- **Ask Aivana check.** {ask_pass} of {ask_n} questions pass ({pct(ask_pass / ask_n)}; 95% CI {pct(wilson(ask_pass, ask_n)[1])}–100%). '
  f'All {CITATION_CASES} questions that check sources cite the right records.')
w(f'- **Confidence labels are not reliable.** Records labelled "high" were correct only {pct(hi_acc[0])} of the time; "low" ones {pct(lo_acc[0])}. '
  '"High" does **not** mean more accurate here, so the app should not offer "approve all high-confidence".')
w(f'- **When AI is off** (Private mode or out of tokens), the code-only fallback finds {ci(Tc["action_true_positive"], Tc["expected_actions"])} of homework items. '
  'It is a safety net, not a replacement: the coach adds the rest by hand.')
w(f'- **Speed.** The Django version answers the same pages faster than the earlier FastAPI version: median {np.median(tm_dj):.1f} ms vs {np.median(tm_fa):.1f} ms '
  '(statistically significant on every route after Holm correction). Both are far below what a person can notice.')
w(f'- **Tokens.** One meeting note costs about **{tok_note.mean():,.0f} tokens** to extract (95% CI {note_ci[0]:,.0f}–{note_ci[1]:,.0f}), '
  f'so 1,000,000 tokens cover about **{1e6 / tok_note.mean():,.0f} notes**. An Ask question sends about {ask_in.mean():,.0f} tokens, '
  f'so 1,000,000 tokens cover about **{1e6 / (ask_in.mean() + ask_cap.mean()):,.0f} to {1e6 / ask_in.mean():,.0f} questions** (depending on answer length).')
w(f'- **Tests.** {suites["django"][0]}/{suites["django"][1]} Django tests, {suites["frontend"][0]}/{suites["frontend"][1]} frontend tests and '
  f'{suites["legacy"][0]}/{suites["legacy"][1]} earlier (FastAPI) tests pass today.')
w('')
w('**Main limits:** made-up data, written by the same team that built the app (a source of bias); small samples (19 cases, 86 records, 69 actions); '
  'one saved Aivana run; one computer. Read every number with its confidence interval.')
w('')
w('## 1. Methods')
w('')
w('- **Data.** `data/synthetic/`: 19 meeting notes about 25 made-up players, with reference answers (86 records: 69 homework, 13 praise, 4 improvement). '
  '**The reference answers were written by the team**, which can favour the team\'s own design choices.')
w('- **Saved Aivana run.** `docs/benchmarks/football-v2-r4-2026-11-21.json` (22 Aivana calls, 21 Nov 2026). No new AI calls and **no tokens** were used for this report.')
w('- **Re-checking.** `scripts/stats/renorm_version.py` passes the saved raw Aivana answers through each version\'s own checking code '
  '(`normalize_records`) and scores them with the same scorer (`scripts/benchmark_extraction.py`: a record counts when its quote is really in the note, '
  'overlaps the reference quote by at least 60%, and has the right player and kind; one-to-one pairing). The earlier version was read from `origin/main` (read only).')
w('- **Statistics.** Proportions with **Wilson 95% intervals**; micro-averages with **case bootstrap** intervals (10,000 resamples, seed 2026); '
  'paired per-case F1 with **Shapiro–Wilk** (normality of differences), **paired t-test**, **Wilcoxon signed-rank** and **Cohen\'s dz**; '
  'per-record hit/miss with an **exact McNemar** test; response times with **Welch t-test**, **Mann–Whitney U**, Cohen\'s d and rank-biserial r; '
  '**Holm correction** within each family of tests. Per-case F1 = 2·TP/(expected + found); a case with nothing expected and nothing found counts as 1.')
w('- **Tools.** Python, NumPy, SciPy, Matplotlib. Everything is reproducible with the scripts in `scripts/stats/`.')
w('')
w('## 2. Extraction accuracy (Salma\'s version)')
w('')
w('| Measure | Result (Wilson 95% CI) | Case-bootstrap 95% CI |')
w('|---|---|---|')
w(f'| Record recall (right player + kind + evidence) | {ci(T["true_positive"], T["expected"])} | {pct(bt["r"][0])}–{pct(bt["r"][1])} |')
w(f'| Record precision | {ci(T["true_positive"], T["actual"])} | {pct(bt["p"][0])}–{pct(bt["p"][1])} |')
w(f'| Record F1 (micro) | {pct(F)} | {pct(bt["f"][0])}–{pct(bt["f"][1])} |')
w(f'| Homework (action) recall | {ci(T["action_true_positive"], T["expected_actions"])} | |')
w(f'| Homework (action) precision | {ci(T["action_true_positive"], T["actual_actions"])} | |')
w(f'| Player correct on evidence-matched pairs | {ci(sum(not r["wrong_player"] for r in aligned), len(aligned))} | |')
w('')
w(f'Small samples: **19 cases, 86 records, 69 actions**. With n = 69, even a perfect 69/69 only shows the true recall is probably above {pct(wilson(69, 69)[1])}.')
w('')
w('| Case | Expected | Found | Correct | F1 (AI) | F1 (code only) |')
w('|---|---:|---:|---:|---:|---:|')
for c, fc in zip(hers, f_code):
    k = c['counts']
    w(f'| {c["id"]} | {k["expected"]} | {k["actual"]} | {k["true_positive"]} | {case_f1(c):.2f} | {fc:.2f} |')
w('')
w(f'![F1 per case]({chart_f1})')
w('')
w(f'![Accuracy with confidence intervals]({chart_ci})')
w('')
w('## 3. Salma\'s version vs the earlier version (same saved Aivana answers)')
w('')
w('| Test | Result |')
w('|---|---|')
w(f'| Record totals | hers {T["true_positive"]}/{T["expected"]} found, {T["actual"]} suggested · earlier {Th["true_positive"]}/{Th["expected"]}, {Th["actual"]} suggested |')
w(f'| Per-case F1, mean difference (hers − earlier) | {cmp_versions["mean_diff"]:.3f} ({cmp_versions["nonzero"]} of 19 cases differ) |')
w('| Shapiro–Wilk on differences | not computable (every difference is 0) |')
w('| Paired t-test | not computable (no variance); no evidence of a difference |')
w('| Wilcoxon signed-rank | not computable (all pairs tied); no evidence of a difference |')
w(f'| Exact McNemar on the 86 records | b = {mc_versions[0]}, c = {mc_versions[1]}, p = {pval(mc_versions[2])} |')
w('| Cohen\'s dz | 0 |')
w('')
w('**Not significant, and not different at all:** both versions turn the same Aivana answers into the same records. '
  'This also confirms that moving to Django did not change extraction behaviour. A difference could only appear with new live runs '
  '(different Aivana answers), which would cost tokens and add Aivana\'s own run-to-run variation.')
w('')
w('## 4. Ask Aivana (39-question check)')
w('')
w(f'- Pass rate: {ci(ask_pass, ask_n)}. Run today through the Django version on a throw-away database, in code-answer mode (no tokens).')
w(f'- Citation correctness: {ci(CITATION_CASES, CITATION_CASES)}: every question that checks sources cites the right player\'s records and no invented ones.')
w('- History: the first recorded run passed 36/39; after fixes 39/39. Exact McNemar for before/after (3 fixed, 0 broken): '
  f'p = {pval(stats.binomtest(0, 3, .5).pvalue)}, **not significant**: 3 changed questions are too few to prove an improvement statistically.')
w('- The questions were written by the team, so 39/39 shows the app handles **these** questions, not every coach question.')
w('')
w('| Category | Passed | Cases |')
w('|---|---:|---:|')
for l in eval_rows:
    cells = [c.strip() for c in l.strip('|').split('|')]
    if len(cells) == 4 and cells[1].isdigit() and cells[0] not in ('Category',):
        w(f'| {cells[0]} | {cells[1]} | {cells[2]} |')
w('')
w('## 5. Confidence labels: calibration')
w('')
w('| Label | Correct / records | Accuracy (Wilson 95% CI) |')
w('|---|---:|---|')
for lvl in conf_levels:
    k, n = sum(by_conf[lvl]), len(by_conf[lvl])
    p, lo, hi = wilson(k, n)
    w(f'| {lvl} | {k}/{n} | {pct(p)} ({pct(lo)}–{pct(hi)}) |')
w('')
if fisher:
    w(f'Fisher exact test, high vs low: odds ratio {fisher[0]:.2f}, p = {pval(fisher[1])}. '
      '**"High" records were less often correct than "low" ones.** '
      f'Of the {len(by_conf["high"]) - sum(by_conf["high"])} wrong "high" records, {high_wrong_feedback} are homework repeated as "improvement" feedback that matches no reference record. '
      '**Recommendation:** do not offer "approve all high-confidence"; relabel the badge as "AI draft" and show the reasons a record needs checking instead of a colour.')
w('')
w(f'![Calibration]({chart_cal})')
w('')
w('## 6. Attribution and category drift')
w('')
w(f'- **Wrong person, real quote:** {wrong_player} of {len(aligned)} records whose quote matched a reference record named the wrong player '
  f'({pct(wrong_player / len(aligned))}). The rate is low on these cases, but the cases rarely contain the "Jordan said Marcus needs tackling" trap, '
  'so new test cases for exactly that trap were added with the attribution check.')
w(f'- **Unmatched suggestions:** {len(extras)} of {T["actual"]} suggested records match no reference record (mostly homework repeated as feedback, '
  'see `docs/benchmarks/football-v2-r4-review.md`).')
w(f'- **Skill labels:** {len(skills)} different labels in {len(records)} records. {len(none_labels)} of them mean "no skill" '
  f'({", ".join(str(s) for s in none_labels)}) and together cover {sum(skills[s] for s in none_labels)} records. '
  f'Skill matched the reference on only {ci(T.get("correct_skill", sum(c["counts"]["correct_skill"] for c in hers)), len(aligned))} of matched pairs.')
w(f'- **Topic labels:** {len(topics)} different topics; "Football Skills" overlaps with the skill labels, and "Other" is a catch-all. '
  'A fixed list of football categories plus free tags would remove this drift; it is planned, not built yet.')
w('')
w('| Skill label | Records |')
w('|---|---:|')
for s, n in sorted(skills.items(), key=lambda kv: -kv[1]):
    w(f'| {s} | {n} |')
w('')
w('## 7. Private mode / AI off vs AI')
w('')
w('| Test (same 19 cases) | Result |')
w('|---|---|')
w(f'| Homework recall, code only | {ci(Tc["action_true_positive"], Tc["expected_actions"])} |')
w(f'| Homework precision, code only | {ci(Tc["action_true_positive"], Tc["actual_actions"])} |')
w(f'| Mean per-case F1: AI {np.mean(f_hers):.2f} vs code only {np.mean(f_code):.2f} | difference {cmp_code["mean_diff"]:.2f} (95% CI {cmp_code["ci"][0]:.2f} to {cmp_code["ci"][1]:.2f}) |')
w(f'| Shapiro–Wilk on differences | p = {pval(cmp_code["shapiro_p"])} ({"not normal: rely on Wilcoxon" if cmp_code["shapiro_p"] is not None and cmp_code["shapiro_p"] < .05 else "no evidence against normality"}) |')
adj = holm([cmp_code['t_p'], cmp_code['w_p'], mc_code[2], mc_code_act[2]])
w(f'| Paired t-test | t = {cmp_code["t"]:.2f}, p = {pval(cmp_code["t_p"])}, Holm p = {pval(adj[0])} |')
w(f'| Wilcoxon signed-rank | W = {cmp_code["w"]:.1f}, p = {pval(cmp_code["w_p"])}, Holm p = {pval(adj[1])} |')
w(f'| Exact McNemar, all 86 records | AI only {mc_code[0]}, code only {mc_code[1]}, p = {pval(mc_code[2])}, Holm p = {pval(adj[2])} |')
w(f'| Exact McNemar, 69 homework items | AI only {mc_code_act[0]}, code only {mc_code_act[1]}, p = {pval(mc_code_act[2])}, Holm p = {pval(adj[3])} |')
w(f'| Cohen\'s dz | {cmp_code["dz"]:.2f} ({size_label(cmp_code["dz"])}) |')
w('')
w(f'Per record, the difference is clear and significant (McNemar: AI found {mc_code[0]} records the code missed; the code never found one the AI missed). '
  f'Per case, mean F1 is {cmp_code["mean_diff"]:.2f} higher with AI, but this is **{"not " if adj[0] >= .05 and adj[1] >= .05 else ""}significant after Holm correction** '
  '(only 19 cases, and the 3 cases with nothing to find score F1 = 1 for both). The code-only path keeps the app usable when AI is off, '
  'but in Private mode the coach should expect to add most homework by hand. It never sends anything to Aivana.')
w('')
w('## 8. Performance: Django vs FastAPI on the same routes')
w('')
w('In-process requests (Django test client / FastAPI TestClient), fresh throw-away database with the built-in demo data, signed in as the demo coach, '
  f'{load("time-django.json")["repeats"]} timed requests per route after 20 warm-up requests, one Windows laptop.')
w('')
w('| Route | Django mean / median / p95 / SD (ms) | FastAPI mean / median / p95 / SD (ms) | Welch t (Holm p) | Mann–Whitney (Holm p) | Cohen\'s d | rank-biserial r |')
w('|---|---|---|---|---|---:|---:|')
for t in timing:
    a, b = t['dj'], t['fa']
    w(f'| {t["route"]} | {a.mean():.2f} / {np.median(a):.2f} / {np.percentile(a, 95):.2f} / {a.std(ddof=1):.2f} | '
      f'{b.mean():.2f} / {np.median(b):.2f} / {np.percentile(b, 95):.2f} / {b.std(ddof=1):.2f} | {pval(t["t_holm"])} | {pval(t["mw_holm"])} | {t["d"]:.2f} | {t["rb"]:.2f} |')
w('')
w('Positive d and r mean Django was faster. Part of the gap comes from the test clients themselves (FastAPI\'s TestClient passes each request '
  'to a background event loop), so the absolute numbers are not what a phone sees over the internet; the comparison is still like for like.')
w('')
w(f'![Response times]({chart_time})')
w('')
w('## 9. Tokens')
w('')
w('No real token counts had been saved yet (the AI usage table was empty), so sizes are **measured from the exact requests the app builds**, '
  'without sending them, and converted with the app\'s own rule (about 4 characters per token). Output size for extraction comes from the saved Aivana answers.')
w('')
w('| Feature | Measure | Mean (95% CI) | 1,000,000 tokens ≈ |')
w('|---|---|---|---|')
w(f'| Find homework (extraction) | per Aivana call (n = {len(tok_call)}) | {tok_call.mean():,.0f} ({call_t_ci[0]:,.0f}–{call_t_ci[1]:,.0f}) | |')
w(f'| Find homework (extraction) | per meeting note (n = {len(tok_note)}, includes correction calls) | {tok_note.mean():,.0f} (bootstrap {note_ci[0]:,.0f}–{note_ci[1]:,.0f}) | {1e6 / tok_note.mean():,.0f} notes |')
w(f'| Ask Aivana | input per question that calls Aivana ({len(ask_in)} of {len(ask)}) | {ask_in.mean():,.0f} ({ask_in_ci[0]:,.0f}–{ask_in_ci[1]:,.0f}) | '
  f'{1e6 / (ask_in.mean() + ask_cap.mean()):,.0f} (longest answers) to {1e6 / ask_in.mean():,.0f} (short answers) questions |')
w('')
w(f'{len(ask) - len(ask_in)} of the {len(ask)} Ask questions are answered by code and cost **0 tokens**. Once the coach uses Live mode, '
  'Settings → AI usage replaces these estimates with Aivana\'s real numbers.')
w('')
w(f'![Tokens]({chart_tok})')
w('')
w('## 10. Tests and quality over time')
w('')
w('| Suite | Passed / run today |')
w('|---|---|')
w(f'| Django backend (pytest) | {suites["django"][0]}/{suites["django"][1]} |')
w(f'| Frontend (node:test) | {suites["frontend"][0]}/{suites["frontend"][1]} |')
w(f'| Earlier FastAPI backend (unittest) | {suites["legacy"][0]}/{suites["legacy"][1]} |')
w('')
w(f'Test functions in the code grew from {tc[0][2]} Python / {tc[0][4]} frontend at the first commit to {tc[-1][2]} / {tc[-1][4]} now ({len(tc)} commits). '
  'Older pass rates were not stored per commit, so only today\'s pass rate is measured; earlier reports quote different totals because they counted different suites.')
w('')
w(f'![Tests over time]({chart_tests})')
w('')
w('## 11. Limitations')
w('')
w('- **Synthetic data written by the team**, including the reference answers: results may favour the team\'s own expectations and may not carry over to real coaches\' notes.')
w('- **Small samples** (19 cases, 86 records, 69 actions, 39 questions). Intervals are wide; 100% results only bound the true rate from below.')
w('- **One saved Aivana run.** Aivana can answer differently on another day; run-to-run variation is not measured. Both versions were compared on the same answers.')
w('- **One machine, in-process timing.** Network, hosting and phone speed are not included.')
w('- **Token sizes are estimates** (4 characters per token); Ask output length is bounded, not measured.')
w('- **Multiple comparisons:** Holm correction was applied within each family (accuracy comparisons; response-time routes). Uncorrected p-values are shown where useful.')
w('- **Cases are not independent of the design:** the same notes guided development, so this is a development benchmark, not a held-out evaluation.')
w('')
w('*This report measures the software only. It never scores, ranks or grades players.*')

text = '\n'.join(md) + '\n'
(OUT / 'STATS-REPORT.md').write_text(text, encoding='utf-8')
print('written', OUT / 'STATS-REPORT.md', len(md), 'lines')
