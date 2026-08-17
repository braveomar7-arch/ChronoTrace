# ChronoTrace v0.3.0 changes

## Search-term extraction
- Reads Chromium `History.keyword_search_terms` where present.
- Preserves `term` and `normalized_term`.
- Associates each search term with its URL/domain and the URL's `last_visit_time` when available.
- Continues URL-query extraction (`q`, `query`, `p`, `text`, `search_query`) and labels its provenance separately.

## Examiner evidence search
- The former timeline filter is now **Search evidence**.
- Multiple terms are supported.
- Quoted phrases are preserved.
- **Match all terms** provides AND-style filtering; otherwise matching is ANY/OR.

## Full forensic report
- **Export Full Report** creates detailed HTML with:
  - source and ChronoTrace version;
  - analysis start/completion UTC timestamps;
  - report generation UTC timestamp;
  - evidence manifest with SHA-256, size and acquisition UTC;
  - extracted search terms;
  - complete unified timeline;
  - history, downloads, bookmarks, cookie metadata and extensions;
  - examiner search query/results when a query is active;
  - parser/inventory notes and evidential caution.
