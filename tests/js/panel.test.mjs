// Panel tests: run with `node --test tests/js` (needs `npm install jsdom`).
import test, { after } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { JSDOM } = require(process.env.JSDOM_PATH || "jsdom");

const dom = new JSDOM("<!doctype html><body></body>", { pretendToBeVisual: true, url: "http://localhost/" });
for (const name of ["window", "document", "HTMLElement", "customElements", "Node", "Event", "CustomEvent", "localStorage"]) {
  Object.defineProperty(globalThis, name, { value: name === "window" ? dom.window : dom.window[name], configurable: true, writable: true });
}

const { SimpleCoverPlanPanel } = await import("../../custom_components/simple_cover_plan/frontend/panel.js");
const M = await import("../../custom_components/simple_cover_plan/frontend/model.js");
const { EN, DE, translate } = await import("../../custom_components/simple_cover_plan/frontend/i18n.js");

// The panel keeps a refresh timer while it is attached; detach everything so the process can exit.
after(() => {
  document.body.innerHTML = "";
  dom.window.close();
});

const tick = (ms = 0) => new Promise((resolve) => setTimeout(resolve, ms));

function baseModel() {
  const model = M.newModel();
  const cover = { ...M.newCover("cover.example_1", "Example 1"), id: "c1", orientation: "S" };
  const other = { ...M.newCover("cover.example_2", "Example 2"), id: "c2" };
  model.covers.push(cover, other);
  model.groups.push({ ...M.newGroup("Upper floor"), id: "g1", members: ["c1", "c2"] });
  const plan = { ...M.newPlan("schedule", "Night"), id: "night" };
  model.plans.push(plan);
  model.assignments.push({ ...M.newAssignment({ kind: "group", id: "g1" }, "night"), id: "a1" });
  return model;
}

function status() {
  return {
    house_enabled: true, absent: false, sun_released: true, day_type: "workday",
    covers: {
      c1: { kind: "position", position: 0, plan_id: "night", plan_name: "Night", reason: "plan", priority: 40, paused: false, last_move: "ok",
        chain: [{ plan_id: "night", plan_name: "Night", priority: 40, outcome: "position", detail: "in_window" },
                { plan_id: "sun", plan_name: "Sun", priority: 20, outcome: "overruled", detail: "Night" }] },
      c2: { kind: "paused", position: null, plan_id: null, plan_name: "", reason: "paused", priority: 0, paused: true, last_move: "failed", chain: [] },
    },
  };
}

const PREVIEW = {
  date: "2026-03-11", day_type: "workday",
  sun: { sunrise: "2026-03-11T06:41:00+01:00", sunset: "2026-03-11T17:43:00+01:00", dawn: "2026-03-11T06:10:00+01:00", dusk: "2026-03-11T18:15:00+01:00" },
  plans: { night: { start: "2026-03-11T19:00:00+01:00", end: "2026-03-12T07:00:00+01:00", active: false, start_day_type: "workday" } },
};

function baseSettings() {
  return {
    options: { pause_mode: "plan_change", pause_minutes: 60, check_enabled: true, check_delay_s: 60, away_delay_min: 30, holiday_source: "none", weekend_days: [5, 6], day_entries: [], default_action: "open", position_step: 10 },
    holiday_list: [],
    state_codes: ["BY", "NW"],
    holidays: { count: 0, fetched: null },
  };
}

function setup({ model = baseModel(), settings = baseSettings(), language = "en", states = {} } = {}) {
  const calls = { ws: [], services: [] };
  const hass = {
    language,
    states: {
      "cover.example_1": { state: "open", attributes: { current_position: 100, friendly_name: "Example 1" } },
      "cover.example_3": { state: "open", attributes: { friendly_name: "Example <3>" } },
      "sensor.outdoor": { state: "10", attributes: { unit_of_measurement: "°C" } },
      ...states,
    },
    callService: (domain, service, data) => calls.services.push({ domain, service, data }),
    callWS: async (msg) => {
      calls.ws.push(msg);
      if (msg.type.endsWith("model/get")) return structuredClone(model);
      if (msg.type.endsWith("/status")) return status();
      if (msg.type.endsWith("model/save") || msg.type.endsWith("settings/save")) return null;
      if (msg.type.endsWith("settings/get")) return structuredClone(settings);
      if (msg.type.endsWith("/preview")) return structuredClone(PREVIEW);
      if (msg.type.endsWith("house/set")) return null;
      if (msg.type.endsWith("/effective")) {
        return { plans: [{ plan_id: "night", plan_name: "Night", plan_type: "schedule", priority: 40, target: { kind: "group", id: "g1" }, assignment_id: "a1" }], conflicts: [] };
      }
      throw new Error(`unexpected ${msg.type}`);
    },
  };
  const panel = document.createElement("simple-cover-plan-panel");
  document.body.appendChild(panel);
  panel.hass = hass;
  return { panel, hass, calls };
}

const $ = (panel, selector) => panel.shadowRoot.querySelector(selector);
const $$ = (panel, selector) => [...panel.shadowRoot.querySelectorAll(selector)];
const click = (panel, action, extra = {}) => {
  const button = $$(panel, `[data-action="${action}"]`).find((b) => Object.entries(extra).every(([k, v]) => b.dataset[k] === v));
  assert.ok(button, `button ${action} not found`);
  button.dispatchEvent(new dom.window.Event("click", { bubbles: true }));
};
const change = (el, value) => {
  if (el.type === "checkbox") el.checked = value;
  else el.value = value;
  el.dispatchEvent(new dom.window.Event("change", { bubbles: true }));
};
const lastSaved = (calls) => [...calls.ws].reverse().find((m) => m.type.endsWith("model/save"))?.model;
const lastSettings = (calls) => [...calls.ws].reverse().find((m) => m.type.endsWith("settings/save"))?.options;
const tab = (panel, name) => click(panel, "tab", { tab: name });

test("translations: German has exactly the English keys", () => {
  assert.deepEqual(Object.keys(DE).sort(), Object.keys(EN).sort());
  assert.equal(translate("de", "tab.covers"), "Rollläden");
  assert.equal(translate("fr", "tab.covers"), "Covers");
  assert.equal(translate("en", "outcome.overruled", { plan: "X" }), "overruled by X");
});

