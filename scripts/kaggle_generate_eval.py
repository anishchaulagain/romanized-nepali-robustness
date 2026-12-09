"""Score open-weight models by generation, exactly as the API models are scored (free Kaggle GPU, 2x T4).

The probability-based scorer (kaggle_logprob_eval.py) reads the next-token distribution after "Answer:". This
script instead lets the model write its reply with greedy decoding (the equivalent of temperature 0), and takes
the answer letter with the same parser as scripts/run_eval.py, so all ten models in Paper 1 are scored the same
way. The prompt is the user message alone, through the model's chat template, with no "Answer:" prefill.
Thinking is turned off for Qwen3, as for the API models without reasoning. A reply with no letter counts as wrong.

On Kaggle (GPU T4 x2):
  python kaggle_generate_eval.py --model Qwen/Qwen3-8B --prompts /kaggle/working/prompts.jsonl
Output: /kaggle/working/<model>_gen.jsonl, resumable; rows match run_eval.py plus 'scoring': 'generation'.
"""
import argparse
import json
import os
import re
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def parse_letter(text):
    """Same as scripts/run_eval.py: a bare letter, an explicit 'answer: X', or else the last standalone A-D."""
    t = (text or '').strip()
    if re.fullmatch(r'\(?([ABCD])[).:]?', t):
        return re.sub(r'[^ABCD]', '', t)
    m = re.findall(r'answer\s*(?:is)?\s*[:\-]?\s*\(?([ABCD])\b', t, re.I)
    if m:
        return m[-1].upper()
    m = re.findall(r'(?<![A-Za-z])([ABCD])(?![A-Za-z])', t)
    return m[-1] if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--prompts', required=True)
    ap.add_argument('--out', default=None)
    ap.add_argument('--batch', type=int, default=8)
    ap.add_argument('--max-new-tokens', type=int, default=1024)  # as for the API models without reasoning
    args = ap.parse_args()

    name = args.model.split('/')[-1]
    out = Path(args.out or f'/kaggle/working/{name}_gen.jsonl')
    done = {}
    if out.exists():
        for line in open(out, encoding='utf-8'):
            r = json.loads(line)
            done[r['key']] = r.get('phash')
    todo = [p for p in map(json.loads, open(args.prompts, encoding='utf-8')) if done.get(p['key'], '-') != p.get('phash')]
    print(f'{name}: {len(done)} done, {len(todo)} to generate')

    tok = AutoTokenizer.from_pretrained(args.model, token=os.environ.get('HF_TOKEN'))
    tok.padding_side = 'left'
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float16, device_map='auto',
                                                 token=os.environ.get('HF_TOKEN'))
    model.eval()

    def chat(p):
        return tok.apply_chat_template([{'role': 'user', 'content': p['prompt']}], tokenize=False,
                                       add_generation_prompt=True, enable_thinking=False)

    # Long Belebele passages first in small batches would waste padding; sort by length, keep output order free.
    todo.sort(key=lambda p: len(p['prompt']))
    with open(out, 'a', encoding='utf-8') as f:
        for start in range(0, len(todo), args.batch):
            batch = todo[start:start + args.batch]
            enc = tok([chat(p) for p in batch], return_tensors='pt', padding=True,
                      add_special_tokens=False).to(model.device)
            with torch.no_grad():
                gen = model.generate(**enc, max_new_tokens=args.max_new_tokens, do_sample=False,
                                     pad_token_id=tok.pad_token_id)
            for p, row in zip(batch, gen[:, enc['input_ids'].shape[1]:]):
                text = tok.decode(row, skip_special_tokens=True)
                pred = parse_letter(text)
                rec = {k: p.get(k) for k in ('key', 'item_id', 'source', 'category', 'condition', 'writer', 'answer',
                                             'phash')}
                rec.update({'model': name, 'model_id': args.model, 'output': text[:2000], 'pred': pred,
                            'correct': pred == p['answer'], 'scoring': 'generation',
                            'finish': 'length' if len(row) >= args.max_new_tokens else 'stop',
                            'time': time.strftime('%Y-%m-%dT%H:%M:%S')})
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            f.flush()
            if (start // args.batch) % 25 == 0:
                print(f'  {start + len(batch)}/{len(todo)}')


if __name__ == '__main__':
    main()
