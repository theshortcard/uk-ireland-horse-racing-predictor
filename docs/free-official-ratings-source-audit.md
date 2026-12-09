# Free official ratings source audit

Checked: 2026-12-09

## Objective

Investigate legitimate, zero-subscription sources that could supplement missing official ratings for UK and Irish racecard runners. This is a source audit only; no scraping, automated downloads, or model changes are enabled by this document.

## Source findings

### Great Britain — British Horseracing Authority (BHA)

- Official ratings database: https://www.britishhorseracing.com/regulation/official-ratings/ratings-database/
- The BHA says its published handicap ratings cover horses running in Britain and are updated weekly on Tuesday morning.
- The page provides free Excel exports for the full ratings list, weekly rating changes, and latest performance figures.
- The database distinguishes Flat, AWT, Chase, and Hurdle ratings.
- BHA FAQ says the weekly ratings update reflects performances from the previous Sunday to Saturday.
- The full-list export is exposed by the page through a signed download endpoint under `api09.horseracing.software/bha/v1/ratings/csv/ratings`; the page generates an expiring signature. This is not yet a stable, verified automation interface, and the actual spreadsheet/CSV schema has not been inspected.
- BHA website terms say pages are free to access and permit downloading extracts for personal use, but reserve intellectual property rights, prohibit modifying downloaded material, and prohibit automated extraction for commercial purposes. Those terms do not clearly grant permission for this project to automate, transform, retain, or redistribute the ratings data. Obtain clarification/permission before building a recurring automated import or modifying/repackaging the data.
- This is the strongest candidate for a GB supplement, but the data-use and automation position must be resolved first.

### Ireland — Irish Horseracing Regulatory Board (IHRB)

- Official handicap ratings landing page: https://www.ihrb.ie/handicap-ratings
- The page links separate full Flat Handicap Ratings and full National Hunt Handicap Ratings, plus weekly Flat and National Hunt rating amendments.
- The links resolve to https://www.hri-ras.ie/full-flat-ratings and https://www.hri-ras.ie/full-nh-ratings. The research browser could not retrieve either linked page, so the actual file format, update cadence, and automated-use terms remain unverified.
- The IHRB page displays a general copyright reservation. No explicit data-reuse licence for these rating files has been verified.
- This is the strongest candidate for an Irish supplement, subject to obtaining the files/terms and confirming permitted use.

### Optional independent ratings — Horse Racing Form

- Ratings page: https://www.horseracingform.co.uk/ratings
- The provider describes free downloads covering UK and Ireland, Flat, All-Weather, and National Hunt.
- These are provider-generated form ratings, not official BHA/IHRB handicap ratings. They must never be written into the `official_rating` field or used as if they were official marks.
- Could be evaluated as a separate experimental feature only after checking data provenance, reuse terms, historical availability, and out-of-sample performance.

## Integration safeguards

1. Keep provider-supplied `ofr` as the first source where present.
2. Store external values separately with explicit source, rating code (Flat/AW/Chase/Hurdle), effective date, retrieval timestamp, and original horse name.
3. Never collapse Flat, AW, Chase, and Hurdle marks into one undifferentiated official rating.
4. Match conservatively. A name-only fuzzy match is not enough to overwrite or populate an official mark; require a unique normalized horse match and suitable code/region context. Preserve ambiguous and missing values as blank.
5. Do not use a rating published after the target race date in historical backtests. Prevent future-data leakage by using the rating snapshot effective at the time of the prediction.
6. Do not bypass access controls, automate downloads, transform, or redistribute third-party data until the relevant rights holder confirms the permitted use. Do not commit raw third-party files to the public repository.
7. Keep the existing 70% official-rating coverage gate unchanged until a properly sourced, timestamped supplement has been validated.
8. No odds are created by this work; EV remains disabled without verified pre-race prices.

## Next validation steps

- Ask BHA whether personal, non-commercial, private use permits a scheduled download and transformation of the full ratings export for a private predictor, and whether retention of timestamped snapshots is permitted.
- Ask IHRB/HRI-RAS for the full Flat and National Hunt file formats, update cadence, and permission for private automated retrieval, parsing, and retention.
- Once permission and files are available, inspect columns, code distinctions, effective dates, and terms.
- Compare both official sources against a small, manually selected sample of runners from archived GB/IRE cards, recording exact matches, ambiguous names, code mismatches, and coverage gained.
- Only then implement a controlled import adapter and tests. Do not make extra provider API calls for this audit.