test("every key used in the panel source exists in English", async () => {
  const { readFileSync } = await import("node:fs");
  const source = readFileSync("custom_components/simple_cover_plan/frontend/panel.js", "utf8");
  const keys = [...source.matchAll(/_t\("([a-z_.]+)"/g)].map((m) => m[1]);
  assert.ok(keys.length > 40);
  for (const key of keys) assert.ok(key in EN, `missing key ${key}`);
});

test("status tab shows house, groups, covers and the explanation chain", async () => {
  const { panel } = setup();
  await tick(10);
  const text = $(panel, "main").textContent;
  assert.match(text, /Workday/);
  assert.match(text, /Upper floor/);
  assert.match(text, /Example 1/);
  assert.match(text, /\[40\] Night: sets a position \(inside its time window\)/);
  assert.match(text, /\[20\] Sun: overruled by Night/);
  assert.match(text, /paused/);
  assert.match(text, /position not reached/);
});

test("status tab renders in German", async () => {
  const { panel } = setup({ language: "de" });
  await tick(10);
  assert.match($(panel, "main").textContent, /Werktag/);
  assert.match($(panel, "nav").textContent, /Rollläden/);
});

test("pause and resume call the services", async () => {
  const { panel, calls } = setup();
  await tick(10);
  click(panel, "pause", { entity: "cover.example_1" });
  click(panel, "resume", { entity: "cover.example_2" });
  assert.deepEqual(calls.services[0], { domain: "simple_cover_plan", service: "pause", data: { entity_id: ["cover.example_1"], until_plan_change: true } });
  assert.equal(calls.services[1].service, "resume");
});

test("names are escaped (no HTML injection)", async () => {
  const model = baseModel();
  model.covers[0].name = '<img src=x onerror="window.hacked=1">';
  const { panel } = setup({ model });
  await tick(10);
  assert.equal($$(panel, "img:not(.logo)").length, 0);
  assert.ok(!dom.window.hacked);
  assert.match($(panel, "main").textContent, /<img src=x/);
});

test("add a cover from the available entities and save", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "covers");
  const select = $(panel, "#add-cover");
  assert.deepEqual([...select.options].map((o) => o.value), ["cover.example_3"]);
  assert.match(select.textContent, /Example <3>/);
  click(panel, "add-cover");
  await panel.saveNow();
  const saved = lastSaved(calls);
  assert.equal(saved.covers.length, 3);
  assert.equal(saved.covers[2].entity, "cover.example_3");
});

test("editing orientation and geometry is saved; clearing orientation removes the key", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "covers");
  change($(panel, '[data-path="covers.0.orientation"]'), "SW");
  change($(panel, '[data-path="covers.0.window_top"]'), "210");
  await panel.saveNow();
  let saved = lastSaved(calls);
  assert.equal(saved.covers[0].orientation, "SW");
  assert.equal(saved.covers[0].window_top, 210);
  change($(panel, '[data-path="covers.0.orientation"]'), "");
  await panel.saveNow();
  saved = lastSaved(calls);
  assert.ok(!("orientation" in saved.covers[0]));
});

test("group membership toggle, ordering and gap", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "covers");
  const box = $$(panel, '[data-change="toggle-member"]').find((b) => b.dataset.cover === "c2");
  change(box, false);
  await panel.saveNow();
  assert.deepEqual(lastSaved(calls).groups[0].members, ["c1"]);
  change($$(panel, '[data-change="toggle-member"]').find((b) => b.dataset.cover === "c2"), true);
  tab(panel, "groups");
  click(panel, "member-up", { group: "g1", index: "1" });
  change($(panel, '[data-path="groups.0.drive_gap_s"]'), "15");
  await panel.saveNow();
  const group = lastSaved(calls).groups[0];
  assert.deepEqual(group.members, ["c2", "c1"]);
  assert.equal(group.drive_gap_s, 15);
});

test("deleting a cover needs a second click and cleans up references", async () => {
  const model = baseModel();
  model.assignments.push({ ...M.newAssignment({ kind: "cover", id: "c1" }, "night"), id: "a2" });
  const { panel, calls } = setup({ model });
  await tick(10);
  tab(panel, "covers");
  click(panel, "delete-cover", { id: "c1" });
  assert.equal(calls.ws.filter((m) => m.type.endsWith("model/save")).length, 0);
  click(panel, "delete-cover", { id: "c1" });
  await panel.saveNow();
  const saved = lastSaved(calls);
  assert.deepEqual(saved.covers.map((c) => c.id), ["c2"]);
  assert.deepEqual(saved.groups[0].members, ["c2"]);
  assert.ok(!saved.assignments.some((a) => a.target.id === "c1"));
});

test("add groups", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "groups");
  $(panel, "#new-group-name").value = "Ground floor";
  click(panel, "add-group");
  await panel.saveNow();
  assert.equal(lastSaved(calls).groups[1].name, "Ground floor");
});

test("plans: add one of every type with valid defaults", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "plans");
  for (const type of M.PLAN_TYPES) {
    $(panel, "#new-plan-type").value = type;
    $(panel, "#new-plan-name").value = `New ${type}`;
    click(panel, "add-plan");
  }
  await panel.saveNow();
  const plans = lastSaved(calls).plans;
  assert.deepEqual(plans.slice(1).map((p) => p.type), M.PLAN_TYPES);
  assert.ok(plans.every((p) => typeof p.default_priority === "number"));
});

test("schedule: add rows, switch to sun event, offset, earliest and latest", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "plans");
  const toggle = () => $$(panel, '[data-change="toggle-row"]').find((b) => b.dataset.day === "weekend");
  change(toggle(), true);
  change($(panel, '[data-path="plans.0.rows.weekend.start"]'), "sun");
  change($(panel, '[data-path="plans.0.rows.weekend.start.offset"]'), "-30");
  change($(panel, '[data-path="plans.0.rows.weekend.start.earliest"]'), "16:00");
  await panel.saveNow();
  let row = lastSaved(calls).plans[0].rows.weekend;
  assert.deepEqual(row.start, { sun: "sunset", offset: -30, earliest: "16:00" });
  change($(panel, '[data-path="plans.0.rows.weekend.start.earliest"]'), "");
  await panel.saveNow();
  row = lastSaved(calls).plans[0].rows.weekend;
  assert.ok(!("earliest" in row.start));
  assert.ok($$(panel, '[data-change="toggle-row"]').find((b) => b.dataset.day === "workday").disabled);
  change(toggle(), false);
  await panel.saveNow();
  assert.ok(!("weekend" in lastSaved(calls).plans[0].rows));
});

