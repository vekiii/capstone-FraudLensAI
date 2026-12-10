# Data workspace UI update

Date: 2026-12-10. Branch: `feature/csv-mlops-pipeline`.
Request: [original prompt](../../prompts/development/2026-12-10-csv-data-workspace-ui.md).

## Changes

- Reframed the Data page as a dataset review workspace with section shortcuts,
  explicit synthetic-data scope and more compact introductory layout.
- Added a keyboard accessible CSV file chooser/drop target, animated submission/
  worker progress indicator, status badge, saved-job disclosure and retry/error
  treatment.
- Replaced the plain quality count line with accepted/rejected/duplicate/source
  cards, digest cue and correction reason chips. Rejected rows are highlighted
  in a bounded, keyboard-scrollable preview with sticky headings and explicit
  outcome labels; pagination remains available.
- Added UTC-date and event/record search over the currently loaded prepared
  records, an accessible daily count chart and a bounded scrollable feature
  table. The view explicitly says that search and chart cover the current page;
  users can page through the dataset. Page loading is announced accessibly.
- Added responsive styling for narrow screens and retained the existing dark
  palette/reduced-motion behavior. No dependencies, API contract, backend or
  persistence changes.

## Verification and limits

The production frontend build (which runs TypeScript typecheck and Vite build)
passed on Node 24.21.0/npm 11.19.0:
`npm.cmd --prefix web run build`. Existing advisory: the shared Three.js bundle
is above Vite's 500 kB warning threshold. No automated tests were added or run
for this UI request. Browser visual review at desktop/mobile sizes and assistive
technology review remain pending.

No real dataset was uploaded. The chart and filters operate on the prepared
records page already returned by the API (at most 500 rows), not all matching
records across undisplayed pages. No model/calibration, auth or API behavior is
changed.
