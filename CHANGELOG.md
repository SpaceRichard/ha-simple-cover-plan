# Changelog

Package labels are the delivery rounds; the integration version is in `manifest.json`.

## 0.8.0
- Door/window contact per cover (lockout protection), stronger than every plan.
- Protection plans: choose what happens when a sensor fails; repair notice for every failed sensor or contact.
- Status: sun card with selectable groups and covers, preview of today and tomorrow.
- Manual controls with the usual up, stop and down icons; title “SimpleCoverPlan” as in the logo.
- Fix: a delayed or running drive is now redirected or cancelled when the target changes back.

## 0.7.2
- Drive by hand from the panel: per cover and group in the status, and at the end of the Covers tab; stop
  included. Pauses until the next plan change; locked while a protection plan is active.
- “Resume” now returns to the plan position at once (also after a move with a wall button and via the service).
- Panel errors are written to the debug log; loading is retried automatically, with a “Reload” button.
- Help: control by position or by time.

## 0.7.1
- Help: sketches showing how to measure a window and a roof window.

## 0.7.0
- Covers without position feedback: control by travel time (position estimated).
- Roof windows: sill height, window length and pitch for sun protection.
- Staged opening for schedules and special plans.
- Panel: logo in the header, one summary line per day type, foldable groups in the status, “Please choose” in add fields, corrected texts.

## 3i (0.6.1)
- README in German and English with logo and manual installation (Marketplace later).
- Brand images, MIT license, minimum Home Assistant 2026.11.0. No code change.

## 3h (0.6.1)
- Fix: covers that overshoot the target and settle back (for example 4 % then 5 %) were reported as moved by hand and paused.

## 3g (0.6.0)
- A schedule's "Until" can be "No action": the cover stays until opened by hand; lower priority plans do not move it until the next start.
- Removed the house setting "keep position" (old values are ignored).
- Debug log (last 1000 lines) in the diagnostics download and in the HA log at debug level.

## 3f (0.5.0)
- Fix: a cover that was already at the target did not get the target remembered and was not moved back later (it stayed closed in the morning).
- A schedule without a row for a day type uses the next applicable one: special day, public holiday, school holidays, away, weekend, workday.
- Status: what comes next, and the last 10 events per cover.
- Panel: plans grouped by type, explanations behind an info icon, "not earlier/later than" only for sun events, priorities prefilled, the first plan stays ahead on a tie.

## 3e (0.4.0)
- Added CLAUDE.md, docs/KONZEPT.md, docs/TESTPLAN.md, this changelog. No change in behaviour.

## 3d / 3c (0.4.0)
- Max 2/3 columns, spelled-out orientation, sorting, icons, duplicate plan, position steps.
- If/then plan layout with next run; unified conditions (old plans are migrated).
- Sun protection fixed or computed with minimum; random times; default action open/keep.
- Group pause/off, house switch in the panel, holiday table.
- Removed: workday sensor, calendar holiday source.

## 3b (0.3.0)
- First panel feedback: settings and help tabs, weekend/holiday dates, AND/OR for sun protection.

## 3 (0.3.0)
- Configuration panel.

## 2 (0.2.0)
- Home Assistant integration: config flow, entities, services, WebSocket API.

## 1
- Engine with tests.