test("protection plan: conditions with operators and effect kinds", async () => {
  const model = baseModel();
  model.plans.push({ ...M.newPlan("protection", "Frost"), id: "frost" });
  const { panel, calls } = setup({ model });
  await tick(10);
  tab(panel, "plans");
  const path = (p) => `[data-path="plans.1.${p}"]`;
  change($(panel, path("conditions.0.sensor")), "sensor.outdoor");
  change($(panel, path("conditions.0.op")), "<");
  change($(panel, path("conditions.0.value")), "1");
  assert.deepEqual([...$(panel, path("conditions.0.op")).options].map((o) => o.textContent), ["=", "≠", "<", "≤", ">", "≥"]);
  click(panel, "add-condition", { plan: "1" });
  change($(panel, path("conditions.1.sensor")), "binary_sensor.rain");
  change($(panel, path("conditions.1.op")), "=");
  change($(panel, path("conditions.1.value")), "on");
  change($(panel, path("combine")), "any");
  change($(panel, path("effect")), "limit");
  change($(panel, path("effect.min_position")), "10");
  await panel.saveNow();
  let plan = lastSaved(calls).plans[1];
  assert.deepEqual(plan.conditions, [{ sensor: "sensor.outdoor", op: "<", value: 1 }, { sensor: "binary_sensor.rain", op: "=", value: "on" }]);
  assert.equal(plan.combine, "any");
  assert.deepEqual(plan.effect, { kind: "limit", min_position: 10 });
  click(panel, "remove-condition", { plan: "1", index: "1" });
  change($(panel, path("effect")), "hold");
  await panel.saveNow();
  plan = lastSaved(calls).plans[1];
  assert.equal(plan.conditions.length, 1);
  assert.deepEqual(plan.effect, { kind: "hold" });
  assert.match($(panel, "main").textContent, /only when no condition has been met/);
});

test("sun plan: season, fixed or computed position and minimum", async () => {
  const model = baseModel();
  model.plans.push({ ...M.newPlan("sun", "Sun"), id: "sun" });
  const { panel, calls } = setup({ model });
  await tick(10);
  tab(panel, "plans");
  change($$(panel, '[data-change="toggle-season"]')[0], true);
  assert.ok(!$(panel, '[data-path="plans.1.fixed_position"]'));
  change($(panel, '[data-path="plans.1.mode"]'), "fixed");
  change($(panel, '[data-path="plans.1.fixed_position"]'), "30");
  change($(panel, '[data-path="plans.1.min_position"]'), "20");
  await panel.saveNow();
  const plan = lastSaved(calls).plans[1];
  assert.deepEqual(plan.season, [[4, 1], [9, 30]]);
  assert.deepEqual([plan.mode, plan.fixed_position, plan.min_position], ["fixed", 30, 20]);
  change($$(panel, '[data-change="toggle-season"]')[0], false);
  await panel.saveNow();
  assert.equal(lastSaved(calls).plans[1].season, null);
});

test("deleting a plan removes its assignments", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "plans");
  click(panel, "delete-plan", { id: "night" });
  click(panel, "delete-plan", { id: "night" });
  await panel.saveNow();
  const saved = lastSaved(calls);
  assert.equal(saved.plans.length, 0);
  assert.equal(saved.assignments.length, 0);
});

test("save errors are shown and do not crash", async () => {
  const { panel, hass } = setup();
  await tick(10);
  hass.callWS = async (msg) => {
    if (msg.type.endsWith("model/save")) throw new Error("Duplicate cover id: c1");
    return status();
  };
  tab(panel, "covers");
  change($(panel, '[data-path="covers.0.name"]'), "Renamed");
  await panel.saveNow();
  assert.match($(panel, "#banner").textContent, /Not saved: Duplicate cover id: c1/);
});

test("load errors are shown", async () => {
  const panel = document.createElement("simple-cover-plan-panel");
  document.body.appendChild(panel);
  panel.hass = { language: "en", states: {}, callService() {}, callWS: async () => { throw new Error("not_loaded"); } };
  await tick(10);
  assert.match($(panel, "main").textContent, /Could not load: not_loaded/);
});

test("model helpers: moveAssignment with equal priorities, path helpers", () => {
  const model = M.newModel();
  model.plans.push({ ...M.newPlan("schedule", "A"), id: "a", default_priority: 40 }, { ...M.newPlan("schedule", "B"), id: "b", default_priority: 40 });
  const target = { kind: "house", id: "" };
  model.assignments.push({ ...M.newAssignment(target, "a"), id: "1" }, { ...M.newAssignment(target, "b"), id: "2" });
  assert.deepEqual(M.sortedAssignments(model, target).map((a) => a.id), ["1", "2"]);
  assert.ok(M.moveAssignment(model, target, "2", -1));
  assert.deepEqual(M.sortedAssignments(model, target).map((a) => a.id), ["2", "1"]);
  assert.ok(!M.moveAssignment(model, target, "2", -1));
  const obj = { a: { b: [1, { c: 2 }] } };
  assert.equal(M.getPath(obj, "a.b.1.c"), 2);
  M.setPath(obj, "a.b.1.c", 5);
  assert.equal(obj.a.b[1].c, 5);
  M.deletePath(obj, "a.b.1.c");
  assert.ok(!("c" in obj.a.b[1]));
});

// ------------------------------------------------------------------ feedback round

test("banner “Saved” disappears by itself", async () => {
  const { panel } = setup();
  panel._bannerMs = 30;
  await tick(10);
  tab(panel, "covers");
  change($(panel, '[data-path="covers.0.name"]'), "Renamed");
  await panel.saveNow();
  assert.match($(panel, "#banner").textContent, /Saved/);
  await tick(80);
  assert.equal($(panel, "#banner").textContent.trim(), "");
});

test("status: house on the left, groups on the right", async () => {
  const { panel } = setup();
  await tick(10);
  const columns = $(panel, ".cols").children;
  assert.equal(columns.length, 2);
  assert.match(columns[0].textContent, /House/);
  assert.match(columns[1].textContent, /Upper floor/);
});

test("layout uses the full width", () => {
  const { panel } = setup();
  const style = $(panel, "style").textContent;
  assert.match(style, /main \{[^}]*width:100%/);
  assert.ok(!/max-width:\s*900px/.test(style));
});

test("covers are grouped; a cover in several groups is shown once; sections collapse", async () => {
  const model = baseModel();
  model.groups.push({ ...M.newGroup("Second"), id: "g2", members: ["c1"] });
  model.covers.push({ ...M.newCover("cover.example_3", "Loose"), id: "c3" });
  const { panel } = setup({ model });
  await tick(10);
  tab(panel, "covers");
  const sections = $$(panel, "details.section");
  assert.equal(sections.length, 3);
  assert.match(sections[0].querySelector("summary").textContent, /Upper floor/);
  assert.match(sections[2].querySelector("summary").textContent, /Covers without a group/);
  assert.equal($$(panel, '[data-path="covers.0.name"]').length, 1);
  assert.match($(panel, "main").textContent, /also in: Second/);
  assert.ok(sections[0].open);
  sections[0].open = false;
  sections[0].dispatchEvent(new dom.window.Event("toggle"));
  tab(panel, "covers");
  assert.ok(!$$(panel, "details.section")[0].open);
});

