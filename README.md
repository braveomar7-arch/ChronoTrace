# ChronoTrace v0.5.1 — Complete Chromium Browser Examiner

ChronoTrace is a lightweight Windows-focused open-source forensic examiner for Chromium browser artefacts.

## New in v0.5.1

ChronoTrace now examines a much broader browser-history ecosystem while remaining transparent and read-only in its approach.

### Parsed artefacts

- Visit history
- Visit metadata and typed counts
- Downloads
- Search terms
  - Chromium `keyword_search_terms`
  - URL query-parameter inference
- Bookmarks
- Cookie metadata
- Favicons
  - page URL mapping
  - favicon URL
  - dimensions
  - update/request timestamps
  - optional PNG extraction in Evidence Bundle
- Top Sites
- Web Data autofill history
- Saved-login metadata
  - origin URL
  - username field
  - use count / timestamps where present
  - **password values are never decrypted or exported**
- Browser Preferences summary
- Extensions
- Session-file inventory with SHA-256
- Unified activity timeline
- Evidence manifest

### Evidence Bundle

The new **Export Evidence Bundle** option creates:

- `chronotrace_report.html`
- `chronotrace_results.json`
- CSV files for parsed artefacts
- extracted favicon PNGs
- favicon index
- `bundle_sha256.json` containing hashes of generated outputs

## Important scope statement

No forensic tool can truthfully claim to parse *every* Chromium artefact across every browser/version. Chromium schemas evolve. ChronoTrace therefore uses schema-aware queries, exposes unsupported artefacts clearly, and avoids fabricating interpretations.

Session files are inventoried and hashed in v0.5.0, but Chrome SNSS session reconstruction is not yet semantically parsed.

Deep LevelDB / IndexedDB decoding and cache-body reconstruction remain future modules.

## Forensic workflow

For formal examination, prefer a verified working copy or mounted forensic image over a live profile. ChronoTrace hashes supported source files and parses temporary copies.

## Evidence-source options

- Scan This Computer (user initiated)
- Add / Upload Folder
- Add / Upload Files
- Drag & Drop

No computer scan runs automatically at startup.

## Licence

MIT License.

See `FORENSIC_DISCLAIMER.md` and `docs/FORENSIC_VALIDATION.md`.


## v0.5.1 Search & Download correction

- Search Terms has a dedicated GUI tab and report/CSV output.
- Search terms are recovered from Chromium `keyword_search_terms` and common search URL query parameters.
- Downloads has a dedicated GUI tab and report/CSV output.
- Download URL chains are recovered from `downloads_url_chains` where present.
- Download view now includes start/end time, target path, source domain/URL, byte counts, state and MIME type.
