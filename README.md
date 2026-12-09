# AKSHAR: Script, Spelling and Wording in Romanized Nepali

AKSHAR tests how large language models answer questions in Romanized Nepali, and separates the causes of their
accuracy loss. Every question appears in up to five matched versions:

| Condition | What it is | What it changes |
|---|---|---|
| **D** | the Devanagari original | (reference) |
| **R-iso** | strict, lossless ISO 15919 transliteration of D | the script only |
| **R-tool** | R-iso reduced to everyday ASCII typing conventions | + typing convention |
| **R-std** | the romanization released with the source dataset (211 questions) | + released spelling and wording |
| **R-nat** | the same text typed by four fluent Nepali speakers | + personal spelling and word splitting |

The benchmark has 241 multiple-choice questions (180 from [NeCCo](https://aclanthology.org/2026.chipsal-1.15/),
61 from [Belebele](https://aclanthology.org/2024.acl-long.44/)) and 860 human-typed versions, answered by ten LLMs.
Main findings: the change of script alone costs about 9 points of accuracy on average (up to about 22 for single
models), typing conventions add less than 3 points on average, released romanizations make models look about 3
points better than a transliteration of the same items, and the same question typed by different writers is answered
differently in about one comparison in five.

The paper is under review; a citation will be added here.

## Repository layout

```
scripts/                     evaluation and analysis (see docs/REPRODUCE.md for the order)
  transliterate.py           the two transliterators: romanize() (R-tool) and iso15919() (R-iso), with tests
  check_responses.py         typed responses -> evaluation items (D, R-iso, R-tool, R-std, R-nat), quality flags
  run_eval.py                prompts, API calls, answer extraction (parse_letter) for the API models
  kaggle_generate_eval.py    open-weight models scored by generation (2x T4 on Kaggle)
  kaggle_logprob_eval.py     open-weight models scored by letter probabilities (used for calibration)
  kaggle_remote.py           run code on a Kaggle notebook through its Jupyter URL
  rerun_keys.py              re-ask chosen prompts (provider changes, API errors)
  robust_stats.py            all reported statistics -> stats.json
  analyze_results.py         calibration, no-answer rates, tokenizer cost
  belebele_verify_npi.py     audit: are Belebele's romanized questions transliterations?
  verify_model_records.py    model identifiers, endpoints, settings and dates from the stored answers
  make_figures.py            the paper's figures from stats.json
  prepare_annotation.py, export_seed.py   question sampling and the platform's seed file
  legacy/                    superseded pilot and analysis scripts, kept for the record
apps/romanized-data-collection/   Akshar, the web platform used to collect the typed versions (FastAPI + React)
data/
  raw/                       NeCCo and Belebele source files (their own licenses, see data/README.md)
  collected/                 anonymized typed responses and the evaluation items built from them
results/                     every model answer (one JSONL file per model; the newest answer per prompt is used)
results_logprob/             letter-probability answers of the three locally run models (calibration)
docs/REPRODUCE.md            step-by-step reproduction of every number, table and figure
```

## Quick start

```bash
pip install -r requirements.txt
python scripts/transliterate.py --check                    # transliterator tests
python scripts/robust_stats.py --json outputs/stats.json   # all statistics from the published answers
```

```python
import sys; sys.path.insert(0, 'scripts')
from transliterate import iso15919, romanize
iso15919('नेपालको राजधानी कुन हो?')   # 'nēpālakō rājadhānī kuna hō?'
romanize('नेपालको राजधानी कुन हो?')   # 'nepalko rajdhani kun ho?'
```

Running the models again needs API keys in a `.env` file (see `scripts/run_eval.py` for the variable names) and, for
the open-weight models, a Kaggle notebook with two T4 GPUs. Full instructions: [docs/REPRODUCE.md](docs/REPRODUCE.md).

## Data

See [data/README.md](data/README.md) for the files, the writer codes, how versions were excluded, and the licenses.
Writers appear only by code; no login names or personal information are included.

## License

Code: [MIT](LICENSE). Data keeps the license of its source: items derived from Belebele are released under
CC BY-SA 4.0 (as its share-alike license requires) and items derived from NeCCo under MIT. Details in
[data/README.md](data/README.md).