test("cover fields use a two column grid", async () => {
  const { panel } = setup();
  await tick(10);
  tab(panel, "covers");
  assert.ok($(panel, ".fields2"));
  assert.match($(panel, "style").textContent, /\.fields2 \{[^}]*grid-template-columns/);
});

test("plans: conditions left, target and next run right; labels, limits, examples", async () => {
  const model = baseModel();
  model.plans[0].rows.weekend = { start: { sun: "sunset", offset: -30 }, end: { time: "08:30" } };
  const { panel } = setup({ model });
  await tick(10);
  tab(panel, "plans");
  await tick(10);
  const [when, then] = $(panel, ".ifthen").children;
  assert.match(when.textContent, /If[\s\S]*From \(close\)[\s\S]*Until \(open\)/);
  assert.ok(when.querySelector('[data-path="plans.0.rows.weekend.start.earliest"]'));
  assert.ok(when.querySelector('[data-path="plans.0.rows.weekend.start.random"]'));
  assert.match(when.textContent, /Plus is later, minus is earlier/);
  assert.match(when.textContent, /Not earlier than/);
  assert.match(then.textContent, /Then/);
  assert.ok(then.querySelector('[data-preview="night"]'));
  assert.match(then.querySelector('[data-preview="night"]').textContent, /Next start: .*19:00, until .*07:00 \(Workday\)\./);
  const example = () => $(panel, '[data-example="plans.0.rows.weekend.start"]').textContent;
  assert.match(example(), /Sunset today: 17:43, with offset: 17:13/);
  change($(panel, '[data-path="plans.0.rows.weekend.start.offset"]'), "0");
  assert.match(example(), /^Sunset today: 17:43$/);
  change($(panel, '[data-path="plans.0.position"]'), "10");
  assert.match($(panel, ".ifthen").textContent, /From \(drive to 10 %\)/);
});

test("plans: the add box comes last and explains the types", async () => {
  const { panel } = setup();
  await tick(10);
  tab(panel, "plans");
  const children = [...$(panel, "main").children].filter((c) => c.tagName !== "DATALIST");
  assert.ok(children[children.length - 1].querySelector("#new-plan-type"));
  assert.match(children[children.length - 1].textContent, /Protection plan: reacts to a sensor/);
  change($(panel, "#new-plan-type"), "sun");
  assert.match($(panel, "#type-help").textContent, /Sun protection: shades windows/);
});

test("plans: condition sensors show their current value and are offered with values", async () => {
  const model = baseModel();
  model.plans.push({ ...M.newPlan("protection", "Frost"), id: "frost" });
  const { panel } = setup({ model, states: { "sensor.humid": { state: "50", attributes: { unit_of_measurement: "%", friendly_name: "Humid" } } } });
  await tick(10);
  tab(panel, "plans");
  const live = () => $(panel, '[data-live-path="plans.1.conditions.0.sensor"]').textContent;
  assert.match(live(), /Pick a sensor/);
  change($(panel, '[data-path="plans.1.conditions.0.sensor"]'), "sensor.outdoor");
  assert.equal(live(), "Current value: 10 °C");
  change($(panel, '[data-path="plans.1.conditions.0.sensor"]'), "sensor.missing");
  assert.match(live(), /no value/);
  const option = [...$$(panel, "#sensors option")].find((o) => o.value === "sensor.humid");
  assert.equal(option.getAttribute("label"), "Humid — 50 %");
});

test("sun plan: conditions are optional, combinable, and the next release is explained", async () => {
  const model = baseModel();
  model.plans.push({ ...M.newPlan("sun", "Sun"), id: "sun" });
  const { panel, calls } = setup({ model });
  await tick(10);
  tab(panel, "plans");
  const release = () => $(panel, '[data-release="1"]').textContent;
  assert.equal(release(), "Always released.");
  assert.ok(!$(panel, '[data-path="plans.1.combine"]'));
  click(panel, "add-condition", { plan: "1" });
  change($(panel, '[data-path="plans.1.conditions.0.sensor"]'), "sensor.outdoor");
  change($(panel, '[data-path="plans.1.conditions.0.value"]'), "20");
  assert.equal(release(), "Next release: as soon as sensor.outdoor ≥ 20 °C (now: 10 °C).");
  change($(panel, '[data-path="plans.1.conditions.0.value"]'), "5");
  assert.equal(release(), "Released now: sensor.outdoor ≥ 5 °C.");
  click(panel, "add-condition", { plan: "1" });
  change($(panel, '[data-path="plans.1.combine"]'), "any");
  await panel.saveNow();
  assert.equal(lastSaved(calls).plans[1].combine, "any");
});

test("release info: outside the season the next start date is named", () => {
  const plan = { season: [[3, 1], [9, 30]], conditions: [], combine: "all" };
  const info = M.releaseInfo(plan, {}, new Date(2026, 11, 21));
  assert.equal(info.state, "season");
  assert.deepEqual([info.date.getFullYear(), info.date.getMonth(), info.date.getDate()], [2027, 2, 1]);
  assert.equal(M.releaseInfo(plan, {}, new Date(2026, 5, 1)).state, "now");
});

test("priorities: house on top, groups and covers below; assign in each box", async () => {
  const model = baseModel();
  model.plans.push({ ...M.newPlan("sun", "Sun"), id: "sun" });
  const { panel, calls } = setup({ model });
  await tick(10);
  tab(panel, "priorities");
  const house = $(panel, "main > .card");
  const [groups, covers] = $(panel, "main > .max2").children;
  assert.match(house.textContent, /Applies to all covers/);
  assert.match(groups.textContent, /Upper floor/);
  assert.match(covers.textContent, /Example 1/);
  const add = async (kind, target = null) => {
    const button = $$(panel, '[data-action="add-assignment"]').find((b) => b.dataset.kind === kind && (target === null || b.dataset.target === target));
    button.closest(".row").querySelector("select").value = "sun";
    button.dispatchEvent(new dom.window.Event("click", { bubbles: true }));
    await panel.saveNow();
    return lastSaved(calls).assignments;
  };
  let assignments = await add("house");
  assert.ok(assignments.some((a) => a.target.kind === "house" && a.plan_id === "sun"));
  await add("group");
  const inGroup = () => $$(panel, '[data-change="assign-plan"]').find((s) => s.value === "sun" && s.closest("details")?.textContent.includes("Applies to the members"));
  click(panel, "move-assignment", { id: inGroup().dataset.id, dir: "-1" });
  await panel.saveNow();
  assignments = lastSaved(calls).assignments;
  assert.equal(assignments.find((a) => a.target.kind === "group" && a.plan_id === "sun").priority, 40);
  assert.equal(assignments.find((a) => a.target.kind === "group" && a.plan_id === "night").priority, 20);
  await add("cover", "c1");
  change($$(panel, '[data-change="assign-plan"]').find((s) => s.value === "sun" && s.closest("details")?.textContent.includes("Applies to this cover only")), "");
  await panel.saveNow();
  const none = lastSaved(calls).assignments.find((a) => a.plan_id === null);
  assert.deepEqual([none.target.kind, none.target.id, none.slot], ["cover", "c1", "schedule"]);
});

