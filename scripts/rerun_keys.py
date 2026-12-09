"""Ask chosen prompts again for one model and append the answers (the newest answer per prompt is the one used).

Used to make every Nemotron 3 Ultra answer come from NVIDIA's API: its first 38 answers had come from the same
model on OpenRouter's free endpoint.

Usage: python scripts/rerun_keys.py --model nemotron-3-ultra --where-model-id-endswith :free
       python scripts/rerun_keys.py --model gemini-3.1-flash-lite --errors   # API errors (e.g. HTTP 503)
"""
import argparse
import json
import time
import urllib.error

import run_eval as r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--where-model-id-endswith', default=None)
    ap.add_argument('--errors', action='store_true', help='re-ask answers that were API errors, not model replies')
    args = ap.parse_args()
    provider, model, extra = r.MODELS[args.model]
    path = r.RESULTS / f'{args.model}.jsonl'
    latest = r.latest(path)
    def is_error(v):
        out = str(v.get('output', ''))
        return str(v.get('finish')) == 'error' or out.startswith('<HTTP') or out.startswith('<error>')
    redo = {k for k, v in latest.items()
            if (args.where_model_id_endswith and v['model_id'].endswith(args.where_model_id_endswith))
            or (args.errors and is_error(v))}
    prompts = {p['key']: p for p in r.prompts(r.ROOT / 'data' / 'collected' / 'eval_items.jsonl',
                                               r.ROOT / 'data' / 'collected' / 'eval_repeats.jsonl')}
    todo = [prompts[k] for k in sorted(redo) if k in prompts]
    print(f'{args.model}: asking {len(todo)} prompts again through {provider} ({model})')
    env = r.load_env()
    gap = r.PROVIDERS[provider][2]
    with open(path, 'a', encoding='utf-8') as f:
        for i, p in enumerate(todo, 1):
            for attempt in range(6):
                try:
                    text, finish, usage = r.ask(provider, model, extra, p['prompt'], env)
                    if not text.strip() and attempt < 2 and str(finish).upper() not in ('MAX_TOKENS', 'LENGTH'):
                        continue
                    break
                except urllib.error.HTTPError as e:
                    if e.code in (429, 500, 502, 503, 504) and attempt < 5:
                        time.sleep(min(120, 5 * 2 ** attempt))
                        continue
                    text, finish, usage = f'<HTTP {e.code}>', 'error', {}
                    break
                except Exception as e:  # noqa: BLE001 - timeouts and network errors: retry, then record the error
                    if attempt < 5:
                        time.sleep(min(120, 5 * 2 ** attempt))
                        continue
                    text, finish, usage = f'<error> {e}', 'error', {}
                    break
            pred = r.parse_letter(text)
            rec = {k: p[k] for k in ('key', 'item_id', 'source', 'category', 'condition', 'writer', 'answer', 'phash')}
            rec.update({'model': args.model, 'model_id': model, 'output': text[:2000], 'pred': pred, 'finish': finish,
                        'usage': usage, 'correct': pred == p['answer'], 'time': time.strftime('%Y-%m-%dT%H:%M:%S')})
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            f.flush()
            time.sleep(gap)
            if i % 10 == 0:
                print(f'  {i}/{len(todo)}')
    after = r.latest(path)
    print('still matching:', sum(1 for k, v in after.items()
          if (args.where_model_id_endswith and v['model_id'].endswith(args.where_model_id_endswith))
          or (args.errors and is_error(v))))


if __name__ == '__main__':
    main()
