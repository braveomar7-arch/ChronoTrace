# Forensic Validation Notes

ChronoTrace is intended as an examination aid, not an automated source of conclusions.

Recommended validation workflow:

1. Work from a forensic image, mounted image, or verified working copy.
2. Record the evidence source and acquisition method.
3. Preserve original evidence hashes where available.
4. Compare important findings with an independent tool or manual SQLite query.
5. Record browser version and profile path.
6. Record relevant system/time-zone context.
7. Document any conversion from UTC into local time.
8. Preserve ChronoTrace export files and their hashes in the case record.

Before courtroom or formal evidential use, organisations should validate ChronoTrace against known test datasets and document that validation process.
