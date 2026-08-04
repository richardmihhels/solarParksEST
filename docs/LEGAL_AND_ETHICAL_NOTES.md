# Legal And Ethical Notes

This MVP is designed around lawful public-access workflows only.

## Guardrails

- Do not bypass CAPTCHAs.
- Do not use authenticated scraping unless the source terms explicitly allow automated access for your account.
- Do not evade robots.txt, rate limits, or anti-bot controls.
- Do not infer private ownership or operational details from non-public sources.
- Do not treat synthetic mock data as factual project intelligence.

## Connector policy

If a source lacks a stable public API or clearly permitted bulk download:

1. Keep the connector in placeholder mode.
2. Use a manual public-export import process instead.
3. Document the exact public access path and file format.
4. Add rate limiting, attribution, and source-terms notes before enabling automation.

## Attribution and provenance

- Preserve source links for every merged record.
- Store raw source rows separately from normalized and merged records.
- Never silently overwrite source evidence.
- Surface confidence as a quality signal, not as proof of ground truth.

## Public-sector data handling

For Maa- ja Ruumiamet, Elering, KOTKAS, and EHR data:

- Prefer official APIs, open data portals, or explicit downloadable public exports.
- Review licence and reuse conditions before production deployment.
- Keep attribution in the UI and documentation where required.

Specific note for EHR:

- The public `avaandmed` API at `https://livekluster.ehr.ee/api/av/v1` is a valid public access path for report generation.
- The solar-specific workflow used in this repository relies on public classifier codes and public report endpoints only.
- The repository does not automate mailbox access; emailed exports must still be downloaded by a human and placed into the manual import directory.
