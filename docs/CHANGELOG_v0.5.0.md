# ChronoTrace v0.5.0

## Added
- Direct Chromium keyword_search_terms parsing
- Favicon database parsing and PNG export
- Top Sites parsing
- Web Data autofill parsing
- Saved-login metadata parser without password decryption
- Preferences summary
- Session-file hashing and inventory
- Expanded timeline
- Expanded GUI tabs
- Evidence Bundle generation
- SHA-256 manifest for generated bundle outputs

## Validation note
Chromium database schemas evolve. v0.5.0 uses schema inspection before selecting fields and should be validated against known test profiles before evidential use.
