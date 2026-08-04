# Limitations

## Current prototype limitations

- The repository ships with synthetic mock records, not real Estonian project data.
- Elering official workbook ingestion is implemented; KOTKAS still requires mock or manual inputs.
- EHR now has a validated public acquisition path, but it is still asynchronous and requires emailed exports rather than a direct synchronous bulk download.
- Municipality boundaries, cadastral polygons, and orthophoto overlays are not yet rendered in the UI.
- The map currently visualizes point locations only, not parcel or site polygons.
- Deduplication uses transparent rule-based fuzzy scoring, not a trained entity-resolution model.
- Backend export endpoints are global filters only; they do not yet export viewport-specific map state unless `bbox` is supplied.
- UI filter options come from backend metadata rather than a dedicated filter taxonomy table.
- Database loading currently truncates and reloads the raw and master tables instead of maintaining slowly changing history.
- The current mock-first UI can materially understate national park counts until real EHR exports are loaded.

## Practical implications

- This MVP is suitable for validating architecture, workflow, and UI behavior.
- It is not yet suitable for production-grade market intelligence or regulatory reporting unless real EHR exports and additional corroborating sources are loaded.
- Before using real data operationally, each connector should be reviewed against source terms, stability, and update cadence.