test("priorities: effective plans of a cover show where they come from", async () => {
  const { panel } = setup();
  await tick(10);
  tab(panel, "priorities");
  click(panel, "show-effective", { id: "c1" });
  await tick(10);
  assert.match($(panel, "main").textContent, /Night/);
  assert.match($(panel, "main").textContent, /from Upper floor/);
});

test("settings: presence, weekend days, drive gap are saved", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "settings");
  change($(panel, '[data-path="s.presence_entity"]'), "person.someone");
  change($(panel, '[data-path="s.away_delay_min"]'), "15");
  change($$(panel, '[data-change="toggle-weekend"]').find((b) => b.dataset.day === "4"), true);
  change($$(panel, '[data-change="toggle-weekend"]').find((b) => b.dataset.day === "5"), false);
  change($(panel, '[data-path="house.drive_gap_s"]'), "7");
  await panel.saveNow();
  const options = lastSettings(calls);
  assert.equal(options.presence_entity, "person.someone");
  assert.equal(options.away_delay_min, 15);
  assert.deepEqual(options.weekend_days, [4, 6]);
  assert.equal(lastSaved(calls).house.drive_gap_s, 7);
});

test("settings: public holidays and special days by date, once or yearly", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "settings");
  click(panel, "add-entry", { type: "public_holiday" });
  click(panel, "add-entry", { type: "special_day" });
  change($(panel, '[data-path="s.day_entries.0.name"]'), "New Year");
  change($(panel, '[data-path="s.day_entries.0.month"]'), "1");
  change($(panel, '[data-path="s.day_entries.1.month"]'), "5");
  change($(panel, '[data-path="s.day_entries.1.day"]'), "17");
  change($$(panel, '[data-change="entry-repeat"]').find((e) => e.dataset.index === "1"), "once");
  await panel.saveNow();
  let entries = lastSettings(calls).day_entries;
  assert.deepEqual(entries.map((e) => [e.type, e.name, e.month, e.day]), [["public_holiday", "New Year", 1, 1], ["special_day", "", 5, 17]]);
  assert.equal(entries[0].year, null);
  assert.equal(entries[1].year, new Date().getFullYear());
  assert.ok($(panel, '[data-path="s.day_entries.1.year"]'));
  click(panel, "delete-entry", { id: entries[0].id });
  await panel.saveNow();
  entries = lastSettings(calls).day_entries;
  assert.equal(entries.length, 1);
  assert.equal(entries[0].type, "special_day");
});

test("settings: school holidays are off or from the API, with a table of the loaded periods", async () => {
  const settings = baseSettings();
  settings.holidays = { count: 1, fetched: "2026-12-20T03:00:00+01:00" };
  settings.holiday_list = [{ name: "Christmas holidays", start: "2026-12-24", end: "2027-01-08" }];
  const { panel, calls } = setup({ settings });
  await tick(10);
  tab(panel, "settings");
  assert.deepEqual([...$(panel, '[data-path="s.holiday_source"]').options].map((o) => o.value), ["none", "api"]);
  assert.ok(!$(panel, "table"));
  change($(panel, '[data-path="s.holiday_source"]'), "api");
  assert.match($(panel, '[data-path="s.holiday_state"]').textContent, /BY · Bayern/);
  assert.match($(panel, "table").textContent, /Christmas holidays[\s\S]*24[\s\S]*2026[\s\S]*08[\s\S]*2027/);
  change($(panel, '[data-path="s.holiday_state"]'), "NW");
  await panel.saveNow();
  assert.deepEqual([lastSettings(calls).holiday_source, lastSettings(calls).holiday_state], ["api", "NW"]);
  click(panel, "refresh-holidays");
  assert.equal(calls.services.at(-1).service, "refresh_holidays");
  assert.ok(!/Workday sensor/.test($(panel, "main").textContent));
});

test("settings: weekend defaults and the workday note", async () => {
  const { panel } = setup();
  await tick(10);
  tab(panel, "settings");
  const boxes = $$(panel, '[data-change="toggle-weekend"]');
  assert.equal(boxes.length, 7);
  assert.deepEqual(boxes.filter((b) => b.checked).map((b) => b.dataset.day), ["5", "6"]);
  assert.match($(panel, "main").textContent, /All other days are workdays/);
});

test("help tab is grouped into introduction, setup and tips", async () => {
  const { panel } = setup({ language: "de" });
  await tick(10);
  tab(panel, "help");
  assert.deepEqual($$(panel, "h2.group").map((h) => h.textContent), ["Einleitung", "Einrichtung", "Hinweise und Tipps"]);
  assert.equal($$(panel, ".help").length, 13);
  assert.match($(panel, "main").textContent, /Einrichten in fünf Schritten/);
});

test("model helpers: describeSpec and coversByGroup", () => {
  const sun = { sunset: "2026-03-11T17:43:00+01:00", sunrise: "2026-06-21T04:30:00+02:00" };
  assert.deepEqual(M.describeSpec({ sun: "sunset", offset: -30 }, sun), { base: "17:43", result: "17:13" });
  assert.deepEqual(M.describeSpec({ sun: "sunrise", offset: 0, earliest: "06:30" }, sun), { base: "04:30", result: "06:30" });
  assert.deepEqual(M.describeSpec({ sun: "sunset", latest: "17:00" }, sun), { base: "17:43", result: "17:00" });
  assert.equal(M.describeSpec({ sun: "dawn" }, sun), null);
  assert.deepEqual(M.describeSpec({ time: "19:00" }, sun), { result: "19:00" });
  const model = baseModel();
  model.groups.push({ ...M.newGroup("Second"), id: "g2", members: ["c1", "c2"] });
  const sections = M.coversByGroup(model);
  assert.deepEqual(sections.map((s) => s.covers.length), [2, 0]);
});

