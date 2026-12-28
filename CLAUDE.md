# CLAUDE.md – SimpleCoverPlan

Home Assistant custom integration (`simple_cover_plan`) that controls covers with plans.
Replaces a Node-RED setup. State: integration 0.9.0 with panel, user testing on a real system.

## Motto: Simple

Features may be added. The solution may become more capable, never more complex.

1. Four building blocks, no fifth: **cover, group, plan, assignment**. New features are new plan types or fields.
2. Every setting has exactly one place.
3. Good defaults; fine tuning goes under "Advanced".
4. Every decision must be explainable in the Status tab.
5. A feature that needs a new concept is rejected or reshaped. Say so and propose an alternative.

## Working with the user

- Talk German. Code, comments, identifiers, docstrings and this file are English.
- UI texts always in both German and English (`frontend/i18n.js`, `translations/*.json`).
- Generic example names only (no names from the user's own configuration).
- Feedback comes as bullet lists per tab. First check each point against the motto, name the ones that change
  behaviour and ask before building those. Then build, test, deliver a ZIP.
- Say what was not verified (real browser, real devices, HA version).
- Keep the concept document (Claude Doc "SimpleCoverPlan – Konzept") in step with behaviour changes.

## Layout

```
custom_components/simple_cover_plan/
  engine/          pure logic, NO Home Assistant imports
    models, resolve, inheritance, plans, windows, preview, solar, daytype,
    drive, debounce, pause, holidays, compass, serialization, context
  controller.py    evaluation, driving, manual detection, position check (HA-free, uses host.Host)
  host_ha.py       HA implementation of Host
  coordinator.py   loop, listeners, storage, holidays, repair issues
  ws_api.py        WebSocket API (admin only): model get/save, settings get/save, status, effective,
                   preview, house/set, manual (drive/stop), panel_error, timeline, sun
  state.py         Settings (config entry options) and RuntimeState (persisted)
  settings_schema.py  validation of options
  frontend/        panel.js (one web component, no build step), model.js (pure helpers), i18n.js
tests/             engine, controller (FakeHost), ha (HA test instance), js (jsdom)
```

## Commands

```bash
# Python 3.13 test environment (system Python may be 3.12: use uv)
uv venv --python 3.13 /home/claude/venv
uv pip install --python /home/claude/venv/bin/python pytest-homeassistant-custom-component home-assistant-frontend ruff
/home/claude/venv/bin/python -m pytest -q -p no:logging
/home/claude/venv/bin/ruff check --select F,E9,B,UP --ignore E501,B905 .

# Panel tests (Node 22); install jsdom outside the repository
mkdir -p /home/claude/jstest && (cd /home/claude/jstest && npm init -y && npm install jsdom)
JSDOM_PATH=/home/claude/jstest/node_modules/jsdom timeout 150 node --test tests/js/panel.test.mjs
```

Before delivering: remove `__pycache__`, `.pytest_cache`, `node_modules`; build the ZIP; unzip it
elsewhere and run both test suites on that copy.

## Behaviour that must not change by accident

- A new target is remembered even when no movement is needed (see tests/controller/test_history.py).
- Timed covers (drive "time") have no position: `Controller.cover_info` returns the estimate,
  `on_timed_state` handles operation by hand. Never read `host.cover_info` for their position.
- `frontend/icon.png` is a copy of `brand/icon.png`.
- Positions as in HA: 0 closed, 100 open. End positions are driven even below the minimum delta.
- First sight of a cover never moves it (the decision is only remembered).
- Operation by hand sets `last_targets` to None (unless a protection plan wins), so protection and contact
  drive again. A protection plan that starts, and a door that opens, always drive.
- Every pause "until plan change" must be able to end (`Controller._bound_pauses`).
- Test mode (`state.test_until`) only switches off the pause by hand; protection lock stays.
- A `KEEP` decision (schedule end "no action") sets `last_targets[cover] = None`, so the next plan drives again.
- Schedule and sun protection are one slot per cover: most specific assignment wins (cover > group > house).
  Other plans are collected and sorted by priority.
- A limit applies to decisions of plans with lower priority than the limit.
- "Pause until plan change" ends when a different plan wins, not when a position changes.
- Driving from the panel always pauses until plan change (never replaces "Off"), sets
  `last_targets` to None and is locked while a protection plan yields any outcome (limits too). Stop is
  never locked. `resume` sets `last_targets` to None, so it returns to the plan position at once.
- Door/window contact (`Controller._apply_contact`) is applied after `resolve` and beats every plan, also
  protection. A running or delayed drive to an old target must be redirected or cancelled in `_drive`.
- Group "Off" = pause without end. Protection plans with `breaks_pause` (default) still apply.
- Manual moves are detected by the expected target, not by the HA context. Real covers overshoot and settle
  back (tests/controller/test_overshoot.py): a reversal within the tolerance of the target is not manual.
- Random times are seeded per plan and day; never use unseeded randomness in the engine.
- Protection: a failed sensor counts as met after 30 minutes. Sun release: a failed sensor counts as not met.
- School holiday API dates: use the date part only, no time zone conversion.

## Debugging

- Ask for the diagnostics download; `state.debug_log` has decisions with the full chain, cover state
  changes, drives, pauses and position checks. Add `Controller.trace` calls for new paths.

## Changing things

- **New model field:** `engine/models.py` → `engine/serialization.py` (keep old data loadable, migrate) →
  `frontend/model.js` (factory default) → `panel.js` → `i18n.js` (EN and DE) → `tests/js/dump_defaults.mjs`.
- **New setting:** `state.Settings` → `settings_schema.py` (defaults and schema) → panel Settings tab →
  `config_flow.py` only if it belongs in the HA options too. Removed keys must still load.
- **New release:** bump `const.VERSION`, `manifest.json` and the `?v=` URLs and `PANEL_VERSION` in `panel.js`
  together (a test checks this; browsers cache the modules).
- Panel: escape all user strings with `M.esc`; change model or settings, then `_changed(root)`.

## Traps already hit

- Node tests hang if a panel stays attached (refresh interval): detach in `after()`, always use `timeout`.
- HA WebSocket tests: call `hass_ws_client` **before** moving the clock with `freezer`, else `auth_invalid`.
- `DataUpdateCoordinator.async_request_refresh` is debounced: use `async_refresh` after user actions.
- Panel: take save payloads before the first `await`; ignore stale settings reloads (`_settingsRev`).
- Do not run long jobs in one shell call (300 s limit); write big files in several steps.

## Open

- Protection plans show sensor values but no "triggered: yes/no" line yet.
- Priorities use arrow buttons, no drag and drop.
- Timed covers and roof windows: not yet verified on a real device.
- Predefined public holidays (later version).
- Real devices: manual detection, random times, end "no action". Target HA 2026.12 (tests run on 2026.2.3).
- Marketplace catalog inclusion (needs a GitHub release; checks run in `.github/workflows`).
- HA 2026.12: the pytest harness does not run there yet; checked with a real instance only.

More: `docs/KONZEPT.md` (behaviour, German), `docs/TESTPLAN.md`, `CHANGELOG.md`.
