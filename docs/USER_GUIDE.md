# ChronoTrace User Guide

## 1. Start the application
Run `run_chronotrace.bat`.

## 2. Select an evidence source
Use **Browse** and select either:
- a Chromium `User Data` folder; or
- a specific browser profile such as `Default`.

## 3. Discover profiles
Click **Discover Profiles**.

ChronoTrace searches for common Chromium profile markers including:
- History
- Bookmarks
- Cookies
- Preferences
- Web Data

## 4. Examine
Select the profile and click **Examine**.

ChronoTrace copies supported source artefacts to a temporary working directory before parsing.

## 5. Review tabs
Available tabs include:
- Overview
- Timeline
- History
- Downloads
- Searches
- Bookmarks
- Cookies
- Extensions
- Manifest

## 6. Search evidence
Use **Search evidence** to search the unified timeline for domains, filenames, extracted search terms, titles and other keywords.

- Enter several words to match **any** term.
- Tick **Match all terms** to require every term.
- Put a phrase in double quotes to keep it together.
- The **Searches** tab separately shows search terms extracted from Chromium's `keyword_search_terms` table and search terms inferred from URL query parameters.

## 7. Export
You can export:
- **Full HTML forensic report** — detailed report with UTC analysis/report timestamps, evidence hashes, extracted search terms, full timeline and artefact tables;
- CSV files;
- JSON.

If an examiner search is active when the full report is exported, the report records the search query, match mode and matching timeline records.

## 8. Evidential caution
A browser artefact does not automatically prove:
- who physically used the device;
- why a URL was accessed;
- that the user intentionally visited a page;
- that a downloaded file was opened.

Interpret ChronoTrace results alongside the wider evidential context.

## Current limitations
This version does not provide:
- password decryption;
- deleted SQLite record recovery;
- deep LevelDB / IndexedDB parsing;
- cache-body reconstruction;
- native forensic disk-image mounting.


## Auto Locate and Evidence Inventory

On startup, ChronoTrace automatically searches common Chromium browser locations belonging to the current Windows user.

You can manually run the same discovery by clicking **Auto Locate Browsers**.

The **Evidence Inventory** displays browser roots, profiles, and relevant artefacts. Select a profile or artefact, then click **Examine Selected**. Double-clicking an item also starts examination.

Use **Add Evidence Folder** for:
- copied browser profiles;
- mounted forensic images;
- evidence working directories;
- another user's copied `User Data` folder.

Use **Add Evidence File** to add a specific artefact such as `History`, `Bookmarks`, or `Cookies`.

ChronoTrace does not recursively scan an entire drive by default. This is intentional: broad drive scanning can be slow, can encounter access-control problems, and may unnecessarily touch unrelated data. The examiner explicitly chooses additional evidence roots.


## Timestamp handling in v0.3.0
Chromium/WebKit timestamps are converted from microseconds since 1601-01-01 UTC to ISO-8601 UTC (`Z`). The report also records:
- analysis start UTC;
- analysis completion UTC;
- evidence acquisition/hash time UTC for each copied source file;
- report generation UTC.

Search-term timestamps from `keyword_search_terms` use the associated URL's `last_visit_time` when available because the search-term table itself does not always carry an independent event timestamp. This provenance is reflected by the extraction-method/source fields.

## v0.4.0 — Choosing how evidence enters ChronoTrace

ChronoTrace does **not** scan the computer automatically when it starts. The examiner chooses one of the following intake methods:

1. **Scan This Computer (Auto Detect)…** — asks for confirmation, then checks common Chromium browser data locations belonging to the currently signed-in Windows user.
2. **Add / Upload Folder…** — select a browser profile, User Data directory, copied evidence folder, mounted evidence directory, or another folder for inventory.
3. **Add / Upload Files…** — select one or many individual evidence files at the same time.
4. **Drag & drop** — drag files, folders, or a mixture of both onto the Evidence Inventory or drag-and-drop zone. Drag-and-drop requires the included `tkinterdnd2` dependency.

Auto Detect is therefore opt-in: no local browser discovery begins until the examiner explicitly requests and confirms it.
