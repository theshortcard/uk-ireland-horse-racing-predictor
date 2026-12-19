# Official ratings: offline staging only

The project contains a conservative matcher in `src/official_ratings.py` and a CSV staging utility in `src/import_official_ratings.py`.

## Permission gate

The importer does not download or scrape BHA/IHRB pages. Before using a file, confirm that its source permits downloading, local storage, and use in a personal predictive model. A public ratings page is not, by itself, a reuse licence. Keep any written permission and source terms with your private project records. Do not commit source data files to GitHub.

The BHA explains that handicap ratings are updated weekly and that horses in maidens/novices or with insufficient qualifying performance may legitimately have no handicap rating. A missing rating must remain missing; do not invent one or treat an unrelated performance figure as a handicap mark.

## Input CSV format

Create a CSV with these exact columns:

```csv
horse_name,region,rating_code,rating,effective_date
Misty Mountain,GB,HURDLE,118,2026-12-01
```

- `region`: `GB` or `IRE`
- `rating_code`: `FLAT`, `AW`, `CHASE`, or `HURDLE`
- `rating`: finite, non-negative numeric value
- `effective_date`: ISO date (`YYYY-MM-DD`)

Run locally:

```bash
python -m src.import_official_ratings \
  --input path/to/permission-cleared-ratings.csv \
  --output data/external/official_ratings_normalized.json \
  --source "exact provider/file name" \
  --retrieved-at "2026-12-19T12:00:00Z"
```

The retrieval timestamp must be timezone-aware and represent when the file was actually obtained. The output is a normalized staging file; it is not wired into live predictions. The existing matcher then enforces exact horse/region/rating-code matching, effective-date rules, point-in-time availability and ambiguity rejection.

## Safety boundaries

- No network requests are made by this utility.
- No rating is inferred or substituted.
- No fuzzy horse-name matching is performed.
- Future-effective or post-prediction records are blocked by the matcher.
- Do not use current ratings to backfill historical predictions unless an archived snapshot proves that rating was available at the original prediction time.
- Keep raw provider files outside Git unless the provider expressly permits redistribution.
- Passing validation confirms structure only, not accuracy, permission, completeness or model suitability.
