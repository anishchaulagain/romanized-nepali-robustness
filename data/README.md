# AKSHAR data

## Files

| Path | Contents |
|---|---|
| `raw/necco/` | NeCCo source files: Devanagari questions and NeCCo's released romanization (MIT license) |
| `raw/belebele/npi_Deva.jsonl`, `npi_Latn.jsonl`, `eng_Latn.jsonl` | Belebele Nepali (Devanagari and romanized) and English (CC BY-SA 4.0) |
| `collected/akshar_responses.csv` | every typed box from the collection platform, anonymized (one row per writer and box) |
| `collected/eval_items.jsonl` | one record per (question, writer): D, R-iso, R-tool, R-std and R-nat versions and the answer |
| `collected/eval_repeats.jsonl` | the hidden repeats: questions a writer typed a second time |
| `collected/flags.csv` | quality flags raised on typed boxes (see "Exclusions") |
| `../results/<model>.jsonl` | every model answer; for each prompt key, the newest line is the one used |
| `../results_logprob/<model>.jsonl` | letter probabilities of the three locally run models (calibration only) |

`eval_items.jsonl` and `eval_repeats.jsonl` are built from `akshar_responses.csv` with
`python scripts/check_responses.py data/collected/akshar_responses.csv`.

## Writer codes

The collection platform and the paper number the writers differently. The data files use the platform codes:

| Paper | Platform code | Age band | Notes |
|---|---|---|---|
| W1 | W8 | 18–19 | first language Maithili, English-medium schooling |
| W2 | W4 | 20–29 | first language Nepali, English-medium schooling |
| W3 | W5 | 30–39 | first language Nepali, English-medium schooling |
| W4 | W7 | 50–59 | first language Nepali, Nepali-medium schooling |
| – | W1, W2 | – | early test accounts of the platform; excluded from every analysis |

All writers were adult volunteers, fluent in Nepali, and gave consent on the platform ("I agree that my anonymous
writing may be published in a research dataset.") before typing. They were not paid. Login names and profiles are
not released; writers appear only by code. The study was not reviewed by an institutional ethics board.

## Columns of `akshar_responses.csv`

`writer_code` (platform code, see above), `unit_order` (position in the writer's list), `unit_key`, `repeat_of`
(set for hidden repeats), `source` (`necco` or `belebele`), `category`, `item_id`, `field` (`passage`, `question`
or `A`–`D`), `devanagari`, `romanized` (the typed text), `r_std` (the released romanization, empty for NeCCo
festivals), `answer`, `note`, `edit_count`, `created_at`, `updated_at`, `unit_active_ms` (active typing time for the
unit), `unit_paste_blocked` (blocked paste attempts).

## Exclusions

A writer's version of a question is used only when the question, all four options and, for Belebele, the passage are
typed. A version is removed when a box contains Devanagari, or when a box of at least three Devanagari words has
fewer than 0.6 or more than 3 romanized words per Devanagari word (4 boxes). Typing-speed and paste flags were
reviewed but did not exclude data. A hidden repeat counts only when the writer's original version is complete.

## Licenses

- Code: MIT (see `../LICENSE`).
- Items derived from **Belebele** (Bandarkar et al., 2024), including their transliterations, released romanization
  and typed versions: **CC BY-SA 4.0**, as Belebele's share-alike license requires.
- Items derived from **NeCCo** (Shrestha et al., 2026), including their transliterations, released romanization and
  typed versions: **MIT**, NeCCo's license.
- Model answers in `results/` and `results_logprob/` are released with the code under MIT; the outputs of each
  provider's model are also subject to that provider's terms of use.
