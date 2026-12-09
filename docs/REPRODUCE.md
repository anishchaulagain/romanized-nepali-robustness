# Reproducing AKSHAR

Every number, table and figure in the paper comes from the steps below, run from the repository root. The paper's
appendices describe the same procedures in prose: transliteration rules (A), prompt and answer extraction (B),
sampling and exclusions (C), statistics (D), the typing interface and protocol (E), and model records (F).

Steps 1 and 3 run on the published data alone; step 2 is needed only to query the models again.

## 1. Typed data to evaluation items

```bash
python scripts/transliterate.py --check      # tests of both transliterators (R-tool and strict ISO 15919)
python scripts/check_responses.py data/collected/akshar_responses.csv
```

Writes `data/collected/eval_items.jsonl` (one record per question and writer, with D, R-iso, R-tool, R-std and
R-nat), `data/collected/eval_repeats.jsonl` (hidden repeats) and `flags.csv`. Exclusion rules are in
`data/README.md`. Writer codes are the platform's; `data/README.md` maps them to the paper's W1–W4.

## 2. Model answers (optional: the answers are published in `results/`)

API models (keys in `.env`; identifiers, endpoints and settings in `MODELS` and `PROVIDERS` in `scripts/run_eval.py`):

```bash
python scripts/run_eval.py --models ministral-8b gpt-oss-20b qwen3.8-27b gemma-4-26b-a4b gemini-3.1-flash-lite \
    nemotron-3-ultra gpt-6-luna
python scripts/rerun_keys.py --model nemotron-3-ultra --where-model-id-endswith :free   # one provider for Nemotron
python scripts/rerun_keys.py --model gemini-3.1-flash-lite --errors                    # re-ask API errors (each model)
```

Open-weight models on Kaggle (2x T4), scored by generation like the API models; letter probabilities are kept apart
for calibration:

```bash
python scripts/run_eval.py --export-prompts data/collected/prompts_all.jsonl
# on Kaggle, for microsoft/Phi-4-mini-instruct, Qwen/Qwen2.5-7B-Instruct and Qwen/Qwen3-8B:
python kaggle_generate_eval.py --model <hf-id> --prompts prompts_all.jsonl   # append to results/<model>.jsonl
python kaggle_logprob_eval.py  --model <hf-id> --prompts prompts_all.jsonl   # results_logprob/<model>.jsonl
```

`scripts/kaggle_remote.py` runs code on a Kaggle notebook from this machine; it reads the notebook's Jupyter URL from
`KAGGLE_COMPATIBLE_URL` (or `KAGGLE_GPU`) in a `.env` file. For each prompt the newest answer is used. Answer
extraction and the handling of invalid outputs: `parse_letter` in `scripts/run_eval.py`.

## 3. Statistics, audit and figures

```bash
python scripts/robust_stats.py            # all accuracies, intervals, tests and mixed models -> paper1/stats.json
python scripts/analyze_results.py         # calibration (from results_logprob/), no-answer rates, tokenizer cost
python scripts/belebele_verify_npi.py     # Belebele audit -> paper1/belebele_verify.json and a rating sheet
python scripts/verify_model_records.py    # model records (Table III, Appendix F) -> paper1/model_records.json
python scripts/make_figures.py            # figures from paper1/stats.json -> paper1/figures/
```

`robust_stats.py` needs several GB of free memory for the mixed model with question × model effects; the paper's
run used a Kaggle session. `--resume` keeps finished slow sections, and `--json` sets the output path.

The scripts that typeset the paper itself will be added after publication.

## Collection platform

`apps/romanized-data-collection/` contains the platform (FastAPI backend, React frontend); its README explains how to
run and deploy it. The writer instructions quoted in the paper's Appendix E are in
`frontend/src/pages/Writer.jsx`; assignment of questions to writers is in `backend/app/assign.py`.
