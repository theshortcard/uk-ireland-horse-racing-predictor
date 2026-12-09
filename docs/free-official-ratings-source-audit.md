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
- This is the strongest candidate for a GB supplement, subject to checking the export schema and permitted automated retrieval/reuse.

### Ireland — Irish Horseracing Regulatory Board (IHRB)

- Official handicap ratings landing page: https://www.ihrb.ie/handicap-ratings
- The page links separate full Flat Handicap Ratings and full National Hunt Handicap Ratings, plus weekly Flat and National Hunt rating amendments.
- The landing page confirms the official lists exist. The linked HRI-RAS pages were not readable through the research browser, so the actual file format, update cadence, and automated-use terms remain unverified.
- This is the strongest candidate for an Irish supplement, subject to checking file formats and terms.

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
6. Do not bypass access controls, scrape pages contrary to terms, or commit raw third-party files to the public repository.
7. Keep the existing 70% official-rating coverage gate unchanged until a properly sourced, timestamped supplement has been validated.
8. No odds are created by this work; EV remains disabled without verified pre-race prices.

## Next validation steps

- Obtain one BHA full-list export and inspect its columns, code distinctions, effective date, and terms.
- Inspect the IHRB full Flat and National Hunt files and weekly amendment files; establish formats and terms.
- Compare both official sources against a small, manually selected sample of runners from archived GB/IRE cards, recording exact matches, ambiguous names, code mismatches, and coverage gained.
- Only then implement a controlled import adapter and tests. Do not make extra provider API calls for this audit.
