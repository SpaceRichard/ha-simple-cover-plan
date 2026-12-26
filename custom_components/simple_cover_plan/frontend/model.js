// Pure helpers for the panel: factories, path access and model edits. No DOM access.

// Display order of the day types in a schedule (the order of precedence is a different one).
export const DAY_TYPES = ["workday", "weekend", "away", "school_holidays", "public_holiday", "special_day"];
export const OPERATORS = ["=", "!=", "<", "<=", ">", ">="];
export const OPERATOR_LABELS = { "=": "=", "!=": "≠", "<": "<", "<=": "≤", ">": ">", ">=": "≥" };
export const DIRECTIONS = ["N", "NNO", "NO", "ONO", "O", "OSO", "SO", "SSO", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
export const SUN_EVENTS = ["sunrise", "sunset", "dawn", "dusk"];
export const PLAN_TYPES = ["schedule", "sun", "special", "protection"];
export const DEFAULT_PRIORITY = { schedule: 40, sun: 20, special: 60, protection: 90 };

export function uid(prefix) {
  return `${prefix}_${Math.random().toString(36).slice(2, 8)}`;
}

export function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

// ------------------------------------------------------------------ path access

export function getPath(object, path) {
  return path.split(".").reduce((node, key) => (node === undefined || node === null ? undefined : node[key]), object);
}

export function setPath(object, path, value) {
  const keys = path.split(".");
  const last = keys.pop();
  const parent = keys.reduce((node, key) => node[key], object);
  parent[last] = value;
}

export function deletePath(object, path) {
  const keys = path.split(".");
  const last = keys.pop();
  const parent = keys.reduce((node, key) => (node === undefined ? undefined : node[key]), object);
  if (parent) delete parent[last];
}

// -------------------------------------------------------------------- factories

export function newModel() {
  return { schema_version: 1, house: { drive_gap_s: 0, random_s: 0 }, covers: [], groups: [], plans: [], assignments: [] };
}

export function newCover(entity, name) {
  return { id: uid("cover"), entity, name: name || entity, view_range: 75, window_bottom: 80, window_top: 200, depth: 100, min_position: 0, min_delta: 10 };
}

export function newGroup(name) {
  return { id: uid("group"), name, members: [], drive_gap_s: 0, random_s: 0 };
}

export function newTimeRow(start = "19:00", end = "07:00") {
  return { start: { time: start }, end: { time: end } };
}

export function newPlan(type, name) {
  const base = { id: uid("plan"), name, type, default_priority: DEFAULT_PRIORITY[type] };
  switch (type) {
    case "schedule":
      return { ...base, position: 0, rows: { workday: newTimeRow() } };
    case "special":
      return { ...base, position: 100, date_start: [12, 1], date_end: [1, 6], row: newTimeRow("17:00", "21:00") };
    case "sun":
      return { ...base, season: null, conditions: [], combine: "all", mode: "computed", fixed_position: 50, min_position: 0, on_delay_min: 5, hold_min: 10, min_elevation: 3 };
    case "protection":
      return { ...base, conditions: [newCondition()], combine: "all", effect: { kind: "position", position: 0 }, hold_min: 0, breaks_pause: true, on_sensor_failure: "triggered" };
    default:
      throw new Error(`Unknown plan type: ${type}`);
  }
}

export function newCondition(sensor = "", op = ">=", value = 0) {
  return { sensor, op, value };
}

export function newAssignment(target, planId) {
  return { id: uid("assign"), target: { kind: target.kind, id: target.id || "" }, plan_id: planId, slot: null, priority: null };
}

// -------------------------------------------------------------------- model edits

export function removeCover(model, coverId) {
  model.covers = model.covers.filter((c) => c.id !== coverId);
  for (const group of model.groups) group.members = group.members.filter((m) => m !== coverId);
  model.assignments = model.assignments.filter((a) => !(a.target.kind === "cover" && a.target.id === coverId));
}

export function removeGroup(model, groupId) {
  model.groups = model.groups.filter((g) => g.id !== groupId);
  model.assignments = model.assignments.filter((a) => !(a.target.kind === "group" && a.target.id === groupId));
}

export function removePlan(model, planId) {
  model.plans = model.plans.filter((p) => p.id !== planId);
  model.assignments = model.assignments.filter((a) => a.plan_id !== planId);
}

export function setMember(model, groupId, coverId, on) {
  const group = model.groups.find((g) => g.id === groupId);
  if (!group) return;
  const has = group.members.includes(coverId);
  if (on && !has) group.members.push(coverId);
  if (!on && has) group.members = group.members.filter((m) => m !== coverId);
}

export function moveMember(model, groupId, index, delta) {
  const group = model.groups.find((g) => g.id === groupId);
  const target = index + delta;
  if (!group || target < 0 || target >= group.members.length) return false;
  [group.members[index], group.members[target]] = [group.members[target], group.members[index]];
  return true;
}

export function assignmentsFor(model, target) {
  return model.assignments.filter((a) => a.target.kind === target.kind && (a.target.id || "") === (target.id || ""));
}

export function effectivePriority(model, assignment) {
  if (assignment.priority !== null && assignment.priority !== undefined) return assignment.priority;
  const plan = model.plans.find((p) => p.id === assignment.plan_id);
  return plan ? plan.default_priority : 0;
}

export function sortedAssignments(model, target) {
  return assignmentsFor(model, target)
    .map((a, index) => ({ a, index }))
    .sort((x, y) => effectivePriority(model, y.a) - effectivePriority(model, x.a) || x.index - y.index)
    .map((x) => x.a);
}

// direction -1: higher priority, +1: lower priority
export function moveAssignment(model, target, assignmentId, direction) {
  const list = sortedAssignments(model, target);
  const position = list.findIndex((a) => a.id === assignmentId);
  const neighbour = list[position + direction];
  if (position < 0 || !neighbour) return false;
  const moved = list[position];
  const mine = effectivePriority(model, moved);
  const theirs = effectivePriority(model, neighbour);
  if (mine === theirs) {
    moved.priority = direction < 0 ? theirs + 1 : theirs - 1;
  } else {
    moved.priority = theirs;
    neighbour.priority = mine;
  }
  return true;
}

export function coverLabel(cover) {
  return cover.name || cover.entity;
}

export function newDayEntry(type) {
  return { id: uid("day"), name: "", type, month: 1, day: 1, year: null };
}

// Groups in order; every cover appears once, in the first group it belongs to. Covers without a group come last.
export function coversByGroup(model) {
  const used = new Set();
  const sections = [];
  for (const group of model.groups) {
    const covers = group.members.map((id) => model.covers.find((c) => c.id === id)).filter((c) => c && !used.has(c.id));
    covers.forEach((c) => used.add(c.id));
    sections.push({ group, covers });
  }
  const loose = model.covers.filter((c) => !used.has(c.id));
  if (loose.length) sections.push({ group: null, covers: loose });
  return sections;
}

export function groupsOf(model, coverId) {
  return model.groups.filter((g) => g.members.includes(coverId));
}

const pad = (n) => String(n).padStart(2, "0");

// "HH:MM" of an ISO timestamp as written (no time zone conversion).
export function hhmm(iso) {
  return iso ? iso.slice(11, 16) : null;
}

// Resolve a time spec to "HH:MM" for display. `sun` maps event names to ISO timestamps of today.
// Returns { base, result, from, to } (base only for sun events, from/to only with a random part).
export function describeSpec(spec, sun) {
  if (!spec) return null;
  const toMin = (value) => {
    const [h, m] = value.split(":").map(Number);
    return h * 60 + m;
  };
  let base = null;
  let minutes;
  if (spec.time !== undefined) {
    minutes = toMin(spec.time);
  } else {
    base = hhmm(sun?.[spec.sun]);
    if (!base) return null;
    minutes = toMin(base) + (spec.offset || 0);
  }
  const clamp = (value) => {
    if (base && spec.earliest) value = Math.max(value, toMin(spec.earliest));
    if (base && spec.latest) value = Math.min(value, toMin(spec.latest));
    return ((value % 1440) + 1440) % 1440;
  };
  const text = (value) => `${pad(Math.floor(value / 60))}:${pad(value % 60)}`;
  const info = { result: text(clamp(minutes)) };
  if (base) info.base = base;
  if (spec.random) {
    info.from = text(clamp(minutes - spec.random));
    info.to = text(clamp(minutes + spec.random));
  }
  return info;
}

// ------------------------------------------------------------------ plans and covers

export function duplicatePlan(model, planId, suffix) {
  const plan = model.plans.find((p) => p.id === planId);
  if (!plan) return null;
  const copy = structuredClone(plan);
  copy.id = uid("plan");
  copy.name = `${plan.name}${suffix}`;
  model.plans.splice(model.plans.indexOf(plan) + 1, 0, copy);
  return copy;
}

// Position choices from open (100) down to closed (0), in the given step.
export function positionSteps(step) {
  const values = [];
  for (let v = 100; v >= 0; v -= step) values.push(v);
  return values;
}

export function sortCovers(covers, mode, label = coverLabel) {
  const list = [...covers];
  if (mode === "alpha") return list.sort((a, b) => label(a).localeCompare(label(b)));
  if (mode === "orientation") {
    const rank = (c) => (c.orientation ? DIRECTIONS.indexOf(c.orientation) : 99);
    return list.sort((a, b) => rank(a) - rank(b) || label(a).localeCompare(label(b)));
  }
  return list; // "order": keep the driving order (group member order)
}

// -------------------------------------------------------------- conditions (client side)

export function compareValues(value, op, target) {
  const left = Number(value);
  const right = Number(target);
  if (value !== "" && target !== "" && Number.isFinite(left) && Number.isFinite(right)) {
    return { "=": left === right, "!=": left !== right, "<": left < right, "<=": left <= right, ">": left > right, ">=": left >= right }[op];
  }
  if (op === "=") return String(value) === String(target);
  if (op === "!=") return String(value) !== String(target);
  return false;
}

// Next date on which a season (list of [month, day] pairs) starts, if today is outside of it.
export function nextSeasonStart(season, today) {
  if (!season) return null;
  const md = (d) => d.getMonth() * 100 + d.getDate();
  const start = (season[0][0] - 1) * 100 + season[0][1];
  const end = (season[1][0] - 1) * 100 + season[1][1];
  const now = md(today);
  const inside = start <= end ? now >= start && now <= end : now >= start || now <= end;
  if (inside) return null;
  let year = today.getFullYear();
  let date = new Date(year, season[0][0] - 1, season[0][1]);
  if (date <= today) date = new Date(year + 1, season[0][0] - 1, season[0][1]);
  return date;
}

// State of a sun plan's release: { state: "always"|"now"|"season"|"conditions", date, conditions }.
export function releaseInfo(plan, states, today) {
  const conditions = (plan.conditions || []).filter((c) => c.sensor).map((c) => {
    const state = states?.[c.sensor];
    const known = state && !["unavailable", "unknown"].includes(state.state);
    return { condition: c, met: known ? compareValues(state.state, c.op, c.value) : false, current: known ? `${state.state} ${state.attributes?.unit_of_measurement || ""}`.trim() : null };
  });
  const date = nextSeasonStart(plan.season, today);
  const met = !conditions.length || (plan.combine === "any" ? conditions.some((c) => c.met) : conditions.every((c) => c.met));
  if (!plan.season && !conditions.length) return { state: "always", date: null, conditions };
  if (date) return { state: "season", date, conditions };
  return { state: met ? "now" : "conditions", date: null, conditions };
}

// Add an assignment. Older ones with the same priority move up, so the first one stays ahead.
export function addAssignment(model, target, planId) {
  const assignment = newAssignment(target, planId);
  let taken = effectivePriority(model, assignment);
  const older = sortedAssignments(model, target).reverse().filter((a) => effectivePriority(model, a) >= taken);
  for (const other of older) {
    if (effectivePriority(model, other) <= taken) other.priority = taken + 1;
    taken = effectivePriority(model, other);
  }
  model.assignments.push(assignment);
  return assignment;
}