// ------------------------------------------------------------------ second feedback round

test("columns are limited to three or two", () => {
  const { panel } = setup();
  const style = $(panel, "style").textContent;
  assert.match(style, /\.max3 \{[^}]*calc\(\(100% - 32px\) \/ 3\)/);
  assert.match(style, /\.max2 \{[^}]*calc\(\(100% - 16px\) \/ 2\)/);
});

test("covers: add into a group, spelled-out orientation, sorting, icons", async () => {
  dom.window.localStorage.clear();
  const model = baseModel();
  model.covers[0].name = "Zulu";
  model.covers[1].name = "Alpha";
  model.covers[1].orientation = "N";
  const { panel, calls } = setup({ model });
  await tick(10);
  tab(panel, "covers");
  assert.match($(panel, '[data-path="covers.0.orientation"]').textContent, /East-South-East \(OSO\)/);
  assert.equal($$(panel, "ha-icon").length >= 2, true);
  const names = () => $$(panel, "details.section summary ha-icon").map((i) => i.parentElement.textContent.trim().split(" ")[0]);
  assert.deepEqual(names(), ["Zulu", "Alpha"]);
  change($(panel, '[data-change="sort"]'), "alpha");
  assert.deepEqual(names(), ["Alpha", "Zulu"]);
  change($(panel, '[data-change="sort"]'), "orientation");
  assert.deepEqual(names(), ["Alpha", "Zulu"]); // north before south
  assert.equal(dom.window.localStorage.getItem("simple_cover_plan_cover_sort"), "orientation");
  change($(panel, '[data-change="sort"]'), "order");
  $(panel, "#add-cover-group").value = "g1";
  click(panel, "add-cover");
  await panel.saveNow();
  const saved = lastSaved(calls);
  assert.ok(saved.groups[0].members.includes(saved.covers[2].id));
});

test("plans can be duplicated without their assignments", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "plans");
  click(panel, "duplicate-plan", { id: "night" });
  await panel.saveNow();
  const saved = lastSaved(calls);
  assert.equal(saved.plans.length, 2);
  assert.equal(saved.plans[1].name, "Night (copy)");
  assert.notEqual(saved.plans[1].id, "night");
  assert.equal(saved.assignments.length, 1);
});

test("day type rows come in the requested order", async () => {
  const { panel } = setup();
  await tick(10);
  tab(panel, "plans");
  assert.deepEqual($$(panel, '[data-change="toggle-row"]').map((b) => b.dataset.day), ["workday", "weekend", "away", "school_holidays", "public_holiday", "special_day"]);
});

test("random times: input is stored, removed at zero, and the range is shown", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "plans");
  change($(panel, '[data-path="plans.0.rows.workday.start.random"]'), "20");
  await panel.saveNow();
  assert.equal(lastSaved(calls).plans[0].rows.workday.start.random, 20);
  assert.equal($(panel, '[data-example="plans.0.rows.workday.start"]').textContent, "Random: between 18:40 and 19:20");
  change($(panel, '[data-path="plans.0.rows.workday.start.random"]'), "0");
  await panel.saveNow();
  assert.ok(!("random" in lastSaved(calls).plans[0].rows.workday.start));
});

test("positions are chosen in steps or typed, as set in the settings", async () => {
  const stepped = setup();
  await tick(10);
  tab(stepped.panel, "plans");
  let select = $(stepped.panel, '[data-path="plans.0.position"]');
  assert.equal(select.tagName, "SELECT");
  assert.equal(select.options.length, 11);
  assert.equal(select.options[0].textContent, "Open (100 %)");
  assert.equal(select.options[10].textContent, "Closed (0 %)");
  const settings = baseSettings();
  settings.options.position_step = 5;
  const five = setup({ settings });
  await tick(10);
  tab(five.panel, "plans");
  assert.equal($(five.panel, '[data-path="plans.0.position"]').options.length, 21);
  const typed = baseSettings();
  typed.options.position_step = 1;
  const one = setup({ settings: typed });
  await tick(10);
  tab(one.panel, "plans");
  assert.equal($(one.panel, '[data-path="plans.0.position"]').tagName, "INPUT");
  // a value outside the grid stays selectable
  const model = baseModel();
  model.plans[0].position = 37;
  const odd = setup({ model });
  await tick(10);
  tab(odd.panel, "plans");
  select = $(odd.panel, '[data-path="plans.0.position"]');
  assert.equal(select.value, "37");
});

test("status: house switch, group pause, off and on, next start in the explanation", async () => {
  const { panel, calls, hass } = setup();
  await tick(10);
  click(panel, "house-toggle");
  assert.deepEqual(calls.ws.at(-1), { type: "simple_cover_plan/house/set", enabled: false });
  click(panel, "group-pause", { group: "g1" });
  assert.deepEqual(calls.services.at(-1).data, { group: "g1", until_plan_change: true });
  click(panel, "group-off", { group: "g1" });
  assert.deepEqual(calls.services.at(-1).data, { group: "g1", until_plan_change: false });
  assert.match($(panel, "main").textContent, /“Yes” means the conditions/);
  const off = status();
  for (const cover of Object.values(off.covers)) {
    cover.paused = true;
    cover.pause = { kind: "manual", until: null };
  }
  off.covers.c1.chain = [{ plan_id: "night", plan_name: "Night", priority: 40, outcome: "nothing", detail: "outside_window", next_start: "2026-03-12T19:00:00+01:00" }];
  const original = hass.callWS;
  hass.callWS = async (msg) => (msg.type.endsWith("/status") ? off : original(msg));
  click(panel, "refresh");
  await tick(10);
  assert.match($(panel, "main").textContent, /off until revoked/);
  assert.match($(panel, "main").textContent, /\[40\] Night: outside its time window, next start .*19:00/);
  click(panel, "group-resume", { group: "g1" });
  assert.equal(calls.services.at(-1).service, "resume");
});

test("settings: presence state, position step and two-line entries", async () => {
  const settings = baseSettings();
  settings.options.presence_entity = "input_boolean.home";
  const { panel, calls } = setup({ settings, states: { "input_boolean.home": { state: "on", attributes: {} } } });
  await tick(10);
  tab(panel, "settings");
  assert.equal($(panel, "[data-presence-state]").textContent, "Current state: on");
  assert.match($(panel, "main").textContent, /Counts as present: home, on/);
  change($(panel, '[data-path="s.position_step"]'), "5");
  click(panel, "add-entry", { type: "public_holiday" });
  const rows = $$(panel, ".entry .row");
  assert.equal(rows.length, 2);
  assert.ok(rows[0].querySelector('[data-path="s.day_entries.0.name"]'));
  assert.ok(rows[1].querySelector('[data-path="s.day_entries.0.month"]'));
  await panel.saveNow();
  assert.equal(lastSettings(calls).position_step, 5);
  assert.ok(!$(panel, '[data-path="s.default_action"]'));
});

