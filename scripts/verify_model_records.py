"""Check the model records reported in the paper (Table III, Appendix F) against the answers actually analysed.

For every model, from the answers the analysis uses (the newest answer per prompt in results/<model>.jsonl):
the model identifier sent with each request, the provider endpoint and request settings (from scripts/run_eval.py,
which built every API request), how the answers were scored, the first and last answer timestamps, and the
number of answers and of answers that hit the output limit or returned no letter.

Usage: python scripts/verify_model_records.py [--json paper1/model_records.json]
"""
import argparse
import json
from collections import Counter
from pathlib import Path

import run_eval as r

ROOT = Path(__file__).resolve().parents[1]
OPEN = {'Phi-4-mini-instruct', 'Qwen2.5-7B-Instruct', 'Qwen3-8B'}
SKIP = {'gemini-3.5-flash'}  # paused run, not in the paper


def settings(provider, extra):
    """The request settings ask() in run_eval.py sends, merged with the model's extra fields."""
    base = {'gemini': {'temperature': 0, 'maxOutputTokens': 1024},
            'openai': {'max_completion_tokens': 4096},
            }.get(provider, {'temperature': 0, 'max_tokens': 1024})
    return {**base, **extra}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', default=str(ROOT / 'paper1' / 'model_records.json'))
    args = ap.parse_args()
    out = {}
    for path in sorted(r.RESULTS.glob('*.jsonl')):
        name = path.stem
        if name in SKIP:
            continue
        rows = [v for v in r.latest(path).values() if v.get('writer') not in ('W1', 'W2') or v['condition'] in ('D', 'R_iso', 'R_tool', 'R_std')]
        times = sorted(v['time'] for v in rows if v.get('time'))
        rec = {'answers': len(rows), 'model_ids': dict(Counter(v['model_id'] for v in rows)),
               'first': times[0][:10], 'last': times[-1][:10],
               'scoring': dict(Counter(v.get('scoring', 'probabilities' if v.get('probs') else 'generation') for v in rows)),
               'no_letter': sum(v.get('pred') is None for v in rows),
               'hit_output_limit': sum(str(v.get('finish', '')).upper() in ('LENGTH', 'MAX_TOKENS') for v in rows)}
        if name in OPEN:
            rec.update({'provider': 'local (Kaggle, 2x T4), Hugging Face weights',
                        'endpoint': 'none (transformers generate, greedy, max 1,024 new tokens)'})
        else:
            provider, model, extra = r.MODELS[name]
            rec.update({'provider': provider, 'endpoint': r.PROVIDERS[provider][0].split('?')[0],
                        'configured_id': model, 'settings': settings(provider, extra)})
        out[name] = rec
        print(f"{name:<24} ids {rec['model_ids']}  {rec['first']}..{rec['last']}  n={rec['answers']}  "
              f"scoring {rec['scoring']}  no letter {rec['no_letter']}  limit {rec['hit_output_limit']}")
        if 'settings' in rec:
            print(f"{'':<24} {rec['endpoint']}  {rec['settings']}")
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(out, indent=1), encoding='utf-8')
    print('wrote', args.json)


if __name__ == '__main__':
    main()
