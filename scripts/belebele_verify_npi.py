"""Verify the claim that Belebele's romanized Nepali questions and options are not transliterations of its
Devanagari questions and options (Paper 1, Section 3).

Belebele's paper says its romanized passages were transliterated by annotators with IndicXlit support; it does
not say how the romanized questions and options were produced. This script tests, item by item, whether each
romanized field (passage, question, option) contains the same words as its Devanagari counterpart:

  - two independent word comparisons: (a) Devanagari transliterated with unidecode and (b) with our Nepali
    transliterator (R-tool); both sides reduced to consonant skeletons so that spelling choices do not count
  - character similarity after the same reduction
  - references: the same romanized field against a different item (unrelated text), and NeCCo's released
    romanization against its Devanagari (a known word-for-word romanization)
  - the distribution over all 900 questions, and the 61 questions used in AKSHAR
  - a blind rating sheet of 30 random questions (Devanagari, R-tool, released romanization, English), for a fluent
    speaker to label as transliteration / light edit / different wording

Usage: python scripts/belebele_verify_npi.py [--sheet paper1/belebele_rating_sheet.csv]
"""
import argparse
import csv
import json
import random
import statistics
from difflib import SequenceMatcher
from pathlib import Path

from belebele_romanization_check import load, same_words, skeleton
from transliterate import romanize

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data' / 'raw'
FIELDS = {'passage': ['flores_passage'], 'question': ['question'],
          'option': ['mc_answer1', 'mc_answer2', 'mc_answer3', 'mc_answer4']}


def same_words_tool(dev, lat):
    """Like same_words, but Devanagari goes through our Nepali transliterator first."""
    return same_words(romanize(str(dev)), lat)


def char_sim(dev, lat):
    a = ''.join(skeleton(w) for w in romanize(str(dev)).split())
    b = ''.join(skeleton(w) for w in str(lat).split())
    return SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else float('nan')


def summarize(vals):
    v = [x for x in vals if x == x]
    q = statistics.quantiles(v, n=4)
    return {'n': len(v), 'mean': round(statistics.mean(v), 3), 'median': round(statistics.median(v), 3),
            'q1': round(q[0], 3), 'q3': round(q[2], 3),
            'share_ge_0.8': round(sum(x >= 0.8 for x in v) / len(v), 3),
            'share_lt_0.5': round(sum(x < 0.5 for x in v) / len(v), 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sheet', default=str(ROOT / 'paper1' / 'belebele_rating_sheet.csv'))
    ap.add_argument('--json', default=str(ROOT / 'paper1' / 'belebele_verify.json'))
    args = ap.parse_args()
    dev = load(RAW / 'belebele' / 'npi_Deva.jsonl')
    lat = load(RAW / 'belebele' / 'npi_Latn.jsonl')
    eng = load(RAW / 'belebele' / 'eng_Latn.jsonl')
    keys = sorted(set(dev) & set(lat))
    rng = random.Random(0)
    res = {'questions': len(keys)}
    print(f'{len(keys)} Belebele Nepali questions paired by (passage link, question number)\n')
    seen_passages = set()
    for field, cols in FIELDS.items():
        uni, tool, chars, unrelated = [], [], [], []
        for k in keys:
            if field == 'passage':
                if dev[k]['link'] in seen_passages:
                    continue
                seen_passages.add(dev[k]['link'])
            for c in cols:
                uni.append(same_words(dev[k][c], lat[k][c]))
                tool.append(same_words_tool(dev[k][c], lat[k][c]))
                chars.append(char_sim(dev[k][c], lat[k][c]))
                other = keys[rng.randrange(len(keys))]
                unrelated.append(same_words_tool(dev[other][c], lat[k][c]))
        res[field] = {'words_unidecode': summarize(uni), 'words_rtool': summarize(tool), 'char_sim': summarize(chars),
                      'unrelated_words_rtool': summarize(unrelated)}
        s = res[field]
        print(f"{field:<9} same words (R-tool) mean {s['words_rtool']['mean']:.2f}, median {s['words_rtool']['median']:.2f}, "
              f"IQR {s['words_rtool']['q1']:.2f}-{s['words_rtool']['q3']:.2f}; >=0.8: {100 * s['words_rtool']['share_ge_0.8']:.0f}%, "
              f"<0.5: {100 * s['words_rtool']['share_lt_0.5']:.0f}%  | unidecode mean {s['words_unidecode']['mean']:.2f} "
              f"| char sim {s['char_sim']['mean']:.2f} | unrelated {s['unrelated_words_rtool']['mean']:.2f}")

    # the 61 questions in AKSHAR
    # AKSHAR's Belebele questions, matched to Belebele by their Devanagari question text
    our_q = {json.loads(l)['D']['question'] for l in open(ROOT / 'data' / 'collected' / 'eval_items.jsonl', encoding='utf-8')
             if json.loads(l)['source'] == 'belebele'}
    sub = [k for k in keys if dev[k]['question'] in our_q]
    res['akshar_subset'] = {'questions': len(sub),
                            'question_words_rtool': summarize([same_words_tool(dev[k]['question'], lat[k]['question']) for k in sub]),
                            'option_words_rtool': summarize([same_words_tool(dev[k][c], lat[k][c]) for k in sub
                                                             for c in FIELDS['option']])}
    a = res['akshar_subset']
    print(f"\nAKSHAR's {a['questions']} Belebele questions: question same words mean {a['question_words_rtool']['mean']:.2f} "
          f"(<0.5: {100 * a['question_words_rtool']['share_lt_0.5']:.0f}%), options mean {a['option_words_rtool']['mean']:.2f}")

    # NeCCo reference: released romanization against Devanagari (word for word)
    import prepare_annotation as pa
    necco = [it for it in pa.load_necco() if it['rstd']]
    nv = [same_words_tool(it['dev']['question'], it['rstd']['question']) for it in necco]
    res['necco_reference_question_words_rtool'] = summarize(nv)
    print(f"NeCCo reference (released romanization vs Devanagari), questions: mean {res['necco_reference_question_words_rtool']['mean']:.2f}, "
          f">=0.8: {100 * res['necco_reference_question_words_rtool']['share_ge_0.8']:.0f}%")

    # blind rating sheet: 30 random questions, order shuffled, no scores shown
    sample = rng.sample(keys, 30)
    Path(args.sheet).parent.mkdir(parents=True, exist_ok=True)
    with open(args.sheet, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['id', 'devanagari_question', 'rtool_transliteration', 'released_romanization', 'english_question',
                    'label (T = transliteration, E = light edit, D = different wording)', 'note'])
        for n, k in enumerate(sample, 1):
            w.writerow([n, dev[k]['question'], romanize(dev[k]['question']), lat[k]['question'],
                        eng.get(k, {}).get('question', ''), '', ''])
    with open(args.sheet.replace('.csv', '_key.json'), 'w', encoding='utf-8') as f:
        json.dump([{'id': n, 'link': k[0], 'question_number': k[1],
                    'words_rtool': round(same_words_tool(dev[k]['question'], lat[k]['question']), 3)}
                   for n, k in enumerate(sample, 1)], f, indent=1)
    Path(args.json).write_text(json.dumps(res, indent=1), encoding='utf-8')
    print(f'\nwrote {args.json}, rating sheet {args.sheet} (key with scores kept separately)')


if __name__ == '__main__':
    main()