test("priorities start at the default value and a new plan with the same priority goes below", async () => {
  const model = baseModel();
  model.plans.push({ ...M.newPlan("schedule", "B"), id: "b" });
  const { panel, calls } = setup({ model });
  await tick(10);
  tab(panel, "priorities");
  assert.equal($(panel, '[data-path="assignments.0.priority"]').value, "40");
  const button = $$(panel, '[data-action="add-assignment"]').find((b) => b.dataset.kind === "group");
  button.closest(".row").querySelector("select").value = "b";
  button.dispatchEvent(new dom.window.Event("click", { bubbles: true }));
  await panel.saveNow();
  const [first, second] = lastSaved(calls).assignments;
  assert.deepEqual([first.priority, second.priority], [41, null]);
});

test("plans are grouped by type, hints are folded, bounds only for sun events", async () => {
  const model = baseModel();
  model.plans.unshift({ ...M.newPlan("special", "S"), id: "s" }, { ...M.newPlan("sun", "Sun"), id: "sun" });
  const { panel } = setup({ model });
  await tick(10);
  tab(panel, "plans");
  assert.deepEqual($$(panel, "h2.group").map((h) => h.textContent), ["Schedules", "Sun protection", "Special plans"]);
  const start = "plans.2.rows.workday.start";
  assert.ok(!$(panel, `[data-path="${start}.earliest"]`));
  assert.ok($$(panel, "details.hint").every((d) => !d.open));
  change($(panel, `[data-path="${start}"]`), "sun");
  assert.ok($(panel, `[data-path="${start}.earliest"]`));
});

test("status shows what comes next and what happened", async () => {
  const { panel, hass } = setup();
  await tick(10);
  const data = status();
  data.covers.c1.next = { at: "2026-03-12T07:00:00+01:00", kind: "position", position: 100, plan_name: "" };
  data.covers.c1.history = [{ at: "2026-03-11T19:00:00+01:00", event: "already_there", position: 0, plan: "Night" }];
  const original = hass.callWS;
  hass.callWS = async (msg) => (msg.type.endsWith("/status") ? data : original(msg));
  click(panel, "refresh");
  await tick(10);
  assert.match($(panel, "main").textContent, /What comes next.*07:00: 100 %/);
  assert.match($(panel, "main").textContent, /not moved, already at 0 % \(Night\)/);
});

test("schedule end offers “No action”, only there, and saves it as null", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "plans");
  const select = (edge) => $(panel, `select[data-path="plans.0.rows.workday.${edge}"]`);
  assert.ok(![...select("start").options].some((o) => o.value === "none"));
  change(select("end"), "none");
  assert.match($(panel, "main").textContent, /Nothing happens at the end/);
  await panel.saveNow();
  assert.equal(lastSaved(calls).plans[0].rows.workday.end, null);
  change(select("end"), "time");
  await panel.saveNow();
  assert.deepEqual(lastSaved(calls).plans[0].rows.workday.end, { time: "19:00" });
});

// ------------------------------------------------------------------ 0.7.0

test("header shows the icon and the product name", async () => {
  const { panel } = setup();
  await tick(10);
  assert.match($(panel, "h1 img.logo").src, /icon\.png/);
  assert.equal($(panel, "h1").textContent, "SimpleCoverPlan");
});

test("status groups fold and stay folded", async () => {
  const { panel } = setup();
  await tick(10);
  click(panel, "fold-group", { id: "g1" });
  assert.ok(!/Example 1/.test($(panel, "main").textContent));
  click(panel, "refresh");
  await tick(10);
  assert.ok(!/Example 1/.test($(panel, "main").textContent));
  click(panel, "fold-group", { id: "g1" });
  assert.match($(panel, "main").textContent, /Example 1/);
});

test("add fields start empty and hide plans that are already assigned", async () => {
  const model = baseModel();
  model.plans.push({ ...M.newPlan("schedule", "Other"), id: "other" });
  const { panel } = setup({ model });
  await tick(10);
  tab(panel, "priorities");
  const button = $$(panel, '[data-action="add-assignment"]').find((b) => b.dataset.kind === "group");
  const select = button.closest(".row").querySelector("select");
  assert.equal(select.value, "");
  assert.deepEqual([...select.options].map((o) => o.value), ["", "other"]);
});

test("plans show one summary line per day type, and staged opening is saved", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "plans");
  assert.equal($(panel, '[data-summary="plans.0.rows.workday"]').textContent, "19:00 → 07:00");
  assert.ok(!$(panel, '[data-open="row:night:workday"]').open);
  change($(panel, '[data-change="stage-mode"]'), "minutes");
  change($(panel, '[data-path="plans.0.stage.position"]'), "30");
  change($(panel, '[data-path="plans.0.stage.minutes"]'), "45");
  await panel.saveNow();
  assert.deepEqual(lastSaved(calls).plans[0].stage, { position: 30, minutes: 45 });
  change($(panel, '[data-change="stage-mode"]'), "none");
  await panel.saveNow();
  assert.equal(lastSaved(calls).plans[0].stage, null);
});

test("covers: time control and roof window show their fields", async () => {
  const { panel, calls } = setup();
  await tick(10);
  tab(panel, "covers");
  assert.ok(!$(panel, '[data-path="covers.0.travel_up_s"]'));
  change($(panel, '[data-path="covers.0.drive"]'), "time");
  change($(panel, '[data-path="covers.0.travel_up_s"]'), "25");
  change($(panel, '[data-path="covers.0.skylight"]'), true);
  change($(panel, '[data-path="covers.0.pitch"]'), "38");
  await panel.saveNow();
  const cover = lastSaved(calls).covers[0];
  assert.deepEqual([cover.drive, cover.travel_up_s, cover.skylight, cover.pitch], ["time", 25, true, 38]);
});

