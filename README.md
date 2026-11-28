# UK & Ireland Horse Racing Predictor

A zero-monthly-data-budget project for UK and Irish horse racing, designed to produce race-level win probabilities, ranked runners, and transparent value/expected-value (EV) assessments.

## Current status

The first working baseline is in the repository:
- CSV racecard import and data-quality validation
- Explainable rating-led win probability estimates
- Experimental model fair odds; market fair probabilities, model-vs-market edge and raw EV are displayed only when the full field has valid prices and the price-provenance audit passes
- Markdown race report and historical backtest
- Blank CSV templates with source and timestamp fields
- Automated pytest checks and GitHub Actions workflow

**Important:** this is an experimental baseline, not a trained or proven profitable model. The sample racecard and sample historical file contain fictional runners solely to test the software. They are not live racing data.

## Run it

Requires Python 3.10 or newer.

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m src.run --input data/sample_racecard.csv --output reports/daily_report.md
python -m src.backtest --input data/sample_historical.csv --output reports/backtest.md
python -m src.provenance --input path/to/your_racecard.csv
python -m src.manifest --input data/source_manifest.json
```

The daily report is created at `reports/daily_report.md`, and the fictional historical example produces `reports/backtest.md`. The daily report independently audits provenance and suppresses market fair probabilities, model-vs-market edges and raw EV unless source names, retrieval timestamps, odds sources and timezone-aware pre-off price-capture timestamps pass. The command exits non-zero when provenance is blocked. Run `src.provenance` separately to inspect source fields, timestamp offsets, result verification and whether odds were captured before the scheduled off. Copy `data/source_manifest.template.json` to `data/source_manifest.json`, fill in the exact source and licence details, and run `src.manifest` to validate the metadata and verify the dataset SHA-256 checksum.

## Historical archive status: rights not cleared

The Kaggle community archive is currently **blocked from model use** pending
evidence of upstream redistribution permission. Its bundled README points to a
Sporting Life scraper, while Sporting Life's published terms prohibit data
capture/scraping and copying or storing its data without explicit permission.
The Kaggle CDLA-Sharing-1.0 label alone does not establish that the uploader had
authority to license the upstream data. The archive importer and audits are
diagnostic only; do not train, backtest, publish derived data, or make betting
performance claims from this archive unless the rights issue is resolved.
Details: [Kaggle archive provenance and rights review](docs/KAGGLE_DATASET_SETUP.md).

## Use your own data

Start with:
- `data/racecard_template.csv` for pre-race predictions.
- `data/historical_template.csv` for historical results and evaluation.

For an unfamiliar historical CSV, inspect its structure before mapping or importing it:

```bash
python -m src.inspect_dataset --input path/to/source.csv --output reports/dataset_inspection.md
```

This read-only utility streams the file and reports row/column counts, missing values, sample values, and likely date/country/horse/odds/result columns. It does not certify the source, licence, field meanings, or pre-race availability. Review those manually before building an import mapping.

An optional conservative importer can stage the inspected Kaggle archive's recognised GB/IRE course records into a separate CSV.

The staging workflow also runs a diagnostic integrity audit (`python -m src.validate_staged_results --input path/to/staging.csv`). A separate preparation utility (`python -m src.prepare_historical_data --input path/to/staging.csv --prepared path/to/research-only.csv --quarantine path/to/quarantine.csv`) now separates rows with usable finishing outcomes and sound race identity/time from rows requiring review. It preserves all source columns, writes an explicit `research_win_outcome` only for accepted research-only rows, and keeps questionable rows in a separate quarantine file with reasons. Withdrawn/non-runner and void-coded rows are quarantined rather than labelled as losses. The output remains UNVERIFIED and research-only: it is not approved for model training, backtesting, or ROI, and source SP is never converted into odds. It reports duplicate runners, race-group sizes, malformed dates/times, missing or invalid age/ratings, and finish-position anomalies. It does not alter the CSV or verify the archive's provenance/results. It excludes unknown/overseas courses, keeps source SP in a separate field, leaves decimal odds blank, and marks all results UNVERIFIED. It is not approved backtest input until provenance and results are independently checked. See [the Kaggle staging guide](docs/KAGGLE_DATASET_SETUP.md).\n\nAn optional results snapshot utility can save yesterday's settled results from APIHorseRacing.com. It stores the raw JSON and a SHA-256/retrieval-time sidecar under `data/external/`, which is excluded from Git. It does not map records into the predictor or provide pre-race prices.

Set `AHR_API_KEY` in your local environment (never paste the key into ChatGPT or commit it), then run:

```bash
python -m src.fetch_results_api --output-dir data/external/apihorseracing
```

This optional service requires a free account. Its free key only reaches yesterday's results, with no historical archive or starting prices; see [data-source limitations](docs/DATA_SOURCES.md). A raw response must be reviewed before we can map or import it.

Required racecard columns: `race_id,date,course,country,off_time,horse,horse_age,official_rating,odds_decimal`. Country must be `GB` or `IRE`. Leave `odds_decimal` blank if no verified price is available.

For a racecard, run:

```bash
python -m src.run --input path/to/your_racecard.csv --output reports/daily_report.md
```

For historical evaluation, include `finish_position` and use only features and prices captured before the off:

```bash
python -m src.backtest --input path/to/historical.csv --output reports/backtest.md --test-fraction 0.2
```

See [the CSV data guide](docs/CSV_DATA_GUIDE.md) for field definitions, source/timestamp recording, and rules for historical data. The backtest supports dead heats (split-stake settlement), excludes withdrawn runners, and skips void, abandoned and incomplete races. It compares the model with a simple official-rating-only ranking (only where every runner has a supplied rating) and normalized market-implied probabilities (only where every active runner has a valid price). For each available approach it reports appropriate win-rate, Brier/log-loss and calibration comparisons, plus ROI where valid prices exist. It also reports a chronological holdout on the newest dates when enough historical dates are available. The holdout evaluates the fixed baseline; it does not train a model. See the [CSV data guide](docs/CSV_DATA_GUIDE.md) for result-status fields and limitations.

## Integrity rules

- Never invent racecards, runners, non-runners, results, odds, or prices.
- Clearly label missing, stale, estimated, or unverified information.
- EV is a raw estimate and does not remove bookmaker margin. Market fair probabilities require valid prices for every runner and a passing price-provenance audit; otherwise edge and EV are suppressed.
- Do not treat positive EV as a betting recommendation until the model is calibrated and tested out of sample.
- Keep historical evaluation separate from live predictions to prevent data leakage.
- Use only data whose terms permit the intended collection, storage, and model-development use.

## Zero-cost data policy

No paid API or monthly subscription is assumed. User-supplied CSV files are supported now. Automated UK and Irish data feeds will only be added after checking availability, licensing, terms, reliability, and permitted access. See [Data sources](docs/DATA_SOURCES.md) and the [Kaggle archive setup guide](docs/KAGGLE_DATASET_SETUP.md) for the optional historical dataset inspection workflow.

## Roadmap

See [development roadmap](docs/ROADMAP.md) for the remaining work: permitted free data sources, historical results, settlement handling, leakage-safe backtesting, improved features, and daily automation.


### The Racing API free racecard connection

The repository includes a guarded, manual-only connector for The Racing API's free `/v1/racecards/free` endpoint. It uses HTTP Basic Authentication from the GitHub Actions secrets `RACING_API_USERNAME` and `RACING_API_PASSWORD`, requests GB and IRE regions, and fetches only one selected day (today or tomorrow) per run. The free endpoint is basic racecard data and does not supply runner odds; it must not be used for market edge or EV calculations.

To test it, open **Actions → The Racing API free racecard test → Run workflow**, choose today or tomorrow, and run. The workflow uploads the raw JSON snapshot and a credential-free metadata file as a private workflow artifact with a one-day retention period. The snapshot is ignored by Git and is not imported into the model. Inspect the artifact before any mapping is written. The endpoint is limited to one request per second on the Free plan; run only one workflow at a time. Long-term retention or historical model-training use remains subject to written confirmation from the provider.


### Convert a free-tier snapshot into a one-day prediction card

A conservative adapter is available at `src/import_theracingapi_racecards.py`. It reads the raw JSON snapshot and its matching credential-free metadata sidecar, includes only declared GB/IRE races, excludes runner numbers marked `NR`/`N/R` and reserve numbers beginning with `R`, converts the timezone-aware `off_dt` into UK local race time, and leaves every odds field blank.

Example:

```bash
python -m src.import_theracingapi_racecards \
  --snapshot data/external/theracingapi/racecards_tomorrow_YYYYMMDDTHHMMSSZ.json \
  --metadata data/external/theracingapi/racecards_tomorrow_YYYYMMDDTHHMMSSZ.meta.json \
  --output reports/free_racecard.csv

python -m src.run --input reports/free_racecard.csv --output reports/free_racecard_predictions.md --allow-validation-warnings
```

Replace the timestamped filenames with the matching files from the same fetch. The adapter refuses ambiguous race times or missing/naive retrieval timestamps. With no bookmaker odds, the report can show experimental model rankings/fair odds only; market probabilities, edge and EV remain unavailable. Missing official ratings are reported as a coverage percentage and labelled per runner; the model uses an explicitly disclosed neutral fallback of 80 only to keep the experimental ranking calculable. Race coverage labels describe data completeness, not calibrated confidence. The current baseline is not trained or calibrated. The workflow already generates the predictor CSV and Markdown report automatically. The `--allow-validation-warnings` flag allows a report to finish while preserving data-quality warnings; it does not bypass the separate price-provenance gate.

**Rights and retention caution:** coverage validation is complete for the sampled dates, but provider permission for long-term retention and historical training use still needs written confirmation. Do not build a permanent archive or train on retained snapshots until that is clarified. Keep raw snapshots out of Git.
