# SimpleCoverPlan

Control covers in Home Assistant with plans. Motto: **simple**. Features may be added, but the solution may only become more capable, never more complex.

Status: **phase 3 (panel), second feedback round included**. The engine, the controller, the Home Assistant integration and the configuration panel are in place and tested. The panel has been tested in a simulated browser (jsdom), **not yet in a real Home Assistant frontend**.

## Layout

```
custom_components/simple_cover_plan/
  engine/            pure logic, no Home Assistant imports
    models.py        cover, group, plans (schedule, sun, special, protection), assignment
    resolve.py       resolution by priority, pause, limits, explanation chain
    inheritance.py   house -> group -> cover
    plans.py, windows.py, solar.py, daytype.py, drive.py, debounce.py, pause.py, holidays.py
    serialization.py model <-> JSON-compatible dict
  controller.py      evaluation, driving with gaps, manual-move detection, position check (host-independent)
  host.py / host_ha.py   interface to the environment / Home Assistant implementation
  state.py           settings and persisted runtime state
  coordinator.py     update loop, listeners, storage, holidays, repair issues
  config_flow.py     one instance; options: general, holidays, presence
  sensor.py, switch.py, binary_sensor.py, entity.py
  services.py        pause, resume, refresh_holidays, set_special_day
  ws_api.py          model/get, model/save, status (admin only)
  panel.py           registers the sidebar panel
  frontend/          the panel: panel.js (web component), model.js (pure helpers), i18n.js (en, de)
                     tabs: Status, Covers, Groups, Plans, Priorities, Settings, Help
  diagnostics.py, translations/ (en, de), manifest.json
hacs.json
tests/               128 Python tests (engine, controller with a fake host, integration in a HA test instance)
                     and 45 JavaScript tests for the panel (tests/js)
```

## Tests

```
uv venv --python 3.13 venv
uv pip install --python venv/bin/python pytest-homeassistant-custom-component
venv/bin/python -m pytest
```

JavaScript tests for the panel (Node.js 22 and jsdom):

```
npm install jsdom
JSDOM_PATH=node_modules/jsdom node --test tests/js/panel.test.mjs
```

Python tests need `home-assistant-frontend` as well (the integration depends on `frontend`). Tested against Home Assistant 2026.2.3 (the version pinned by the test plugin).

## WebSocket API (used by the panel)

| Command | Purpose |
|---|---|
| `simple_cover_plan/model/get` | return the model as JSON |
| `simple_cover_plan/model/save` | validate and replace the whole model |
| `simple_cover_plan/status` | day type and decisions with the explanation chain per cover |
| `simple_cover_plan/effective` | plans in effect for one cover, with their origin and conflicts |
| `simple_cover_plan/preview` | when each schedule or special plan acts on a day, plus that day's sun events |
| `simple_cover_plan/house/set` | turn the automation of the whole house on or off |
| `simple_cover_plan/settings/get`, `.../settings/save` | integration options (presence, weekend days, holidays, pause, check); applied live, no reload |

## Behaviour worth knowing

- **First sight never moves a cover.** On the first evaluation of a cover the current decision is adopted as the known target. Driving starts with the next change.
- **End positions always win:** 0 % and 100 % are driven even when the deviation is below the minimum delta.
- **Pause until plan change** ends when a different plan wins than at the start of the pause.
- **Unavailable covers are skipped** and retried on the next evaluation.
- **School holidays** are optional (from the school holidays API), refreshed weekly or by service.
- **Conditions** (sun protection and protection plans): sensor, operator (= != < <= > >=) and value, combined with AND or OR. Older models are converted automatically.
- **Sun protection** drives to a computed or a fixed position and never below the plan's or the cover's minimum.
- **Random times** are chosen once per day and plan, so they do not jump between evaluations.
- **No action at the end:** a schedule's "Until" can leave the cover as it is (for example to sleep in).
- **Debug log:** last 1000 lines in the diagnostics download.
- **Day types are defined in the Settings tab:** weekend days, public holidays and special days by date (once or every year) and the school holidays source. Weekdays that are not weekend days are workdays.

## Not done yet

Command drive for covers without position (for example roof windows), manual-move detection verified on real devices, the panel in a real browser, hassfest run, drag and drop for priorities (the panel uses up/down buttons).