test("help shows measuring sketches whose legend matches the form fields", async () => {
  const { panel } = setup({ language: "de" });
  await tick(10);
  tab(panel, "help");
  const sketches = $$(panel, "svg.sketch");
  assert.equal(sketches.length, 2);
  const legend = (svg) => [...svg.parentElement.querySelectorAll("li strong")].map((s) => s.textContent);
  assert.deepEqual(legend(sketches[0]), ["Fenster unten (cm)", "Fenster oben (cm)", "Sonne darf so weit rein (cm)"]);
  assert.equal(legend(sketches[1]).length, 4);
  assert.equal(sketches[0].querySelectorAll("text").length, 3);
  assert.equal(sketches[1].querySelectorAll("text").length, 4);
});

function withManual(extra = {}) {
  const env = setup(extra);
  const original = env.hass.callWS;
  env.hass.callWS = async (msg) => {
    if (msg.type.endsWith("/manual")) {
      env.calls.ws.push(msg);
      return { driven: ["c1"], locked: {}, unavailable: [] };
    }
    if (msg.type.endsWith("/panel_error")) {
      env.calls.ws.push(msg);
      return null;
    }
    return original(msg);
  };
  return env;
}

test("drive by hand: covers tab box, status per cover and group", async () => {
  const { panel, calls } = withManual();
  await tick(10);
  click(panel, "manual-drive", { group: "g1", position: "0" });
  await tick(10);
  click(panel, "manual-stop", { cover: "c1" });
  await tick(10);
  tab(panel, "covers");
  await tick(10);
  change($(panel, 'select[data-manual="position"]'), "30");
  $(panel, "[data-manual-box] button.action:not(.secondary):not(.danger)").dispatchEvent(new dom.window.Event("click", { bubbles: true }));
  await tick(10);
  const sent = calls.ws.filter((m) => m.type.endsWith("/manual")).map(({ type, ...rest }) => rest);
  assert.deepEqual(sent, [
    { action: "drive", group_id: "g1", position: 0 },
    { action: "stop", cover_id: "c1" },
    { action: "drive", cover_id: "c1", position: 30 },
  ]);
});

test("drive by hand is locked while a protection plan is active, stop is not", async () => {
  const env = setup();
  const original = env.hass.callWS;
  env.hass.callWS = async (msg) => {
    const reply = await original(msg);
    if (msg.type.endsWith("/status")) reply.covers.c1.locked = "Storm";
    return reply;
  };
  await tick(10);
  tab(env.panel, "covers");
  await tick(10);
  const box = $(env.panel, "[data-manual-box]");
  assert.ok([...box.querySelectorAll("[data-drive]")].every((b) => b.disabled));
  assert.ok(!box.querySelector('[data-action="manual-stop"]').disabled);
  assert.match(box.textContent, /Locked by protection plan: Storm/);
});

test("load errors are retried by button and reported to the debug log", async () => {
  localStorage.clear();
  const env = withManual();
  const good = env.hass.callWS;
  let fail = true;
  env.hass.callWS = async (msg) => {
    if (fail) throw 3;
    return good(msg);
  };
  const panel = document.createElement("simple-cover-plan-panel");
  document.body.appendChild(panel);
  panel.hass = env.hass;
  await tick(10);
  assert.match($(panel, "main").textContent, /connection error 3/);
  fail = false;
  click(panel, "reload");
  await tick(20);
  assert.match($(panel, "main").textContent, /Upper floor/);
  const report = env.calls.ws.find((m) => m.type.endsWith("/panel_error"));
  assert.equal(report.errors[0].where, "load");
  assert.equal(report.errors[0].version, "0.9.1");
  assert.equal(localStorage.getItem("simple_cover_plan_errors"), "[]");
  panel.remove();
});

test("status shows the sun card with selectable windows and the day preview", async () => {
  localStorage.clear();
  const env = setup({ states: { "sun.sun": { state: "above_horizon", attributes: { azimuth: 145, elevation: 9 } } } });
  const original = env.hass.callWS;
  env.hass.callWS = async (msg) => {
    if (msg.type.endsWith("/sun")) return { path: [[0, 0, -40], [480, 128, 0], [720, 180, 16], [960, 232, 0]], covers: { c1: { bearing: 180, range: 75, windows: [[500, 900]] } } };
    if (msg.type.endsWith("/day_plan")) return { now: 600, covers: { c1: [[[1140, 1440, 0, false, false]], []] } };
    return original(msg);
  };
  await tick(20);
  const { panel } = env;
  assert.ok($(panel, "svg.compass .sun-now"));
  assert.match($(panel, "main").textContent, /Upper floor: 08:20–15:00/);
  click(panel, "sun-toggle", { key: "g:g1" });
  assert.doesNotMatch($(panel, "main").textContent, /08:20–15:00/);
  const details = $(panel, 'details[data-open="timeline"]');
  details.open = true;
  details.dispatchEvent(new dom.window.Event("toggle"));
  await tick(20);
  assert.match($(panel, 'details[data-open="timeline"]').textContent, /Example 1/s);
  assert.equal($(panel, "h1").textContent.trim(), "SimpleCoverPlan");
  assert.equal($(panel, "h1 b").textContent, "CoverPlan");
});

test("day bars show one row per cover, switch days and toggle the test mode", async () => {
  localStorage.clear();
  const env = setup();
  const original = env.hass.callWS;
  const sent = [];
  env.hass.callWS = async (msg) => {
    sent.push(msg);
    if (msg.type.endsWith("/day_plan")) return { now: 600, covers: { c1: [[[0, 420, 0, false, true], [1140, 1440, null, false, false]], [[720, 780, 40, true, false]]] } };
    if (msg.type.endsWith("/sun")) return null;
    if (msg.type.endsWith("/test/set")) throw { error: { code: "boom" } };
    return original(msg);
  };
  await tick(20);
  const { panel } = env;
  const details = $(panel, 'details[data-open="timeline"]');
  details.open = true;
  details.dispatchEvent(new dom.window.Event("toggle"));
  await tick(20);
  assert.equal(panel.shadowRoot.querySelectorAll("button.bar-row").length, 1);
  assert.ok($(panel, "button.bar-row .seg.ve") && $(panel, "button.bar-row .seg.hand") && $(panel, "button.bar-row .nowline"));
  click(panel, "bar-pick", { id: "c1" });
  assert.match($(panel, 'details[data-open="timeline"]').textContent, /00:00–07:00 0 %/);
  click(panel, "bar-day", { day: "1" });
  assert.ok($(panel, "button.bar-row .seg.part") && !$(panel, "button.bar-row .nowline"));
  click(panel, "test-toggle");
  await tick(20);
  assert.ok(sent.some((m) => m.type.endsWith("/test/set") && m.enabled === true));
  assert.match($(panel, "main").parentNode.textContent, /boom/);
  assert.doesNotMatch($(panel, "main").parentNode.textContent, /object Object/);
  panel.remove();
});
