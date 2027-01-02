// SimpleCoverPlan configuration panel. One web component, no build step, no dependencies.
import { STATE_NAMES, directionName, translate } from "./i18n.js?v=0.9.1";
import * as M from "./model.js?v=0.9.1";
import { skylightSketch, windowSketch } from "./sketches.js?v=0.9.1";
import { COLORS, compass, dayChart } from "./sun.js?v=0.9.1";

const TABS = ["status", "covers", "groups", "plans", "priorities", "settings", "help"];
const STATUS_REFRESH_MS = 15000;
const SAVE_DELAY_MS = 400;
const LIVE_THROTTLE_MS = 1000;
const ICON_URL = new URL("./icon.png?v=0.9.1", import.meta.url).href;
const SORT_KEY = "simple_cover_plan_cover_sort";
const SUN_KEY = "simple_cover_plan_sun"; // what the sun card shows
const ERROR_KEY = "simple_cover_plan_errors"; // errors that could not be sent yet
const PANEL_VERSION = "0.9.1";
const RETRY_MS = [2000, 5000, 10000, 30000];
const REPEAT_MS = 60000; // the same error is reported once a minute at most
const SENSOR_PREFIXES = ["sensor.", "binary_sensor.", "input_boolean.", "input_number.", "input_select.", "weather."];
const CLASS_ORDER = ["temperature", "illuminance", "wind_speed", "humidity", "precipitation", "precipitation_intensity"];

// Home Assistant rejects with numbers, {code, message}, {error: {...}} or {body: {...}}.
function errorText(err) {
  if (typeof err === "number") return `connection error ${err}`;
  const parts = [err?.message, err?.error?.message, err?.body?.message, err?.body, err?.code, err?.error?.code, err?.error, err];
  const text = parts.find((v) => (typeof v === "string" && v) || typeof v === "number");
  if (text !== undefined) return String(text);
  try {
    return JSON.stringify(err) ?? "unknown error";
  } catch {
    return String(err);
  }
}

// Same list as PANEL_ICONS in const.py (a test compares them).
const SIDEBAR_ICONS = ["mdi:blinds", "mdi:blinds-horizontal", "mdi:window-shutter", "mdi:window-shutter-settings", "mdi:roller-shade", "mdi:curtains", "mdi:sun-clock", "mdi:home-clock"];

// Changing the sidebar entry makes Home Assistant build the panel anew: go back to the settings then.
let returnToSettings = 0;

const STYLE = `
.chip.on[data-action="panel-icon"] { border-color: var(--primary-color, #03a9f4); background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
.fields2 select, .field select { max-width:100%; text-overflow:ellipsis; }
.bar-row { display:grid; grid-template-columns:minmax(0,104px) minmax(0,1fr); gap:8px; align-items:center; width:100%; border:0; background:transparent; color:inherit; font:inherit; font-size:13px; padding:3px 0; text-align:left; cursor:pointer; }
.bar-name { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.bar { position:relative; display:block; height:14px; border-radius:3px; overflow:hidden; background: var(--secondary-background-color, #eee); }
.seg { position:absolute; top:0; bottom:0; box-sizing:border-box; background: var(--primary-color, #03a9f4); }
.seg.part { opacity:.45; }
.seg.hand { background: repeating-linear-gradient(135deg, var(--primary-color, #03a9f4) 0 3px, transparent 3px 6px); }
.seg.vs { border-left:2px dashed var(--primary-text-color, #000); }
.seg.ve { border-right:2px dashed var(--primary-text-color, #000); }
.nowline { position:absolute; top:0; bottom:0; width:2px; background: var(--error-color, #db4437); }
.legend { display:flex; flex-wrap:wrap; gap:4px 12px; font-size:12px; color: var(--secondary-text-color); margin:8px 0; }
.legend i { display:inline-block; position:static; width:10px; height:10px; margin-right:4px; }
:host { display:block; font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); color: var(--primary-text-color); background: var(--primary-background-color); min-height:100vh; box-sizing:border-box; }
header { display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; padding:12px 16px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); position:sticky; top:0; z-index:2; }
h1 b { font-weight:700; }
h1 { font-size:20px; margin:0; font-weight:300; display:flex; align-items:center; gap:8px; }
.logo { width:32px; height:32px; }
.row.top { align-items:flex-start; }
button.fold { background:none; border:0; color:inherit; font:inherit; font-size:16px; font-weight:500; cursor:pointer; text-align:left; padding:0; }
nav { display:flex; flex-wrap:wrap; gap:4px; }
nav button { background:transparent; color:inherit; border:0; border-bottom:2px solid transparent; padding:6px 10px; cursor:pointer; font-size:14px; }
nav button.active { border-bottom-color: currentColor; font-weight:600; }
#banner { margin:0 16px; }
.banner { padding:8px 12px; border-radius:6px; margin-top:12px; font-size:14px; }
.banner.ok { background: var(--success-color, #2e7d32); color:#fff; }
.banner.error { background: var(--error-color, #c62828); color:#fff; }
main { padding:16px; width:100%; box-sizing:border-box; }
.cols { display:grid; grid-template-columns:minmax(260px,1fr) 2fr; gap:16px; align-items:start; }
.max3 { display:grid; grid-template-columns:repeat(auto-fit,minmax(max(300px, calc((100% - 32px) / 3)),1fr)); gap:16px; align-items:start; }
.max2 { display:grid; grid-template-columns:repeat(auto-fit,minmax(max(340px, calc((100% - 16px) / 2)),1fr)); gap:16px; align-items:start; }
.entry { border-top:1px solid var(--divider-color, #ddd); padding:6px 0; }
.entry:first-child { border-top:0; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { text-align:left; padding:3px 6px; border-bottom:1px solid var(--divider-color, #ddd); }
details.hint summary { list-style:none; color: var(--primary-color); width:max-content; }
details.hint ha-icon { display:none; }
h2.group { font-size:18px; margin:16px 0 8px; font-weight:500; }
ha-icon { --mdc-icon-size:20px; vertical-align:middle; margin-right:4px; }
@media (max-width: 800px) { .cols { grid-template-columns:1fr; } }
.card { background: var(--card-background-color, #fff); border-radius:8px; box-shadow: var(--ha-card-box-shadow, 0 1px 3px rgba(0,0,0,.2)); padding:12px 16px; margin-bottom:12px; }
.card h2 { font-size:16px; margin:0 0 8px; font-weight:500; }
.card h3 { font-size:14px; margin:0 0 6px; font-weight:600; color: var(--secondary-text-color); text-transform:uppercase; letter-spacing:.04em; }
.row { display:flex; flex-wrap:wrap; align-items:center; gap:8px; padding:6px 0; border-top:1px solid var(--divider-color, #ddd); }
.row:first-child { border-top:0; }
.grow { flex:1; min-width:140px; }
.muted { color: var(--secondary-text-color); font-size:13px; }
.badge { display:inline-block; padding:1px 8px; border-radius:10px; font-size:12px; background: var(--secondary-background-color, #eee); color: var(--primary-text-color); }
.badge.warn { background: var(--warning-color, #f9a825); color:#000; }
.badge.err { background: var(--error-color, #c62828); color:#fff; }
.badge.info { background: var(--primary-color); color:#fff; }
.field { display:flex; flex-direction:column; gap:2px; font-size:13px; color: var(--secondary-text-color); min-width:120px; }
.fields { display:flex; flex-wrap:wrap; gap:8px 16px; margin:8px 0; align-items:flex-end; }
.fields2 { display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:8px 16px; margin:8px 0; align-items:end; }
.fields2 .field input, .fields2 .field select { width:100%; box-sizing:border-box; }
input, select { font:inherit; padding:6px 8px; border:1px solid var(--divider-color, #bbb); border-radius:6px; background: var(--card-background-color, #fff); color: var(--primary-text-color); }
input[type=number] { width:90px; }
input[type=checkbox] { width:auto; }
button.action { font:inherit; padding:6px 12px; border-radius:6px; border:1px solid var(--primary-color); background: var(--primary-color); color:#fff; cursor:pointer; }
button.action.secondary { background:transparent; color: var(--primary-color); }
button.action.danger { border-color: var(--error-color, #c62828); background: var(--error-color, #c62828); }
button.small { padding:2px 8px; }
details { margin:6px 0; }
summary { cursor:pointer; font-weight:500; }
details.section > summary { font-size:16px; padding:6px 0; }
ul.chain { margin:6px 0 0; padding-left:18px; font-size:13px; }
.timespec { margin:6px 0 10px; }
.timespec .controls { display:flex; flex-wrap:wrap; gap:8px; align-items:flex-end; }
.ifthen { display:grid; grid-template-columns:minmax(0,2fr) minmax(0,1fr); gap:16px; margin:8px 0; }
.ifthen > div { border-radius:8px; padding:8px 12px; background: var(--secondary-background-color, #f4f4f4); }
@media (max-width: 700px) { .ifthen { grid-template-columns:1fr; } }
.preview { margin:6px 0; font-size:13px; color: var(--primary-color); }
.help p { margin:4px 0; line-height:1.4; }
.help ol { padding-left:20px; line-height:1.4; }
.sketch { display:block; width:100%; max-width:440px; margin:0 auto; }
.weekdays { display:flex; flex-wrap:wrap; gap:12px; }
.manual { display:flex; flex-wrap:wrap; align-items:center; gap:8px; padding:4px 0; }
button.action:disabled { opacity:.45; cursor:default; }
[hidden] { display:none !important; }
button.icon ha-icon { margin:0; }
button.icon { min-width:40px; }
.chips { display:flex; flex-wrap:wrap; gap:6px; margin:8px 0; }
button.chip { font:inherit; font-size:13px; border:1px solid var(--divider-color, #bbb); border-radius:14px; padding:2px 10px; background:transparent; color: var(--secondary-text-color); cursor:pointer; }
button.chip.on { color: var(--primary-text-color); border-width:2px; }
.compass, .daychart { display:block; width:100%; max-width:380px; margin:0 auto; color: var(--secondary-text-color); }
summary.title { font-size:16px; }
`;

export class SimpleCoverPlanPanel extends HTMLElement {
  constructor() {
    super();
    this._hass = null;
    this._tab = Date.now() < returnToSettings ? "settings" : "status";
    returnToSettings = 0;
    this._model = null;
    this._settings = null;
    this._status = null;
    this._preview = null;
    this._effective = {};
    this._open = new Set();
    this._collapsed = new Set();
    this._confirm = null;
    this._dirty = { model: false, settings: false };
    this._settingsRev = 0; // counts local edits of the settings, to ignore stale reloads
    this._saveTimer = null;
    this._bannerTimer = null;
    this._bannerMs = 5000;
    this._statusAt = 0;
    this._liveAt = 0;
    this._timer = null;
    this._error = null;
    this._retryTimer = null;
    this._retries = 0;
    this._reported = new Map();
    this._manualCover = "";
    this._manualPos = {};
    this._sun = null;
    this._sunDay = "";
    this._dayPlan = null;
    this._barDay = 0; // 0 today, 1 tomorrow
    this._barPick = null; // cover whose times are shown
    this._sunPick = this._readSunPick();
    this._sort = this._readSort();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("change", (event) => this._onChange(event));
    this.shadowRoot.addEventListener("click", (event) => this._onClick(event));
    this.shadowRoot.addEventListener("toggle", (event) => this._onToggle(event), true);
  }

  // ----------------------------------------------------------------- HA contract

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._renderShell();
      this._load();
      return;
    }
    if (Date.now() - this._liveAt > LIVE_THROTTLE_MS) this._fillLive();
    if (this._tab === "status" && Date.now() - this._statusAt > STATUS_REFRESH_MS) this._refreshStatus();
  }

  get hass() {
    return this._hass;
  }

  set narrow(value) {
    this._narrow = value;
  }

  set route(value) {
    this._route = value;
  }

  set panel(value) {
    this._panel = value;
  }

  connectedCallback() {
    this._timer = setInterval(() => {
      if (this._hass && ["status", "covers"].includes(this._tab)) this._refreshStatus();
    }, STATUS_REFRESH_MS);
    if (this._hass && this._error) this._load();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    clearTimeout(this._bannerTimer);
    clearTimeout(this._retryTimer);
    this._timer = null;
  }

  // ------------------------------------------------------------------- utilities

  _t(key, params) {
    return translate(this._hass?.language, key, params);
  }

  _lang() {
    return this._hass?.language || "en";
  }

  _states() {
    return this._hass?.states || {};
  }

  _entityIds(prefixes) {
    return Object.keys(this._states()).filter((id) => prefixes.some((p) => id.startsWith(p))).sort();
  }

  _name(entity) {
    return this._states()[entity]?.attributes?.friendly_name || entity;
  }

  _readSort() {
    try {
      return globalThis.localStorage?.getItem(SORT_KEY) || "order";
    } catch {
      return "order";
    }
  }

  _writeSort(value) {
    try {
      globalThis.localStorage?.setItem(SORT_KEY, value);
    } catch {
      /* the preference is optional */
    }
  }

  _banner(kind, text) {
    const element = this.shadowRoot.getElementById("banner");
    clearTimeout(this._bannerTimer);
    if (element) element.innerHTML = text ? `<div class="banner ${kind}">${M.esc(text)}</div>` : "";
    if (text && kind === "ok") {
      this._bannerTimer = setTimeout(() => {
        const el = this.shadowRoot.getElementById("banner");
        if (el) el.innerHTML = "";
      }, this._bannerMs);
    }
  }

  _resolve(path) {
    if (path.startsWith("s.")) return [this._settings.options, path.slice(2), "settings"];
    return [this._model, path, "model"];
  }

  _fmtDateTime(iso) {
    const day = new Intl.DateTimeFormat(this._lang(), { weekday: "short", day: "2-digit", month: "2-digit" }).format(new Date(`${iso.slice(0, 10)}T12:00:00`));
    return `${day} ${M.hhmm(iso)}`;
  }

  // --------------------------------------------------------------- data handling

  async _load() {
    clearTimeout(this._retryTimer);
    try {
      const model = await this._hass.callWS({ type: "simple_cover_plan/model/get" });
      const settings = await this._hass.callWS({ type: "simple_cover_plan/settings/get" });
      this._model = model;
      this._settings = settings;
      this._error = null;
      this._retries = 0;
    } catch (err) {
      this._error = this._report("load", err);
      const delay = RETRY_MS[Math.min(this._retries, RETRY_MS.length - 1)];
      this._retries += 1;
      this._retryTimer = setTimeout(() => this._load(), delay);
      this._render();
      return;
    }
    await this._refreshStatus(false);
    await this._refreshPreview(false);
    this._render();
    this._flushErrors();
  }

  _storedErrors() {
    try {
      const list = JSON.parse(globalThis.localStorage?.getItem(ERROR_KEY) || "[]");
      return Array.isArray(list) ? list : [];
    } catch {
      return this._queue || [];
    }
  }

  _storeErrors(list) {
    this._queue = list;
    try {
      globalThis.localStorage?.setItem(ERROR_KEY, JSON.stringify(list));
    } catch {
      /* kept in memory only */
    }
  }

  // Remember an error for the debug log of the integration and try to send it. Returns the text.
  _report(where, err) {
    const message = errorText(err);
    const key = `${where}|${message}`;
    const now = Date.now();
    if (now - (this._reported.get(key) || 0) >= REPEAT_MS) {
      this._reported.set(key, now);
      const entry = {
        at: new Date().toISOString(),
        where,
        tab: this._tab,
        message: String(message).slice(0, 500),
        version: PANEL_VERSION,
        browser: String(globalThis.window?.navigator?.userAgent || "unknown").slice(0, 300),
      };
      this._storeErrors([...this._storedErrors(), entry].slice(-20));
      if (where !== "load") this._flushErrors();
    }
    return message;
  }

  async _flushErrors() {
    if (this._flushing) return;
    const errors = this._storedErrors();
    if (!errors.length) return;
    this._flushing = true;
    try {
      await this._hass.callWS({ type: "simple_cover_plan/panel_error", errors });
      this._storeErrors(this._storedErrors().slice(errors.length));
    } catch {
      /* sent again after the next successful request */
    }
    this._flushing = false;
  }

  async _reloadSettings() {
    const rev = this._settingsRev;
    try {
      const fresh = await this._hass.callWS({ type: "simple_cover_plan/settings/get" });
      // Never overwrite local edits (or edits made while this request was running): keep the edited
      // options and only refresh the read-only parts.
      if (rev !== this._settingsRev || this._dirty.settings || this._saveTimer) {
        this._settings.holidays = fresh.holidays;
        this._settings.holiday_list = fresh.holiday_list;
        this._settings.state_codes = fresh.state_codes;
      } else {
        this._settings = fresh;
      }
      if (this._tab === "settings") this._render();
    } catch (err) {
      this._report("settings", err); // keep the previous settings
    }
  }

  async _refreshStatus(render = true) {
    this._statusAt = Date.now();
    try {
      this._status = await this._hass.callWS({ type: "simple_cover_plan/status" });
      this._flushErrors();
    } catch (err) {
      this._report("status", err); // keep the previous status
    }
    this._statusAt = Date.now();
    if (this._tab === "status") await this._refreshExtras();
    if (!render) return;
    // Do not re-render under a choice the user is just making.
    if (this._tab === "status" && !this.shadowRoot.activeElement?.dataset?.manual) this._render();
    else this._fillManual();
  }

  // Sun card and day preview of the status tab.
  async _refreshExtras() {
    const today = new Date().toDateString();
    try {
      if (!this._sun || this._sunDay !== today) {
        const sun = await this._hass.callWS({ type: "simple_cover_plan/sun" });
        this._sun = sun?.path ? sun : null;
        this._sunDay = today;
      }
      if (this._open.has("timeline")) {
        const plan = await this._hass.callWS({ type: "simple_cover_plan/day_plan" });
        this._dayPlan = plan?.covers ? plan : null;
      }
    } catch (err) {
      this._report("sun", err);
    }
  }

  async _refreshPreview(fill = true) {
    try {
      this._preview = await this._hass.callWS({ type: "simple_cover_plan/preview" });
    } catch (err) {
      this._report("preview", err); // keep the previous preview
    }
    if (fill) this._fillDynamic();
  }

  async _loadEffective(coverId) {
    try {
      this._effective[coverId] = await this._hass.callWS({ type: "simple_cover_plan/effective", cover_id: coverId });
    } catch (err) {
      this._report("effective", err);
      delete this._effective[coverId];
    }
    this._render();
  }

  _scheduleSave(root) {
    this._dirty[root] = true;
    if (root === "settings") this._settingsRev += 1;
    clearTimeout(this._saveTimer);
    this._saveTimer = setTimeout(() => this.saveNow(), SAVE_DELAY_MS);
  }

  _changed(root = "model") {
    this._render();
    this._scheduleSave(root);
  }

  async saveNow() {
    clearTimeout(this._saveTimer);
    this._saveTimer = null;
    const dirty = { ...this._dirty };
    this._dirty = { model: false, settings: false };
    // Take the payloads before the first await: a reload may replace the objects in between.
    const model = this._model;
    const options = this._settings.options;
    try {
      if (dirty.model) await this._hass.callWS({ type: "simple_cover_plan/model/save", model });
      if (dirty.settings) await this._hass.callWS({ type: "simple_cover_plan/settings/save", options });
      this._banner("ok", this._t("common.saved"));
      this._sun = null; // orientations may have changed
      setTimeout(() => {
        this._refreshStatus();
        this._refreshPreview();
        if (this._tab === "priorities") for (const id of Object.keys(this._effective)) this._loadEffective(id);
      }, 800);
    } catch (err) {
      this._dirty = { model: this._dirty.model || dirty.model, settings: this._dirty.settings || dirty.settings };
      this._banner("error", this._t("common.error", { message: this._report("save", err) }));
    }
  }

  // --------------------------------------------------------------------- events

  _onToggle(event) {
    const key = event.target?.dataset?.open;
    if (!key) return;
    if (key.startsWith("cg:")) {
      if (event.target.open) this._collapsed.delete(key);
      else this._collapsed.add(key);
    } else if (event.target.open) {
      const fresh = !this._open.has(key);
      this._open.add(key);
      if (key === "timeline" && fresh) this._refreshStatus();
    } else this._open.delete(key);
  }

  _onChange(event) {
    const el = event.target;
    if (el.dataset.manual) return this._manualChange(el);
    const custom = el.dataset.change;
    if (custom) return this._customChange(custom, el);
    const path = el.dataset.path;
    if (!path || !this._model) return;
    if (path.startsWith("s.panel_")) returnToSettings = Date.now() + 15000;
    const [obj, rel, root] = this._resolve(path);
    const kind = el.dataset.kind || "str";
    if (kind === "timekind") {
      const specs = { sun: { sun: "sunset", offset: 0 }, time: { time: "19:00" }, none: null };
      M.setPath(obj, rel, specs[el.value]);
      return this._changed(root);
    }
    if (kind === "effect-kind") {
      const effects = { position: { kind: "position", position: 0 }, hold: { kind: "hold" }, limit: { kind: "limit", min_position: 10 } };
      M.setPath(obj, rel, effects[el.value]);
      return this._changed(root);
    }
    const raw = el.type === "checkbox" ? el.checked : el.value;
    switch (kind) {
      case "bool":
        M.setPath(obj, rel, Boolean(raw));
        break;
      case "int":
      case "float": {
        const number = kind === "int" ? parseInt(raw, 10) : parseFloat(raw);
        if (Number.isNaN(number)) return;
        M.setPath(obj, rel, number);
        break;
      }
      case "optnum":
      case "optint":
        if (raw === "") M.setPath(obj, rel, null);
        else M.setPath(obj, rel, kind === "optint" ? parseInt(raw, 10) : parseFloat(raw));
        break;
      case "delint": {
        const number = parseInt(raw, 10);
        if (Number.isNaN(number) || number === 0) M.deletePath(obj, rel);
        else M.setPath(obj, rel, number);
        break;
      }
      case "condvalue": {
        const number = Number(raw);
        M.setPath(obj, rel, raw.trim() !== "" && Number.isFinite(number) ? number : raw);
        break;
      }
      case "optstr":
        if (raw === "") M.deletePath(obj, rel);
        else M.setPath(obj, rel, raw);
        break;
      case "nullstr":
        M.setPath(obj, rel, raw === "" ? null : raw);
        break;
      default:
        M.setPath(obj, rel, raw);
    }
    if (el.dataset.rerender) return this._changed(root);
    this._fillDynamic();
    this._scheduleSave(root);
  }

  _customChange(name, el) {
    const model = this._model;
    const d = el.dataset;
    let root = "model";
    switch (name) {
      case "sort":
        this._sort = el.value;
        this._writeSort(el.value);
        return this._render();
      case "toggle-member":
        M.setMember(model, d.group, d.cover, el.checked);
        break;
      case "toggle-row": {
        const plan = model.plans[Number(d.plan)];
        if (el.checked) plan.rows[d.day] = M.newTimeRow();
        else delete plan.rows[d.day];
        break;
      }
      case "toggle-season": {
        const plan = model.plans[Number(d.plan)];
        plan.season = el.checked ? [[4, 1], [9, 30]] : null;
        break;
      }
      case "assign-plan": {
        const assignment = model.assignments.find((a) => a.id === d.id);
        if (el.value === "") {
          assignment.plan_id = null;
          assignment.slot = "schedule";
        } else {
          assignment.plan_id = el.value;
          assignment.slot = null;
        }
        break;
      }
      case "toggle-weekend": {
        const days = new Set(this._settings.options.weekend_days || []);
        if (el.checked) days.add(Number(d.day));
        else days.delete(Number(d.day));
        this._settings.options.weekend_days = [...days].sort();
        root = "settings";
        break;
      }
      case "entry-repeat": {
        const entry = this._settings.options.day_entries[Number(d.index)];
        entry.year = el.value === "once" ? new Date().getFullYear() : null;
        root = "settings";
        break;
      }
      case "stage-mode": {
        const plan = model.plans[Number(d.plan)];
        const position = plan.stage?.position ?? 30;
        plan.stage = el.value === "none" ? null : el.value === "time" ? { position, time: "09:00" } : { position, minutes: 30 };
        break;
      }
      case "plan-type": {
        const help = this.shadowRoot.getElementById("type-help");
        if (help) help.textContent = this._t(`plans.type_help.${el.value}`);
        return;
      }
      default:
        return;
    }
    this._changed(root);
  }

  _onClick(event) {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    try {
      this._act(button.dataset.action, button.dataset, button);
    } catch (err) {
      this._banner("error", this._t("common.error", { message: this._report(`action ${button.dataset.action}`, err) }));
    }
  }

  _confirmed(key) {
    if (this._confirm === key) {
      this._confirm = null;
      return true;
    }
    this._confirm = key;
    this._render();
    return false;
  }

  _value(id) {
    return this.shadowRoot.getElementById(id)?.value ?? "";
  }

  _service(service, data) {
    Promise.resolve(this._hass.callService("simple_cover_plan", service, data)).catch((err) =>
      this._banner("error", this._t("common.error", { message: this._report(`service ${service}`, err) })),
    );
    setTimeout(() => this._refreshStatus(), 1000);
  }

  _act(action, d, button) {
    const model = this._model;
    let root = "model";
    switch (action) {
      case "tab":
        this._tab = d.tab;
        this._confirm = null;
        this._render();
        if (d.tab === "status" || d.tab === "covers") this._refreshStatus();
        if (d.tab === "plans") this._refreshPreview();
        if (d.tab === "settings") this._reloadSettings();
        return;
      case "fold-group": {
        const key = `sg:${d.id}`;
        if (this._collapsed.has(key)) this._collapsed.delete(key);
        else this._collapsed.add(key);
        return this._render();
      }
      case "refresh":
        return this._refreshStatus();
      case "reload":
        this._error = null;
        this._retries = 0;
        this._render();
        return this._load();
      case "sun-toggle": {
        const picked = new Set(this._sunSelection());
        if (picked.has(d.key)) picked.delete(d.key);
        else picked.add(d.key);
        this._sunPick = [...picked];
        try {
          globalThis.localStorage?.setItem(SUN_KEY, JSON.stringify(this._sunPick));
        } catch {
          /* the preference is optional */
        }
        return this._render();
      }
      case "manual-drive":
        return this._manual("drive", d, d.position ?? this._manualPosition(d.key));
      case "manual-stop":
        return this._manual("stop", d);
      case "pause":
        return this._service("pause", { entity_id: [d.entity], until_plan_change: true });
      case "resume":
        return this._service("resume", { entity_id: [d.entity] });
      case "group-pause":
        return this._service("pause", { group: d.group, until_plan_change: true });
      case "group-off":
        return this._service("pause", { group: d.group, until_plan_change: false });
      case "group-resume":
        return this._service("resume", { group: d.group });
      case "bar-day":
        this._barDay = Number(d.day);
        return this._render();
      case "bar-pick":
        this._barPick = d.id;
        return this._render();
      case "test-toggle":
        this._hass
          .callWS({ type: "simple_cover_plan/test/set", enabled: d.enabled === "true" })
          .then(() => this._refreshStatus())
          .catch((err) => this._banner("error", this._t("common.error", { message: this._report("test mode", err) })));
        return;
      case "panel-icon":
        returnToSettings = Date.now() + 15000;
        this._settings.options.panel_icon = d.icon;
        this._changed("settings");
        return this._render();
      case "house-toggle":
        this._hass.callWS({ type: "simple_cover_plan/house/set", enabled: d.enabled === "true" }).then(() => this._refreshStatus());
        return;
      case "refresh-holidays":
        this._hass.callService("simple_cover_plan", "refresh_holidays", {});
        return void setTimeout(() => this._reloadSettings(), 2500);
      case "add-cover": {
        const entity = this._value("add-cover");
        if (!entity) return;
        const cover = M.newCover(entity, this._states()[entity]?.attributes?.friendly_name);
        model.covers.push(cover);
        const groupId = this._value("add-cover-group");
        if (groupId) M.setMember(model, groupId, cover.id, true);
        this._open.add(`cover:${cover.id}`);
        break;
      }
      case "delete-cover":
        if (!this._confirmed(`cover:${d.id}`)) return;
        M.removeCover(model, d.id);
        break;
      case "add-group": {
        const name = this._value("new-group-name").trim();
        if (!name) return;
        const group = M.newGroup(name);
        model.groups.push(group);
        this._open.add(`group:${group.id}`);
        break;
      }
      case "delete-group":
        if (!this._confirmed(`group:${d.id}`)) return;
        M.removeGroup(model, d.id);
        break;
      case "member-up":
        if (!M.moveMember(model, d.group, Number(d.index), -1)) return;
        break;
      case "member-down":
        if (!M.moveMember(model, d.group, Number(d.index), 1)) return;
        break;
      case "member-remove":
        M.setMember(model, d.group, d.cover, false);
        break;
      case "add-member": {
        const coverId = this._value(`add-member-${d.group}`);
        if (!coverId) return;
        M.setMember(model, d.group, coverId, true);
        break;
      }
      case "add-plan": {
        const type = this._value("new-plan-type") || "schedule";
        const name = this._value("new-plan-name").trim() || this._t(`plans.type.${type}`);
        const plan = M.newPlan(type, name);
        model.plans.push(plan);
        this._open.add(`plan:${plan.id}`);
        break;
      }
      case "duplicate-plan": {
        const copy = M.duplicatePlan(model, d.id, this._t("plans.copy_suffix"));
        if (!copy) return;
        this._open.add(`plan:${copy.id}`);
        break;
      }
      case "delete-plan":
        if (!this._confirmed(`plan:${d.id}`)) return;
        M.removePlan(model, d.id);
        break;
      case "add-condition":
        model.plans[Number(d.plan)].conditions.push(M.newCondition());
        break;
      case "remove-condition":
        model.plans[Number(d.plan)].conditions.splice(Number(d.index), 1);
        break;
      case "add-assignment": {
        const planId = button.closest(".row")?.querySelector("select")?.value;
        if (!planId) return;
        M.addAssignment(model, { kind: d.kind, id: d.target || "" }, planId);
        break;
      }
      case "delete-assignment":
        model.assignments = model.assignments.filter((a) => a.id !== d.id);
        break;
      case "move-assignment":
        if (!M.moveAssignment(model, { kind: d.kind, id: d.target || "" }, d.id, Number(d.dir))) return;
        break;
      case "show-effective":
        return this._loadEffective(d.id);
      case "add-entry": {
        const options = this._settings.options;
        options.day_entries = [...(options.day_entries || []), M.newDayEntry(d.type)];
        root = "settings";
        break;
      }
      case "delete-entry": {
        const options = this._settings.options;
        options.day_entries = (options.day_entries || []).filter((e) => e.id !== d.id);
        root = "settings";
        break;
      }
      default:
        return;
    }
    this._changed(root);
  }

  // ------------------------------------------------------------------ by hand

  _manualChange(el) {
    if (el.dataset.manual === "cover") {
      this._manualCover = el.value;
      el.blur?.();
      return this._render();
    }
    this._manualPos[el.dataset.key] = el.value;
    if (el.tagName === "SELECT") el.blur?.();
  }

  _manualPosition(key) {
    return this._manualPos[key] ?? "50";
  }

  async _manual(action, d, position) {
    const msg = { type: "simple_cover_plan/manual", action };
    if (d.group) msg.group_id = d.group;
    else msg.cover_id = d.cover;
    if (action === "drive") {
      const value = Number(position);
      if (position === "" || !Number.isInteger(value) || value < 0 || value > 100) {
        this._banner("error", this._t("manual.invalid"));
        return;
      }
      msg.position = value;
    }
    try {
      const result = await this._hass.callWS(msg);
      const name = (id) => M.coverLabel(this._model.covers.find((c) => c.id === id) || { entity: id });
      const locked = Object.entries(result?.locked || {}).map(([id, plan]) => `${name(id)} (${plan})`);
      const unavailable = (result?.unavailable || []).map(name);
      const problems = [];
      const contact = Object.entries(result?.contact || {}).map(([id, min]) => `${name(id)} (${min} %)`);
      if (contact.length) problems.push(this._t("manual.contact", { covers: contact.join(", ") }));
      if (locked.length) problems.push(this._t("manual.locked", { plan: locked.join(", ") }));
      if (unavailable.length) problems.push(this._t("manual.unavailable", { covers: unavailable.join(", ") }));
      if (problems.length) this._banner("error", problems.join(" "));
      else this._banner("ok", this._t(action === "stop" ? "manual.stopped" : "manual.started"));
    } catch (err) {
      this._banner("error", this._t("common.error", { message: this._report(`manual ${action}`, err) }));
    }
    await this._refreshStatus();
  }

  // Controls to drive one cover or a group. The state (lock, buttons) is filled in separately.
  _manualControls(kind, id) {
    const key = `${kind}:${id}`;
    const target = `data-${kind}="${M.esc(id)}" data-key="${M.esc(key)}"`;
    const step = this._settings?.options?.position_step ?? 10;
    const value = this._manualPosition(key);
    let choice;
    if (step === 1) {
      choice = `<input type="number" min="0" max="100" value="${M.esc(value)}" data-manual="position" data-key="${M.esc(key)}">`;
    } else {
      const values = M.positionSteps(step);
      choice = `<select data-manual="position" data-key="${M.esc(key)}">${values.map((v) => `<option value="${v}" ${String(v) === String(value) ? "selected" : ""}>${v} %</option>`).join("")}</select>`;
    }
    const button = (action, label, extra = "", cls = "secondary") =>
      `<button class="action ${cls} small" data-action="${action}" ${target} ${extra}>${M.esc(this._t(label))}</button>`;
    const icon = (action, label, mdi, extra = "") =>
      `<button class="action secondary small icon" data-action="${action}" ${target} ${extra} title="${M.esc(this._t(label))}" aria-label="${M.esc(this._t(label))}"><ha-icon icon="mdi:${mdi}"></ha-icon></button>`;
    return `<div data-manual-box="${M.esc(key)}"><div class="manual">
        ${icon("manual-drive", "manual.open", "arrow-up", 'data-position="100" data-drive="1"')}
        ${icon("manual-stop", "manual.stop", "stop")}
        ${icon("manual-drive", "manual.close", "arrow-down", 'data-position="0" data-drive="1"')}
        ${choice}${button("manual-drive", "manual.drive", 'data-drive="1"', "")}</div>
      <div class="muted" data-manual-info></div></div>`;
  }

  _manualDetails(kind, id) {
    const key = `manual:${kind}:${id}`;
    return `<details data-open="${M.esc(key)}" ${this._open.has(key) ? "open" : ""}><summary>${M.esc(this._t("manual.title"))}</summary>${this._manualControls(kind, id)}</details>`;
  }

  _fillManual() {
    for (const button of this.shadowRoot.querySelectorAll("[data-manual-resume]")) {
      button.hidden = !this._status?.covers?.[button.dataset.manualResume]?.paused;
    }
    for (const box of this.shadowRoot.querySelectorAll("[data-manual-box]")) {
      const [kind, ...rest] = box.dataset.manualBox.split(":");
      const id = rest.join(":");
      const ids = kind === "group" ? this._model.groups.find((g) => g.id === id)?.members || [] : [id];
      const covers = this._status?.covers || {};
      const locked = ids.filter((c) => covers[c]?.locked);
      const allLocked = ids.length > 0 && locked.length === ids.length;
      for (const button of box.querySelectorAll("[data-drive]")) button.disabled = allLocked;
      const lines = [];
      if (locked.length) {
        const label = (c) => M.coverLabel(this._model.covers.find((x) => x.id === c) || { entity: c });
        const plan = kind === "group" ? locked.map((c) => `${label(c)} (${covers[c].locked})`).join(", ") : covers[id].locked;
        lines.push(this._t("manual.locked", { plan }).replace(/\.$/, ""));
      }
      if (kind === "cover") {
        const cover = this._model.covers.find((c) => c.id === id);
        const d = covers[id];
        const now = cover?.drive === "time" ? d?.current : this._states()[cover?.entity]?.attributes?.current_position;
        if (now !== undefined && now !== null) lines.push(`${this._t("status.now")} ${now} %${cover?.drive === "time" ? ` (${this._t("manual.estimate")})` : ""}`);
        else if (cover?.drive === "time") lines.push(this._t("manual.unknown"));
        if (d?.paused) lines.push(this._t("status.paused"));
        if (d?.contact_open) lines.push(this._t("manual.contact_open", { position: d.contact_min }));
      }
      box.querySelector("[data-manual-info]").textContent = lines.join(" · ");
    }
  }

  // The box at the end of the covers tab: pick a cover, drive it, try positions.
  _manualCard() {
    const covers = this._model.covers;
    if (!covers.length) return "";
    const selected = covers.find((c) => c.id === this._manualCover) || covers[0];
    const options = covers.map((c) => `<option value="${M.esc(c.id)}" ${c === selected ? "selected" : ""}>${M.esc(M.coverLabel(c))}</option>`).join("");
    // Shown and hidden by _fillManual, the covers tab is not re-rendered on status updates.
    const resume = `<button class="action secondary small" data-manual-resume="${M.esc(selected.id)}" data-action="resume" data-entity="${M.esc(selected.entity)}" hidden>${M.esc(this._t("status.resume"))}</button>`;
    return `<div class="card"><h2>${M.esc(this._t("manual.title"))}</h2><p class="muted">${M.esc(this._t("manual.help"))}</p>
      <div class="row"><select class="grow" data-manual="cover">${options}</select>${resume}</div>${this._manualControls("cover", selected.id)}</div>`;
  }

  // ------------------------------------------------------------------- rendering

  _renderShell() {
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      <header><h1><img class="logo" alt="" src="${M.esc(ICON_URL)}"><span>Simple<b>CoverPlan</b></span></h1><nav id="nav"></nav></header>
      <div id="banner"></div><main id="main"></main>`;
    this._render();
  }

  _render() {
    const main = this.shadowRoot.getElementById("main");
    if (!main) return;
    this.shadowRoot.getElementById("nav").innerHTML = TABS.map(
      (tab) => `<button data-action="tab" data-tab="${tab}" class="${tab === this._tab ? "active" : ""}">${M.esc(this._t(`tab.${tab}`))}</button>`,
    ).join("");
    if (this._error) {
      main.innerHTML = `<div class="banner error">${M.esc(this._t("common.load_error", { message: this._error }))}</div>
        <p class="muted">${M.esc(this._t("common.load_retry"))}</p>
        <button class="action" data-action="reload">${M.esc(this._t("common.reload"))}</button>`;
      return;
    }
    if (!this._model || !this._settings) {
      main.innerHTML = `<p class="muted">${M.esc(this._t("common.loading"))}</p>`;
      return;
    }
    try {
      main.innerHTML = this[`_view_${this._tab}`]();
      this._fillDynamic();
    } catch (err) {
      const message = this._report("render", err);
      main.innerHTML = `<div class="banner error">${M.esc(this._t("common.error", { message }))}</div>
        <button class="action" data-action="reload">${M.esc(this._t("common.reload"))}</button>`;
    }
  }

  // Text that changes without re-rendering the forms: live values, time examples, next runs.
  _fillDynamic() {
    this._fillLive();
    this._fillExamples();
    this._fillPreview();
    this._fillRelease();
    this._fillPresence();
    this._fillSummaries();
    this._fillManual();
  }

  _fillLive() {
    this._liveAt = Date.now();
    for (const el of this.shadowRoot.querySelectorAll("[data-live-path]")) {
      const entity = M.getPath(this._model, el.dataset.livePath);
      if (!entity) {
        el.textContent = this._t("plans.sensor_pick");
        continue;
      }
      const state = this._states()[entity];
      const value = state && !["unavailable", "unknown"].includes(state.state) ? `${state.state} ${state.attributes?.unit_of_measurement || ""}`.trim() : this._t("plans.sensor_none");
      el.textContent = this._t("plans.sensor_now", { value });
    }
  }

  _fillExamples() {
    for (const el of this.shadowRoot.querySelectorAll("[data-example]")) {
      const spec = M.getPath(this._model, el.dataset.example);
      if (!spec) continue;
      const info = M.describeSpec(spec, this._preview?.sun);
      const lines = [];
      if (spec.sun !== undefined) {
        const event = this._t(`plans.event.${spec.sun}`);
        if (!info) lines.push(this._t("plans.sun_unknown"));
        else if (info.base === info.result || (!spec.offset && !spec.earliest && !spec.latest)) lines.push(this._t("plans.sun_example", { event, time: info.base }));
        else lines.push(this._t("plans.sun_example_offset", { event, time: info.base, result: info.result }));
      }
      if (info?.from) lines.push(this._t("plans.random_range", { from: info.from, to: info.to }));
      el.textContent = lines.join(" · ");
    }
  }

  _fillPreview() {
    for (const el of this.shadowRoot.querySelectorAll("[data-preview]")) {
      if (!this._preview) {
        el.textContent = "";
        continue;
      }
      const window = this._preview.plans?.[el.dataset.preview];
      if (!window) {
        el.textContent = this._t("plans.next_none");
        continue;
      }
      const daytype = this._t(`daytype.${window.start_day_type}`);
      if (!window.end) {
        el.textContent = this._t("plans.next_open_end", { start: this._fmtDateTime(window.start), daytype });
        continue;
      }
      el.textContent = window.active
        ? this._t("plans.next_active", { end: this._fmtDateTime(window.end), daytype })
        : this._t("plans.next_start", { start: this._fmtDateTime(window.start), end: this._fmtDateTime(window.end), daytype });
    }
  }

  _conditionText(conditions, combine) {
    const states = this._states();
    const joiner = ` ${this._t(combine === "any" ? "plans.or" : "plans.and")} `;
    return conditions
      .map(({ condition: c }) => {
        const unit = states[c.sensor]?.attributes?.unit_of_measurement || "";
        return `${this._name(c.sensor)} ${M.OPERATOR_LABELS[c.op] || c.op} ${c.value}${unit ? ` ${unit}` : ""}`;
      })
      .join(joiner);
  }

  _fillRelease() {
    for (const el of this.shadowRoot.querySelectorAll("[data-release]")) {
      const plan = this._model.plans[Number(el.dataset.release)];
      if (!plan) continue;
      const info = M.releaseInfo(plan, this._states(), new Date());
      const cond = this._conditionText(info.conditions, plan.combine);
      const values = info.conditions.map((c) => c.current ?? this._t("plans.sensor_none")).join(", ");
      let text;
      if (info.state === "always") text = this._t("plans.release_always");
      else if (info.state === "now") text = this._t("plans.release_now", { cond: cond || this._t("plans.season") });
      else if (info.state === "season") {
        const date = new Intl.DateTimeFormat(this._lang(), { day: "2-digit", month: "long" }).format(info.date);
        text = this._t("plans.release_from", { date, cond: cond ? this._t("plans.release_if", { cond }) : "" });
      } else text = this._t("plans.release_when", { cond: `${cond} ${this._t("plans.release_now_values", { values })}` });
      el.textContent = text;
    }
  }

  _fillPresence() {
    const el = this.shadowRoot.querySelector("[data-presence-state]");
    if (!el || !this._settings) return;
    const entity = this._settings.options.presence_entity;
    if (!entity) {
      el.textContent = "";
      return;
    }
    const state = this._states()[entity];
    el.textContent = state ? this._t("settings.presence_state", { state: state.state }) : this._t("settings.presence_missing");
  }

  // -- small builders

  _field(label, inner) {
    return `<label class="field"><span>${M.esc(label)}</span>${inner}</label>`;
  }

  _input(path, value, kind, { type = "text", attrs = "", rerender = false } = {}) {
    return `<input type="${type}" data-path="${M.esc(path)}" data-kind="${kind}" value="${M.esc(value ?? "")}" ${rerender ? 'data-rerender="1"' : ""} ${attrs}>`;
  }

  _select(path, value, options, kind = "str", extra = "") {
    const items = options
      .map(([v, label]) => `<option value="${M.esc(v)}" ${String(v) === String(value ?? "") ? "selected" : ""}>${M.esc(label)}</option>`)
      .join("");
    return `<select data-path="${M.esc(path)}" data-kind="${kind}" ${extra}>${items}</select>`;
  }

  // A position: numeric, or a choice in 5 % or 10 % steps, as set in the settings.
  _position(path, value, { allowEmpty = false, rerender = false } = {}) {
    const step = this._settings?.options?.position_step ?? 10;
    const kind = allowEmpty ? "optint" : "int";
    if (step === 1) return this._input(path, value ?? "", kind, { type: "number", attrs: 'min="0" max="100"', rerender });
    const values = M.positionSteps(step);
    const current = value === null || value === undefined || value === "" ? null : Number(value);
    if (current !== null && !values.includes(current)) {
      values.push(current);
      values.sort((a, b) => b - a);
    }
    const label = (v) => (v === 100 ? `${this._t("pos.open")} (100 %)` : v === 0 ? `${this._t("pos.closed")} (0 %)` : `${v} %`);
    const options = [...(allowEmpty ? [["", "—"]] : []), ...values.map((v) => [v, label(v)])];
    return this._select(path, current ?? "", options, kind, rerender ? 'data-rerender="1"' : "");
  }

  _delete(key, action, id) {
    const label = this._confirm === key ? this._t("common.confirm_delete") : this._t("common.delete");
    return `<button class="action danger small" data-action="${action}" data-id="${M.esc(id)}">${M.esc(label)}</button>`;
  }

  _months() {
    const format = new Intl.DateTimeFormat(this._lang(), { month: "long" });
    return Array.from({ length: 12 }, (_, i) => [i + 1, format.format(new Date(2026, i, 1))]);
  }

  _monthDay(path, value) {
    return `${this._select(`${path}.0`, value[0], this._months(), "int")}
      ${this._input(`${path}.1`, value[1], "int", { type: "number", attrs: 'min="1" max="31"' })}`;
  }

  _datalist(id, prefixes, labelled = false) {
    const states = this._states();
    let ids = this._entityIds(prefixes);
    if (labelled) {
      const rank = (e) => {
        const index = CLASS_ORDER.indexOf(states[e]?.attributes?.device_class);
        return index < 0 ? 99 : index;
      };
      ids = ids.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
    }
    const options = ids.map((e) => {
      const state = states[e];
      const label = labelled ? `${this._name(e)} — ${state?.state ?? ""} ${state?.attributes?.unit_of_measurement || ""}`.trim() : "";
      return `<option value="${M.esc(e)}" ${label ? `label="${M.esc(label)}"` : ""}></option>`;
    });
    return `<datalist id="${id}">${options.join("")}</datalist>`;
  }

  _paragraphs(text) {
    return text.split("\n").map((line) => `<p>${M.esc(line)}</p>`).join("");
  }

  _icon(coverId) {
    const cover = this._model.covers.find((c) => c.id === coverId);
    const d = this._status?.covers?.[coverId];
    const position = cover ? this._states()[cover.entity]?.attributes?.current_position : undefined;
    let icon = "window-shutter-auto";
    if (d?.last_move === "failed") icon = "window-shutter-alert";
    else if (d?.paused || d?.kind === "off") icon = "window-shutter-cog";
    else if (position !== undefined) icon = position > 0 ? "window-shutter-open" : "window-shutter";
    return `<ha-icon icon="mdi:${icon}"></ha-icon>`;
  }

  // -- status

  _view_status() {
    const s = this._status;
    const model = this._model;
    if (!s) return `<p class="muted">${M.esc(this._t("common.loading"))}</p>`;
    const toggle = `<button class="action secondary small" data-action="house-toggle" data-enabled="${s.house_enabled ? "false" : "true"}">${M.esc(this._t(s.house_enabled ? "status.house_off" : "status.house_on"))}</button>`;
    const house = `<div class="card"><h2>${M.esc(this._t("house.title"))}</h2>
      <div class="row"><span class="grow">${M.esc(this._t("house.day_type"))}</span><span class="badge info">${M.esc(this._t(`daytype.${s.day_type}`))}</span></div>
      <div class="row"><span class="grow">${M.esc(this._t("house.automation"))}</span><span class="badge ${s.house_enabled ? "" : "warn"}">${M.esc(this._t(s.house_enabled ? "common.on" : "common.off"))}</span>${toggle}</div>
      <div class="row"><span class="grow">${M.esc(this._t("house.test"))}</span><span class="badge ${s.test_until ? "warn" : ""}">${M.esc(s.test_until ? this._t("house.test_until", { time: this._fmtDateTime(s.test_until) }) : this._t("common.off"))}</span><button class="action secondary small" data-action="test-toggle" data-enabled="${s.test_until ? "false" : "true"}">${M.esc(this._t(s.test_until ? "status.house_off" : "status.house_on"))}</button></div>
      <div class="muted">${M.esc(this._t("house.test_help"))}</div>
      <div class="row"><span class="grow">${M.esc(this._t("house.sun_released"))}</span><span class="badge">${M.esc(this._t(s.sun_released ? "common.yes" : "common.no"))}</span></div>
      <div class="muted">${M.esc(this._t("status.release_help"))}</div>
      <div class="row"><span class="grow">${M.esc(this._t("house.away"))}</span><span class="badge">${M.esc(this._t(s.absent ? "common.yes" : "common.no"))}</span></div>
      <div style="text-align:right"><button class="action secondary small" data-action="refresh">${M.esc(this._t("common.refresh"))}</button></div></div>`;
    const left = `${house}${this._sunCard()}${this._timelineCard()}`;
    if (!model.covers.length) return `<div class="cols"><div>${house}</div><p class="muted">${M.esc(this._t("status.no_covers"))}</p></div>`;
    const grouped = new Set(model.groups.flatMap((g) => g.members));
    const sections = model.groups
      .filter((g) => g.members.length)
      .map((g) => {
        const closed = this._collapsed.has(`sg:${g.id}`);
        return `<div class="card"><div class="row"><button class="fold grow" data-action="fold-group" data-id="${M.esc(g.id)}" aria-expanded="${!closed}">${closed ? "▸" : "▾"} ${M.esc(g.name || g.id)} <span class="badge">${g.members.length}</span></button>${this._groupControls(g)}</div>${closed ? "" : this._manualDetails("group", g.id) + g.members.map((id) => this._coverRow(id)).join("")}</div>`;
      });
    const loose = model.covers.filter((c) => !grouped.has(c.id));
    if (loose.length) {
      sections.push(`<div class="card"><h2>${M.esc(this._t("status.other"))}</h2>${loose.map((c) => this._coverRow(c.id)).join("")}</div>`);
    }
    return `<div class="cols"><div>${left}</div><div>${sections.join("")}</div></div>`;
  }

  // -- sun card and day preview

  _readSunPick() {
    try {
      const list = JSON.parse(globalThis.localStorage?.getItem(SUN_KEY));
      return Array.isArray(list) ? list : null;
    } catch {
      return null;
    }
  }

  // Groups and covers that can be shown: they need an orientation.
  _sunItems() {
    const known = this._sun?.covers || {};
    const groups = this._model.groups
      .map((g) => ({ key: `g:${g.id}`, label: g.name || g.id, ids: g.members.filter((id) => known[id]) }))
      .filter((item) => item.ids.length);
    const covers = this._model.covers
      .filter((c) => known[c.id])
      .map((c) => ({ key: `c:${c.id}`, label: M.coverLabel(c), ids: [c.id] }));
    return [...groups, ...covers].map((item, i) => ({ ...item, color: COLORS[i % COLORS.length] }));
  }

  _sunSelection() {
    if (this._sunPick) return this._sunPick;
    const items = this._sunItems();
    const groups = items.filter((i) => i.key.startsWith("g:"));
    return (groups.length ? groups : items.slice(0, 2)).map((i) => i.key);
  }

  _sunCard() {
    if (!this._sun) return "";
    const covers = this._sun.covers;
    const items = this._sunItems();
    const picked = new Set(this._sunSelection());
    const shown = items.filter((i) => picked.has(i.key));
    const chips = items
      .map((i) => `<button class="chip ${picked.has(i.key) ? "on" : ""}" data-action="sun-toggle" data-key="${M.esc(i.key)}" aria-pressed="${picked.has(i.key)}" style="${picked.has(i.key) ? `border-color:${i.color};background:${i.color}33` : ""}">${M.esc(i.label)}</button>`)
      .join("");
    const overlays = shown.flatMap((i) => {
      const unique = new Map(i.ids.map((id) => [`${covers[id].bearing}|${covers[id].range}`, covers[id]]));
      return [...unique.values()].map((c) => ({ color: i.color, bearing: c.bearing, range: c.range }));
    });
    const rows = shown.map((i) => {
      // For a group: the union of the times of its covers.
      const sorted = i.ids.flatMap((id) => covers[id].windows).sort((a, b) => a[0] - b[0]);
      const merged = [];
      for (const [from, to] of sorted) {
        const last = merged[merged.length - 1];
        if (last && from <= last[1] + 10) last[1] = Math.max(last[1], to);
        else merged.push([from, to]);
      }
      return { color: i.color, label: i.label, windows: merged };
    });
    const attributes = this._states()["sun.sun"]?.attributes;
    const now = attributes && attributes.azimuth !== undefined ? { azimuth: Number(attributes.azimuth), elevation: Number(attributes.elevation) } : null;
    const clock = (m) => `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
    const times = rows
      .map((r) => `<div class="muted"><span style="color:${r.color}">●</span> ${M.esc(r.label)}: ${r.windows.length ? r.windows.map(([a, b]) => `${clock(a)}–${clock(b)}`).join(", ") : M.esc(this._t("sun.never"))}</div>`)
      .join("");
    const date = new Date();
    const title = M.esc(this._t("sun.title"));
    const head = now ? this._t("sun.now", { azimuth: Math.round(now.azimuth), elevation: Math.round(now.elevation) }) : "";
    const closed = this._collapsed.has("cg:sun");
    return `<div class="card"><details data-open="cg:sun" ${closed ? "" : "open"}><summary class="title">${title} <span class="muted">${M.esc(head)}</span></summary>
      ${items.length ? `<div class="chips">${chips}</div>` : `<p class="muted">${M.esc(this._t("sun.no_orientation"))}</p>`}
      ${compass({ path: this._sun.path, overlays, now, labels: this._t("sun.compass").split(" "), title })}
      ${dayChart({ path: this._sun.path, rows, minute: date.getHours() * 60 + date.getMinutes(), title })}
      ${times}${rows.length ? `<div class="muted">${M.esc(this._t("sun.help"))}</div>` : ""}</details></div>`;
  }

  // Day bars: one row per cover, sorted by group.
  _timelineCard() {
    const open = this._open.has("timeline");
    let body = `<p class="muted">${M.esc(this._t("common.loading"))}</p>`;
    if (open && this._dayPlan) body = this._dayBars();
    return `<div class="card"><details data-open="timeline" ${open ? "open" : ""}><summary class="title">${M.esc(this._t("timeline.title"))}</summary>
      ${body}<div class="muted">${M.esc(this._t("timeline.note"))}</div></details></div>`;
  }

  _dayBars() {
    const { covers, now } = this._dayPlan;
    const day = this._barDay;
    const model = this._model;
    const seen = new Set();
    const sections = [];
    for (const group of model.groups) {
      const ids = group.members.filter((id) => covers[id] && !seen.has(id));
      ids.forEach((id) => seen.add(id));
      if (ids.length) sections.push([group.name || group.id, ids]);
    }
    const loose = model.covers.map((c) => c.id).filter((id) => covers[id] && !seen.has(id));
    if (loose.length) sections.push([this._t("status.other"), loose]);
    if (!sections.length) return `<p class="muted">${M.esc(this._t("timeline.empty"))}</p>`;

    const percent = (m) => ((m / 1440) * 100).toFixed(2);
    const clock = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
    // Almost closed (up to 10 %) looks closed, almost open (from 95 %) looks open.
    const kind = (position) => (position === null ? "hand" : position <= 10 ? "" : "part");
    const segment = ([from, to, position, startVaries, endVaries]) =>
      position !== null && position >= 95 ? "" : `<span class="seg ${kind(position)} ${startVaries ? "vs" : ""} ${endVaries ? "ve" : ""}" style="left:${percent(from)}%;width:${percent(to - from)}%"></span>`;
    const describe = (parts) =>
      parts.length
        ? parts.map(([from, to, position]) => `${clock(from)}–${clock(to)} ${position === null ? this._t("timeline.hand") : `${position} %`}`).join(" · ")
        : this._t("timeline.open");
    const rows = sections
      .map(([title, ids]) => {
        const lines = ids
          .map((id) => {
            const cover = model.covers.find((c) => c.id === id);
            const parts = covers[id][day];
            const label = M.coverLabel(cover);
            return `<button class="bar-row" data-action="bar-pick" data-id="${M.esc(id)}" aria-label="${M.esc(`${label}: ${describe(parts)}`)}">
              <span class="bar-name">${M.esc(label)}</span><span class="bar">${parts.map(segment).join("")}${day === 0 ? `<span class="nowline" style="left:${percent(now)}%"></span>` : ""}</span></button>`;
          })
          .join("");
        return `<div class="muted">${M.esc(title)}</div>${lines}`;
      })
      .join("");
    const pick = model.covers.find((c) => c.id === this._barPick);
    const info = pick && covers[pick.id] ? `${M.coverLabel(pick)}: ${describe(covers[pick.id][day])}` : this._t("timeline.tap");
    const toggle = [0, 1]
      .map((d) => `<button class="chip ${d === day ? "on" : ""}" data-action="bar-day" data-day="${d}" aria-pressed="${d === day}">${M.esc(this._t(d ? "timeline.tomorrow" : "timeline.today"))}</button>`)
      .join("");
    const key = (cls, label) => `<span><i class="seg ${cls}"></i>${M.esc(this._t(label))}</span>`;
    return `<div class="chips">${toggle}</div>
      <div class="bar-row" aria-hidden="true"><span></span><span style="display:flex;justify-content:space-between" class="muted"><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></span></div>
      ${rows}
      <div class="muted" aria-live="polite">${M.esc(info)}</div>
      <div class="legend">${key("", "timeline.closed")}${key("part", "timeline.part")}${key("hand", "timeline.hand")}<span>┆ ${M.esc(this._t("timeline.varies"))}</span></div>`;
  }

  _groupControls(group) {
    const pauses = group.members.map((id) => this._status?.covers?.[id]?.pause);
    const attrs = `data-group="${M.esc(group.id)}"`;
    const button = (action, label) => `<button class="action secondary small" data-action="${action}" ${attrs}>${M.esc(this._t(label))}</button>`;
    if (pauses.length && pauses.every(Boolean)) {
      const off = pauses.every((p) => p.kind === "manual");
      return `<span class="badge warn">${M.esc(this._t(off ? "status.group_is_off" : "status.group_is_paused"))}</span>${button("group-resume", off ? "status.group_on" : "status.group_resume")}`;
    }
    return button("group-pause", "status.group_pause") + button("group-off", "status.group_off");
  }

  _coverRow(coverId) {
    const cover = this._model.covers.find((c) => c.id === coverId);
    if (!cover) return "";
    const d = this._status?.covers?.[coverId];
    const state = this._states()[cover.entity];
    const now = d?.timed ? (d.current ?? undefined) : state?.attributes?.current_position;
    const badges = [];
    if (d?.paused) badges.push(`<span class="badge warn">${M.esc(this._t("status.paused"))}</span>`);
    if (d?.contact_open) badges.push(`<span class="badge warn">${M.esc(this._t("status.contact"))}</span>`);
    if (d?.kind === "hold") badges.push(`<span class="badge warn">${M.esc(this._t("status.hold"))}</span>`);
    if (d?.kind === "off") badges.push(`<span class="badge">${M.esc(this._t("status.off"))}</span>`);
    if (d?.last_move === "failed") badges.push(`<span class="badge err">${M.esc(this._t("status.failed"))}</span>`);
    const target = d && d.position !== null && d.position !== undefined ? `${M.esc(this._t("status.target"))} ${d.position} %` : "";
    const why = d ? M.esc(d.plan_name || this._t(`reason.${d.reason}`)) : "–";
    const chain = (d?.chain || []).map((e) => `<li>[${e.priority}] ${M.esc(e.plan_name)}: ${M.esc(this._chainText(e))}</li>`).join("");
    const button = d?.paused
      ? `<button class="action secondary small" data-action="resume" data-entity="${M.esc(cover.entity)}">${M.esc(this._t("status.resume"))}</button>`
      : `<button class="action secondary small" data-action="pause" data-entity="${M.esc(cover.entity)}">${M.esc(this._t("status.pause"))}</button>`;
    return `<div class="row top"><div class="grow">${this._icon(coverId)}<strong>${M.esc(M.coverLabel(cover))}</strong>
        <div class="muted">${now !== undefined ? `${M.esc(this._t("status.now"))} ${M.esc(now)} % ` : ""}${target} · ${why}</div>
        <details data-open="why:${M.esc(coverId)}" ${this._open.has(`why:${coverId}`) ? "open" : ""}><summary>${M.esc(this._t("status.details"))}</summary><ul class="chain">${chain}</ul>${this._nextAndHistory(d)}</details>${this._manualDetails("cover", coverId)}</div>
        ${badges.join("")}${button}</div>`;
  }

  _nextAndHistory(d) {
    if (!d) return "";
    const pos = (v) => (v === null || v === undefined ? "" : ` ${v} %`);
    const next = d.next
      ? `${this._fmtDateTime(d.next.at)}:${pos(d.next.position)} ${d.next.plan_name || this._t("reason.default")}`
      : this._t("status.next_none");
    const rows = (d.history || [])
      .map((h) => `<li>${M.esc(this._fmtDateTime(h.at))}: ${M.esc(this._t(`history.${h.event}`))}${M.esc(pos(h.position))}${h.plan ? ` (${M.esc(h.plan)})` : ""}${h.count > 1 ? ` ${M.esc(h.count)}×` : ""}</li>`)
      .join("");
    return `<div><strong>${M.esc(this._t("status.next"))}</strong><div class="muted">${M.esc(next)}</div><div class="muted">${M.esc(this._t("status.next_note"))}</div></div>
      <div><strong>${M.esc(this._t("status.history"))}</strong>${rows ? `<ul class="chain">${rows}</ul>` : `<div class="muted">${M.esc(this._t("status.history_empty"))}</div>`}</div>`;
  }

  _chainText(entry) {
    if (entry.outcome === "overruled") return this._t("outcome.overruled", { plan: entry.detail });
    if (entry.outcome === "nothing") {
      if (entry.next_start) return this._t("detail.outside_window_next", { start: this._fmtDateTime(entry.next_start) });
      return this._t(`detail.${entry.detail}`);
    }
    return `${this._t(`outcome.${entry.outcome}`)} (${this._t(`detail.${entry.detail}`)})`;
  }

  // -- covers (grouped)

  _view_covers() {
    const model = this._model;
    const known = new Set(model.covers.map((c) => c.entity));
    const available = this._entityIds(["cover."]).filter((id) => !known.has(id));
    const options = available.length
      ? available.map((id) => `<option value="${M.esc(id)}">${M.esc(this._name(id))} (${M.esc(id)})</option>`).join("")
      : `<option value="">${M.esc(this._t("covers.none_available"))}</option>`;
    const groupOptions = [`<option value="">${M.esc(this._t("covers.no_group_option"))}</option>`, ...model.groups.map((g) => `<option value="${M.esc(g.id)}">${M.esc(g.name || g.id)}</option>`)].join("");
    const sortOptions = ["order", "orientation", "alpha"].map((v) => `<option value="${v}" ${this._sort === v ? "selected" : ""}>${M.esc(this._t(`covers.sort.${v}`))}</option>`).join("");
    const add = `<div class="card"><div class="row"><select id="add-cover" class="grow">${options}</select>
      <select id="add-cover-group" title="${M.esc(this._t("covers.add_group"))}">${groupOptions}</select>
      <button class="action" data-action="add-cover">${M.esc(this._t("common.add"))}</button></div>
      <div class="row"><span class="muted">${M.esc(this._t("covers.sort"))}</span><select data-change="sort">${sortOptions}</select></div></div>`;
    if (!model.covers.length) return add + `<p class="muted">${M.esc(this._t("covers.empty"))}</p>`;
    const sections = M.coversByGroup(model).map(({ group, covers }) => {
      const key = `cg:${group ? group.id : "none"}`;
      const title = group ? group.name || group.id : this._t("covers.no_group");
      const sorted = M.sortCovers(covers, this._sort, (c) => M.coverLabel(c));
      return `<details class="section" data-open="${key}" ${this._collapsed.has(key) ? "" : "open"}>
        <summary>${M.esc(title)} <span class="badge">${covers.length}</span></summary>
        <div class="max3">${sorted.map((c) => this._coverCard(c, model.covers.indexOf(c), group)).join("")}</div></details>`;
    });
    const contacts = this._datalist("contacts", ["binary_sensor.", "input_boolean.", "sensor."], true);
    return contacts + add + sections.join("") + this._manualCard();
  }

  _coverCard(cover, i, shownIn) {
    const p = `covers.${i}`;
    const key = `cover:${cover.id}`;
    const orientation = [["", this._t("common.none")], ...M.DIRECTIONS.map((d) => [d, directionName(this._lang(), d)])];
    const others = M.groupsOf(this._model, cover.id).filter((g) => g !== shownIn);
    const also = others.length ? `<div class="muted">${M.esc(this._t("covers.also_in", { groups: others.map((g) => g.name || g.id).join(", ") }))}</div>` : "";
    const groups = this._model.groups.length
      ? this._model.groups
          .map((g) => `<label class="field"><span><input type="checkbox" data-change="toggle-member" data-group="${M.esc(g.id)}" data-cover="${M.esc(cover.id)}" ${g.members.includes(cover.id) ? "checked" : ""}> ${M.esc(g.name || g.id)}</span></label>`)
          .join("")
      : `<span class="muted">${M.esc(this._t("covers.no_groups"))}</span>`;
    return `<div class="card"><details data-open="${key}" ${this._open.has(key) ? "open" : ""}>
      <summary>${this._icon(cover.id)}${M.esc(M.coverLabel(cover))} <span class="badge">${M.esc(cover.orientation || "–")}</span></summary>
      ${also}
      <div class="fields2">
        ${this._field(this._t("common.name"), this._input(`${p}.name`, cover.name, "str"))}
        ${this._field(this._t("covers.entity"), `<span class="muted">${M.esc(cover.entity)}</span>`)}
        ${this._field(this._t("covers.orientation"), this._select(`${p}.orientation`, cover.orientation || "", orientation, "optstr"))}
        ${this._field(this._t("covers.depth"), this._input(`${p}.depth`, cover.depth, "float", { type: "number" }))}
        ${this._field(this._t(cover.skylight ? "covers.sill" : "covers.window_bottom"), this._input(`${p}.window_bottom`, cover.window_bottom, "float", { type: "number" }))}
        ${cover.skylight
          ? this._field(this._t("covers.window_length"), this._input(`${p}.window_length`, cover.window_length ?? 120, "float", { type: "number" })) +
            this._field(this._t("covers.pitch"), this._input(`${p}.pitch`, cover.pitch ?? 45, "float", { type: "number", attrs: 'min="1" max="90"' }))
          : this._field(this._t("covers.window_top"), this._input(`${p}.window_top`, cover.window_top, "float", { type: "number" }))}
        <label><input type="checkbox" data-path="${p}.skylight" data-kind="bool" data-rerender="1" ${cover.skylight ? "checked" : ""}> ${M.esc(this._t("covers.skylight"))}</label>
        ${this._field(this._t("covers.drive"), this._select(`${p}.drive`, cover.drive || "position", ["position", "time"].map((v) => [v, this._t(`covers.drive.${v}`)]), "str", 'data-rerender="1"'))}
        ${cover.drive === "time"
          ? this._field(this._t("covers.travel_up"), this._input(`${p}.travel_up_s`, cover.travel_up_s ?? 30, "float", { type: "number", attrs: 'min="1"' })) +
            this._field(this._t("covers.travel_down"), this._input(`${p}.travel_down_s`, cover.travel_down_s ?? 30, "float", { type: "number", attrs: 'min="1"' }))
          : ""}
      </div>
      ${cover.drive === "time" ? `<p class="muted">${M.esc(this._t("covers.time_help"))}</p>` : ""}
      <div class="fields2">
        ${this._field(this._t("covers.contact"), this._input(`${p}.contact`, cover.contact || "", "optstr", { attrs: 'list="contacts"', rerender: true }))}
        ${cover.contact ? this._field(this._t("covers.contact_position"), this._position(`${p}.contact_position`, cover.contact_position ?? 100)) : ""}
      </div>
      <p class="muted">${M.esc(this._t("covers.contact_help"))}</p>
      <details><summary>${M.esc(this._t("common.advanced"))}</summary><div class="fields2">
        ${this._field(this._t("covers.view_range"), this._input(`${p}.view_range`, cover.view_range, "float", { type: "number" }))}
        ${this._field(this._t("covers.min_position"), this._position(`${p}.min_position`, cover.min_position))}
        ${this._field(this._t("covers.min_delta"), this._input(`${p}.min_delta`, cover.min_delta, "int", { type: "number", attrs: 'min="0" max="100"' }))}
      </div></details>
      <div class="fields"><strong>${M.esc(this._t("covers.groups"))}:</strong> ${groups}</div>
      <div style="text-align:right">${this._delete(key, "delete-cover", cover.id)}</div>
    </details></div>`;
  }

  // -- groups

  _view_groups() {
    const model = this._model;
    const add = `<div class="card"><div class="row"><input id="new-group-name" class="grow" placeholder="${M.esc(this._t("groups.add_name"))}">
      <button class="action" data-action="add-group">${M.esc(this._t("common.add"))}</button></div></div>`;
    const cards = model.groups.map((group, i) => this._groupCard(group, i)).join("");
    return add + (cards ? `<div class="max3">${cards}</div>` : `<p class="muted">${M.esc(this._t("groups.empty"))}</p>`);
  }

  _groupCard(group, i) {
    const p = `groups.${i}`;
    const key = `group:${group.id}`;
    const byId = Object.fromEntries(this._model.covers.map((c) => [c.id, c]));
    const members = group.members
      .map(
        (id, index) => `<div class="row"><span class="grow">${index + 1}. ${M.esc(byId[id] ? M.coverLabel(byId[id]) : id)}</span>
        <button class="action secondary small" title="${M.esc(this._t("groups.up"))}" data-action="member-up" data-group="${M.esc(group.id)}" data-index="${index}">↑</button>
        <button class="action secondary small" title="${M.esc(this._t("groups.down"))}" data-action="member-down" data-group="${M.esc(group.id)}" data-index="${index}">↓</button>
        <button class="action secondary small" title="${M.esc(this._t("groups.remove"))}" data-action="member-remove" data-group="${M.esc(group.id)}" data-cover="${M.esc(id)}">✕</button></div>`,
      )
      .join("");
    const free = this._model.covers.filter((c) => !group.members.includes(c.id));
    const addMember = free.length
      ? `<div class="row"><select id="add-member-${M.esc(group.id)}" class="grow"><option value="">${M.esc(this._t("common.choose"))}</option>${free.map((c) => `<option value="${M.esc(c.id)}">${M.esc(M.coverLabel(c))}</option>`).join("")}</select>
         <button class="action small" data-action="add-member" data-group="${M.esc(group.id)}">${M.esc(this._t("groups.add_member"))}</button></div>`
      : "";
    return `<div class="card"><details data-open="${key}" ${this._open.has(key) ? "open" : ""}>
      <summary>${M.esc(group.name || group.id)} <span class="badge">${group.members.length}</span></summary>
      <div class="fields2">
        ${this._field(this._t("common.name"), this._input(`${p}.name`, group.name, "str", { rerender: true }))}
        ${this._field(this._t("groups.drive_gap"), this._input(`${p}.drive_gap_s`, group.drive_gap_s, "int", { type: "number", attrs: 'min="0"' }))}
        ${this._field(this._t("groups.random"), this._input(`${p}.random_s`, group.random_s, "int", { type: "number", attrs: 'min="0"' }))}
      </div>
      <strong>${M.esc(this._t("groups.members"))}</strong>${members || `<p class="muted">${M.esc(this._t("groups.no_members"))}</p>`}${addMember}
      <div style="text-align:right">${this._delete(key, "delete-group", group.id)}</div>
    </details></div>`;
  }

  // -- plans (if / then)

  _view_plans() {
    const model = this._model;
    const cards = ["schedule", "sun", "protection", "special"]
      .map((type) => {
        const items = model.plans.map((plan, i) => (plan.type === type ? this._planCard(plan, i) : "")).join("");
        return items ? `<h2 class="group">${M.esc(this._t(`plans.group.${type}`))}</h2><div class="max2">${items}</div>` : "";
      })
      .join("");
    const types = M.PLAN_TYPES.map((t) => `<option value="${t}">${M.esc(this._t(`plans.type.${t}`))}</option>`).join("");
    const explain = M.PLAN_TYPES.map((t) => `<p class="muted" style="margin:2px 0">${M.esc(this._t(`plans.type_help.${t}`))}</p>`).join("");
    const add = `<div class="card"><h2>${M.esc(this._t("plans.add_title"))}</h2>
      <div class="row"><select id="new-plan-type" data-change="plan-type">${types}</select>
      <input id="new-plan-name" class="grow" placeholder="${M.esc(this._t("common.name"))}">
      <button class="action" data-action="add-plan">${M.esc(this._t("common.add"))}</button></div>
      <div id="type-help" class="muted" style="margin-top:6px;font-weight:600">${M.esc(this._t("plans.type_help.schedule"))}</div>
      <details><summary>${M.esc(this._t("plans.add_title"))}: ${M.esc(this._t("common.advanced"))}</summary>${explain}</details></div>`;
    const lists = this._datalist("sensors", SENSOR_PREFIXES, true);
    return lists + (cards || `<p class="muted">${M.esc(this._t("plans.empty"))}</p>`) + add;
  }

  _timeSpec(path, spec, label, { allowNone = false } = {}) {
    const none = allowNone ? `<option value="none" ${spec ? "" : "selected"}>${M.esc(this._t("plans.kind.none"))}</option>` : "";
    if (!spec) {
      return `<div class="timespec"><strong>${M.esc(label)}</strong><div class="controls"><select data-path="${M.esc(path)}" data-kind="timekind">
        <option value="time">${M.esc(this._t("plans.kind.time"))}</option><option value="sun">${M.esc(this._t("plans.kind.sun"))}</option>${none}</select></div>
        <div class="muted">${M.esc(this._t("plans.no_end_help"))}</div></div>`;
    }
    const isSun = spec.sun !== undefined;
    const kind = `<select data-path="${M.esc(path)}" data-kind="timekind">
      <option value="time" ${isSun ? "" : "selected"}>${M.esc(this._t("plans.kind.time"))}</option>
      <option value="sun" ${isSun ? "selected" : ""}>${M.esc(this._t("plans.kind.sun"))}</option>${none}</select>`;
    const random = this._field(this._t("plans.random"), this._input(`${path}.random`, spec.random || "", "delint", { type: "number", attrs: 'min="0" max="120"' }));
    const main = isSun
      ? `${kind}${this._select(`${path}.sun`, spec.sun, M.SUN_EVENTS.map((e) => [e, this._t(`plans.event.${e}`)]))}
         ${this._field(this._t("plans.offset"), this._input(`${path}.offset`, spec.offset ?? 0, "int", { type: "number", attrs: 'min="-60" max="60"' }))}`
      : `${kind}${this._input(`${path}.time`, spec.time, "str", { type: "time" })}`;
    return `<div class="timespec"><strong>${M.esc(label)}</strong>
      <div class="controls">${main}${random}</div>
      <div class="muted" data-example="${M.esc(path)}"></div>
      ${isSun ? `<div class="controls">
        ${this._field(this._t("plans.earliest"), this._input(`${path}.earliest`, spec.earliest || "", "optstr", { type: "time" }))}
        ${this._field(this._t("plans.latest"), this._input(`${path}.latest`, spec.latest || "", "optstr", { type: "time" }))}</div>` : ""}
      ${this._hint(`hint:${path}`, isSun ? ["plans.offset_help", "plans.earliest_help", "plans.latest_help", "plans.random_help"] : ["plans.random_help"])}</div>`;
  }

  // Explanations stay hidden behind an info icon until asked for.
  _hint(key, texts) {
    return `<details class="hint" data-open="${M.esc(key)}" ${this._open.has(key) ? "open" : ""}><summary title="${M.esc(this._t("common.info"))}"><ha-icon icon="mdi:information-outline"></ha-icon>ⓘ</summary>
      <div class="muted">${texts.map((t) => `<p>${M.esc(this._t(t))}</p>`).join("")}</div></details>`;
  }

  _planCard(plan, i) {
    const p = `plans.${i}`;
    const key = `plan:${plan.id}`;
    let body = "";
    if (plan.type === "schedule") body = this._scheduleBody(plan, i);
    else if (plan.type === "special") body = this._specialBody(plan, p);
    else if (plan.type === "sun") body = this._sunBody(plan, i);
    else if (plan.type === "protection") body = this._protectionBody(plan, i);
    return `<div class="card"><details data-open="${key}" ${this._open.has(key) ? "open" : ""}>
      <summary>${M.esc(plan.name)} <span class="badge">${M.esc(this._t(`plans.type.${plan.type}`))}</span></summary>
      <div class="fields2">${this._field(this._t("common.name"), this._input(`${p}.name`, plan.name, "str", { rerender: true }))}
        ${this._field(this._t("plans.default_priority"), this._input(`${p}.default_priority`, plan.default_priority, "int", { type: "number" }))}</div>
      ${body}
      <div style="text-align:right"><button class="action secondary small" data-action="duplicate-plan" data-id="${M.esc(plan.id)}">${M.esc(this._t("plans.duplicate"))}</button>
        ${this._delete(key, "delete-plan", plan.id)}</div></details></div>`;
  }

  _ifThen(when, then) {
    return `<div class="ifthen"><div><h3>${M.esc(this._t("plans.when"))}</h3>${when}</div><div><h3>${M.esc(this._t("plans.then"))}</h3>${then}</div></div>`;
  }

  _driveTo(path, value, plan) {
    return `${this._field(this._t("plans.drive_to"), this._position(path, value, { rerender: true }))}
      <div class="muted">${M.esc(this._t("plans.drive_hint"))}</div>
      ${plan ? `<div class="preview" data-preview="${M.esc(plan.id)}"></div>` : ""}`;
  }

  // Staged opening: a step in between at the end of the window, fully open later.
  _stage(plan, i) {
    const p = `plans.${i}.stage`;
    const stage = plan.stage;
    const mode = !stage ? "none" : stage.time !== undefined ? "time" : "minutes";
    const options = ["none", "minutes", "time"].map((v) => `<option value="${v}" ${v === mode ? "selected" : ""}>${M.esc(this._t(`plans.stage.${v}`))}</option>`).join("");
    const fields = !stage
      ? ""
      : `${this._field(this._t("plans.stage_position"), this._position(`${p}.position`, stage.position))}
         ${mode === "time"
           ? this._field(this._t("plans.stage_at"), this._input(`${p}.time`, stage.time, "str", { type: "time" }))
           : this._field(this._t("plans.stage_after"), this._input(`${p}.minutes`, stage.minutes, "int", { type: "number", attrs: 'min="1" max="720"' }))}
         <div class="muted">${M.esc(this._t("plans.stage_help"))}</div>`;
    return `${this._field(this._t("plans.stage_label"), `<select data-change="stage-mode" data-plan="${i}">${options}</select>`)}${fields}`;
  }

  _specText(spec) {
    if (!spec) return this._t("plans.kind.none");
    if (spec.sun === undefined) return spec.time;
    const offset = spec.offset ? ` ${spec.offset > 0 ? "+" : "−"}${Math.abs(spec.offset)} min` : "";
    return `${this._t(`plans.event.${spec.sun}`)}${offset}`;
  }

  _fillSummaries() {
    for (const el of this.shadowRoot.querySelectorAll("[data-summary]")) {
      const row = M.getPath(this._model, el.dataset.summary);
      if (row) el.textContent = `${this._specText(row.start)} → ${this._specText(row.end)}`;
    }
  }

  _scheduleBody(plan, i) {
    const p = `plans.${i}`;
    const close = plan.position === 0;
    const startLabel = close ? this._t("plans.from_close") : this._t("plans.from_drive", { position: plan.position });
    const endLabel = plan.position < 100 ? this._t("plans.until_open") : this._t("plans.until_end");
    const rows = M.DAY_TYPES.map((day) => {
      const row = plan.rows[day];
      const locked = day === "workday";
      const check = `<label><input type="checkbox" data-change="toggle-row" data-plan="${i}" data-day="${day}" ${row ? "checked" : ""} ${locked ? "disabled" : ""}> <strong>${M.esc(this._t(`daytype.${day}`))}</strong></label>`;
      const key = `row:${plan.id}:${day}`;
      const times = row
        ? `<details data-open="${M.esc(key)}" ${this._open.has(key) ? "open" : ""}><summary><span class="muted" data-summary="${p}.rows.${day}"></span></summary>
           ${this._timeSpec(`${p}.rows.${day}.start`, row.start, startLabel)}${this._timeSpec(`${p}.rows.${day}.end`, row.end, endLabel, { allowNone: true })}</details>`
        : "";
      return `<div class="row"><div class="grow">${check}${times}</div></div>`;
    }).join("");
    return this._ifThen(rows, this._driveTo(`${p}.position`, plan.position, plan) + this._stage(plan, i));
  }

  _specialBody(plan, p) {
    const when = `<div class="fields">${this._field(this._t("plans.date_start"), this._monthDay(`${p}.date_start`, plan.date_start))}
      ${this._field(this._t("plans.date_end"), this._monthDay(`${p}.date_end`, plan.date_end))}</div>
      ${this._timeSpec(`${p}.row.start`, plan.row.start, this._t("plans.start"))}${this._timeSpec(`${p}.row.end`, plan.row.end, this._t("plans.end"))}`;
    return this._ifThen(when, this._driveTo(`${p}.position`, plan.position, plan) + this._stage(plan, this._model.plans.indexOf(plan)));
  }

  _conditions(plan, i) {
    const p = `plans.${i}`;
    const ops = M.OPERATORS.map((o) => [o, M.OPERATOR_LABELS[o]]);
    const rows = plan.conditions
      .map(
        (c, j) => `<div class="entry"><div class="fields">
          ${this._field(this._t("plans.cond_sensor"), this._input(`${p}.conditions.${j}.sensor`, c.sensor, "str", { attrs: 'list="sensors"' }))}
          ${this._select(`${p}.conditions.${j}.op`, c.op, ops)}
          ${this._field(this._t("plans.cond_value"), this._input(`${p}.conditions.${j}.value`, c.value, "condvalue", { attrs: 'size="8"' }))}
          <button class="action danger small" data-action="remove-condition" data-plan="${i}" data-index="${j}">✕</button></div>
          <div class="muted" data-live-path="${M.esc(`${p}.conditions.${j}.sensor`)}"></div></div>`,
      )
      .join("");
    const combine = plan.conditions.length > 1
      ? `<div class="fields">${this._field(this._t("plans.combine_label"), this._select(`${p}.combine`, plan.combine, [["all", this._t("plans.combine.all")], ["any", this._t("plans.combine.any")]]))}</div>`
      : "";
    return `${rows || `<p class="muted">${M.esc(this._t("plans.cond_none"))}</p>`}${combine}
      <button class="action secondary small" data-action="add-condition" data-plan="${i}">${M.esc(this._t("plans.cond_add"))}</button>`;
  }

  _sunBody(plan, i) {
    const p = `plans.${i}`;
    const season = plan.season
      ? `<div class="fields">${this._field(this._t("plans.date_start"), this._monthDay(`${p}.season.0`, plan.season[0]))}${this._field(this._t("plans.date_end"), this._monthDay(`${p}.season.1`, plan.season[1]))}</div>`
      : "";
    const when = `<div class="fields"><label><input type="checkbox" data-change="toggle-season" data-plan="${i}" ${plan.season ? "checked" : ""}> ${M.esc(this._t("plans.season"))}</label></div>${season}
      <h3 style="margin-top:8px">${M.esc(this._t("plans.conditions"))}</h3>${this._conditions(plan, i)}`;
    const mode = this._select(`${p}.mode`, plan.mode, [["computed", this._t("plans.mode.computed")], ["fixed", this._t("plans.mode.fixed")]], "str", 'data-rerender="1"');
    const fixed = plan.mode === "fixed"
      ? `${this._field(this._t("plans.fixed_position"), this._position(`${p}.fixed_position`, plan.fixed_position))}<div class="muted">${M.esc(this._t("plans.fixed_help"))}</div>`
      : `<p class="muted">${M.esc(this._t("plans.sun_then_computed"))}</p>`;
    const then = `${this._field(this._t("plans.mode"), mode)}${fixed}
      ${this._field(this._t("plans.min_position"), this._position(`${p}.min_position`, plan.min_position))}
      <div class="muted">${M.esc(this._t("plans.min_position_help"))}</div>
      <div class="preview" data-release="${i}"></div>
      <details><summary>${M.esc(this._t("common.advanced"))}</summary><div class="fields">
        ${this._field(this._t("plans.on_delay"), this._input(`${p}.on_delay_min`, plan.on_delay_min, "int", { type: "number", attrs: 'min="0"' }))}
        ${this._field(this._t("plans.hold"), this._input(`${p}.hold_min`, plan.hold_min, "int", { type: "number", attrs: 'min="0"' }))}
        ${this._field(this._t("plans.min_elevation"), this._input(`${p}.min_elevation`, plan.min_elevation, "float", { type: "number" }))}
      </div></details>`;
    return this._ifThen(when, then);
  }

  _protectionBody(plan, i) {
    const p = `plans.${i}`;
    const effect = plan.effect;
    const kinds = ["position", "hold", "limit"].map((k) => [k, this._t(`plans.effect.${k}`)]);
    let values = "";
    if (effect.kind === "position") {
      values = this._field(this._t("plans.position"), this._position(`${p}.effect.position`, effect.position));
    } else if (effect.kind === "limit") {
      values =
        this._field(this._t("plans.min"), this._position(`${p}.effect.min_position`, effect.min_position, { allowEmpty: true })) +
        this._field(this._t("plans.max"), this._position(`${p}.effect.max_position`, effect.max_position, { allowEmpty: true }));
    }
    const when = `<h3>${M.esc(this._t("plans.conditions"))}</h3>${this._conditions(plan, i)}`;
    const then = `<div class="fields">${this._field(this._t("plans.effect"), this._select(`${p}.effect`, effect.kind, kinds, "effect-kind"))}${values}</div>
      ${this._field(this._t("plans.hold_label"), this._input(`${p}.hold_min`, plan.hold_min, "int", { type: "number", attrs: 'min="0"' }))}
      <div class="muted">${M.esc(this._t("plans.hold_help"))}</div>
      ${this._field(this._t("plans.sensor_failure"), this._select(`${p}.on_sensor_failure`, plan.on_sensor_failure || "triggered", ["triggered", "ignore", "hold"].map((v) => [v, this._t(`plans.sensor_failure.${v}`)])))}
      <div class="muted">${M.esc(this._t("plans.sensor_failure_help"))}</div>
      <details><summary>${M.esc(this._t("common.advanced"))}</summary><div class="fields">
        <label><input type="checkbox" data-path="${p}.breaks_pause" data-kind="bool" ${plan.breaks_pause ? "checked" : ""}> ${M.esc(this._t("plans.breaks_pause"))}</label></div></details>`;
    return this._ifThen(when, then);
  }

  // -- priorities: house on top, groups and covers below

  _view_priorities() {
    const model = this._model;
    const house = `<div class="card"><h2>${M.esc(this._t("prio.box.house"))}</h2><p class="muted">${M.esc(this._t("prio.house_hint"))}</p>${this._assignmentBlock({ kind: "house", id: "" })}</div>`;
    const groups = model.groups.length
      ? model.groups.map((g) => `<details data-open="pg:${M.esc(g.id)}" ${this._open.has(`pg:${g.id}`) ? "open" : ""}>
          <summary>${M.esc(g.name || g.id)} <span class="badge">${M.esc(this._t("prio.assign_count", { count: M.assignmentsFor(model, { kind: "group", id: g.id }).length }))}</span></summary>
          <p class="muted">${M.esc(this._t("prio.group_hint"))}</p>${this._assignmentBlock({ kind: "group", id: g.id })}</details>`).join("")
      : `<p class="muted">${M.esc(this._t("prio.no_groups"))}</p>`;
    const covers = model.covers.length
      ? model.covers.map((c) => `<details data-open="pc:${M.esc(c.id)}" ${this._open.has(`pc:${c.id}`) ? "open" : ""}>
          <summary>${this._icon(c.id)}${M.esc(M.coverLabel(c))} <span class="badge">${M.esc(this._t("prio.assign_count", { count: M.assignmentsFor(model, { kind: "cover", id: c.id }).length }))}</span></summary>
          <p class="muted">${M.esc(this._t("prio.cover_hint"))}</p>${this._assignmentBlock({ kind: "cover", id: c.id })}${this._effectiveBlock(c.id)}</details>`).join("")
      : `<p class="muted">${M.esc(this._t("prio.no_covers"))}</p>`;
    return `${house}<div class="max2"><div class="card"><h2>${M.esc(this._t("prio.box.groups"))}</h2>${groups}</div>
      <div class="card"><h2>${M.esc(this._t("prio.box.covers"))}</h2>${covers}</div></div>`;
  }

  _assignmentBlock(target) {
    const model = this._model;
    const attrs = `data-kind="${target.kind}" data-target="${M.esc(target.id)}"`;
    const planOptions = (selected) =>
      [["", this._t("common.none")], ...model.plans.map((p) => [p.id, `${p.name} (${this._t(`plans.type.${p.type}`)})`])]
        .map(([v, l]) => `<option value="${M.esc(v)}" ${selected === v ? "selected" : ""}>${M.esc(l)}</option>`)
        .join("");
    const rows = M.sortedAssignments(model, target)
      .map((a) => {
        const index = model.assignments.indexOf(a);
        const plan = model.plans.find((p) => p.id === a.plan_id);
        const slot =
          a.plan_id === null
            ? this._select(`assignments.${index}.slot`, a.slot, [["schedule", this._t("prio.slot.schedule")], ["sun", this._t("prio.slot.sun")]])
            : "";
        return `<div class="row">
          <select class="grow" data-change="assign-plan" data-id="${M.esc(a.id)}">${planOptions(a.plan_id ?? "")}</select>${slot}
          ${this._input(`assignments.${index}.priority`, a.priority ?? (plan ? plan.default_priority : 0), "optint", { type: "number", attrs: `title="${M.esc(this._t("prio.priority"))}"`, rerender: true })}
          <button class="action secondary small" title="${M.esc(this._t("prio.up"))}" data-action="move-assignment" ${attrs} data-id="${M.esc(a.id)}" data-dir="-1">↑</button>
          <button class="action secondary small" title="${M.esc(this._t("prio.down"))}" data-action="move-assignment" ${attrs} data-id="${M.esc(a.id)}" data-dir="1">↓</button>
          <button class="action danger small" data-action="delete-assignment" data-id="${M.esc(a.id)}">✕</button></div>`;
      })
      .join("");
    const used = new Set(M.assignmentsFor(model, target).map((a) => a.plan_id));
    const open = model.plans.filter((p) => !used.has(p.id));
    const add = open.length
      ? `<div class="row"><select class="grow"><option value="">${M.esc(this._t("common.choose"))}</option>${open.map((p) => `<option value="${M.esc(p.id)}">${M.esc(p.name)} (${M.esc(this._t(`plans.type.${p.type}`))})</option>`).join("")}</select>
         <button class="action small" data-action="add-assignment" ${attrs}>${M.esc(this._t("common.add"))}</button></div>`
      : "";
    return `${rows || `<p class="muted">${M.esc(this._t("prio.none"))}</p>`}${add}`;
  }

  _effectiveBlock(coverId) {
    const info = this._effective[coverId];
    if (!info) {
      return `<div style="margin-top:6px"><button class="action secondary small" data-action="show-effective" data-id="${M.esc(coverId)}">${M.esc(this._t("prio.effective_show"))}</button></div>`;
    }
    const groupName = (id) => this._model.groups.find((g) => g.id === id)?.name || id;
    const origin = (t) => (t.kind === "cover" ? this._t("prio.own") : this._t("prio.inherited", { origin: t.kind === "house" ? this._t("prio.kind.house") : groupName(t.id) }));
    const rows = info.plans
      .map((e) => `<div class="row"><span class="badge">${e.priority}</span><span class="grow">${M.esc(e.plan_name)} <span class="muted">(${M.esc(this._t(`plans.type.${e.plan_type}`))})</span></span>
        <span class="badge ${e.target.kind === "cover" ? "info" : ""}">${M.esc(origin(e.target))}</span></div>`)
      .join("");
    const conflict = info.conflicts.length ? `<div class="banner error">${M.esc(this._t("prio.conflict"))}</div>` : "";
    return `<h3 style="margin-top:8px">${M.esc(this._t("prio.effective"))}</h3>${rows || `<p class="muted">${M.esc(this._t("prio.none"))}</p>`}${conflict}
      <div style="text-align:right"><button class="action secondary small" data-action="show-effective" data-id="${M.esc(coverId)}">${M.esc(this._t("common.refresh"))}</button></div>`;
  }

  // -- settings

  _entryRows(type) {
    const o = this._settings.options;
    const items = (o.day_entries || []).map((entry, index) => ({ entry, index })).filter((x) => x.entry.type === type);
    const rows = items
      .map(({ entry, index }) => {
        const once = entry.year !== null && entry.year !== undefined;
        const repeat = `<select data-change="entry-repeat" data-index="${index}"><option value="yearly" ${once ? "" : "selected"}>${M.esc(this._t("settings.repeat.yearly"))}</option><option value="once" ${once ? "selected" : ""}>${M.esc(this._t("settings.repeat.once"))}</option></select>`;
        const year = once ? this._input(`s.day_entries.${index}.year`, entry.year, "int", { type: "number", attrs: 'min="2000" max="2100"' }) : "";
        return `<div class="entry">
          <div class="row">${this._input(`s.day_entries.${index}.name`, entry.name, "str", { attrs: `class="grow" placeholder="${M.esc(this._t("settings.entry_name"))}"` })}</div>
          <div class="row">${this._input(`s.day_entries.${index}.day`, entry.day, "int", { type: "number", attrs: 'min="1" max="31"' })}
            ${this._select(`s.day_entries.${index}.month`, entry.month, this._months(), "int")}
            ${repeat}${year}
            <button class="action danger small" data-action="delete-entry" data-id="${M.esc(entry.id)}">✕</button></div></div>`;
      })
      .join("");
    return `${rows || `<p class="muted">${M.esc(this._t("settings.entries_empty"))}</p>`}
      <button class="action secondary small" data-action="add-entry" data-type="${type}">${M.esc(this._t("settings.add_entry"))}</button>`;
  }

  _view_settings() {
    const o = this._settings.options;
    const model = this._model;
    const lists = this._datalist("presence-entities", ["person.", "group.", "binary_sensor.", "input_boolean.", "device_tracker."], true);
    const presence = `<div class="card"><h2>${M.esc(this._t("settings.presence"))}</h2><p class="muted">${M.esc(this._t("settings.presence_help"))}</p>
      <div class="fields2">
        ${this._field(this._t("settings.presence_entity"), this._input("s.presence_entity", o.presence_entity || "", "str", { attrs: 'list="presence-entities"' }))}
        ${this._field(this._t("settings.away_delay"), this._input("s.away_delay_min", o.away_delay_min ?? 30, "int", { type: "number", attrs: 'min="0" max="240"' }))}
      </div><div class="muted" data-presence-state></div><div class="muted">${M.esc(this._t("settings.presence_hint"))}</div></div>`;
    const weekdayFormat = new Intl.DateTimeFormat(this._lang(), { weekday: "short" });
    const weekdays = Array.from({ length: 7 }, (_, i) => {
      const label = weekdayFormat.format(new Date(2026, 2, 2 + i));
      return `<label><input type="checkbox" data-change="toggle-weekend" data-day="${i}" ${(o.weekend_days || []).includes(i) ? "checked" : ""}> ${M.esc(label)}</label>`;
    }).join("");
    const daytypes = `<div class="card"><h2>${M.esc(this._t("settings.daytypes"))}</h2><p class="muted">${M.esc(this._t("settings.daytypes_help"))}</p>
      <h3>${M.esc(this._t("settings.weekend_days"))}</h3><div class="weekdays">${weekdays}</div><p class="muted">${M.esc(this._t("settings.workdays_note"))}</p>
      <h3 style="margin-top:12px">${M.esc(this._t("settings.public_holidays"))}</h3>${this._entryRows("public_holiday")}
      <h3 style="margin-top:12px">${M.esc(this._t("settings.special_days"))}</h3>${this._entryRows("special_day")}</div>`;
    const source = o.holiday_source || "none";
    const stateOptions = [["", this._t("common.none")], ...(this._settings.state_codes || []).map((code) => [code, `${code} · ${STATE_NAMES[code] || code}`])];
    const info = this._settings.holidays;
    const loaded = info?.fetched ? this._t("settings.holidays_loaded", { count: info.count, date: info.fetched.slice(0, 10) }) : this._t("settings.holidays_none");
    const dateFormat = new Intl.DateTimeFormat(this._lang(), { day: "2-digit", month: "2-digit", year: "numeric" });
    const fmt = (iso) => dateFormat.format(new Date(`${iso}T12:00:00`));
    const list = this._settings.holiday_list || [];
    const table = list.length
      ? `<h3 style="margin-top:8px">${M.esc(this._t("settings.holiday_table"))}</h3><table><thead><tr><th>${M.esc(this._t("settings.holiday_name"))}</th><th>${M.esc(this._t("settings.holiday_from"))}</th><th>${M.esc(this._t("settings.holiday_until"))}</th></tr></thead>
         <tbody>${list.map((h) => `<tr><td>${M.esc(h.name)}</td><td>${M.esc(fmt(h.start))}</td><td>${M.esc(fmt(h.end))}</td></tr>`).join("")}</tbody></table>`
      : "";
    const school = `<div class="card"><h2>${M.esc(this._t("settings.school"))}</h2><div class="fields2">
        ${this._field(this._t("settings.school_source"), this._select("s.holiday_source", source, ["none", "api"].map((v) => [v, this._t(`settings.source.${v}`)]), "str", 'data-rerender="1"'))}
        ${source === "api" ? this._field(this._t("settings.state"), this._select("s.holiday_state", o.holiday_state || "", stateOptions)) : ""}
      </div>${source === "api" ? `<div class="row"><span class="muted grow">${M.esc(loaded)}</span><button class="action secondary small" data-action="refresh-holidays">${M.esc(this._t("settings.refresh_now"))}</button></div>${table}` : ""}</div>`;
    const pause = `<div class="card"><h2>${M.esc(this._t("settings.pause"))}</h2><div class="fields2">
        ${this._field(this._t("settings.pause_mode"), this._select("s.pause_mode", o.pause_mode || "plan_change", ["plan_change", "duration"].map((v) => [v, this._t(`settings.pause_mode.${v}`)])))}
        ${this._field(this._t("settings.pause_minutes"), this._input("s.pause_minutes", o.pause_minutes ?? 60, "int", { type: "number", attrs: 'min="1" max="1440"' }))}
      </div></div>`;
    const check = `<div class="card"><h2>${M.esc(this._t("settings.check"))}</h2><div class="fields2">
        <label><input type="checkbox" data-path="s.check_enabled" data-kind="bool" ${o.check_enabled !== false ? "checked" : ""}> ${M.esc(this._t("settings.check_enabled"))}</label>
        ${this._field(this._t("settings.check_delay"), this._input("s.check_delay_s", o.check_delay_s ?? 60, "int", { type: "number", attrs: 'min="10" max="300"' }))}
      </div></div>`;
    const drive = `<div class="card"><h2>${M.esc(this._t("settings.drive"))}</h2><div class="fields2">
        ${this._field(this._t("settings.house_gap"), this._input("house.drive_gap_s", model.house?.drive_gap_s ?? 0, "int", { type: "number", attrs: 'min="0"' }))}
        ${this._field(this._t("settings.house_random"), this._input("house.random_s", model.house?.random_s ?? 0, "int", { type: "number", attrs: 'min="0"' }))}
      </div></div>`;
    const display = `<div class="card"><h2>${M.esc(this._t("settings.display"))}</h2>
      ${this._field(this._t("settings.position_step"), this._select("s.position_step", o.position_step ?? 10, [1, 5, 10].map((v) => [v, this._t(`settings.step.${v}`)]), "int", 'data-rerender="1"'))}</div>`;
    const icons = SIDEBAR_ICONS.map((icon) => {
      const on = (o.panel_icon || SIDEBAR_ICONS[0]) === icon;
      return `<button class="chip ${on ? "on" : ""}" data-action="panel-icon" data-icon="${icon}" aria-pressed="${on}" aria-label="${icon.slice(4)}" title="${icon.slice(4)}"><ha-icon icon="${icon}"></ha-icon></button>`;
    }).join("");
    const sidebar = `<div class="card"><h2>${M.esc(this._t("settings.sidebar"))}</h2>
      <div class="fields2">
        <label><input type="checkbox" data-path="s.panel_show" data-kind="bool" ${o.panel_show !== false ? "checked" : ""}> ${M.esc(this._t("settings.sidebar_show"))}</label>
        ${this._field(this._t("settings.sidebar_title"), this._input("s.panel_title", o.panel_title ?? "Cover Plan", "str", { attrs: 'maxlength="40" placeholder="Cover Plan"' }))}
      </div>
      <div class="muted">${M.esc(this._t("settings.sidebar_icon"))}</div><div class="chips">${icons}</div>
      <p class="muted">${M.esc(this._t("settings.sidebar_help"))}</p></div>`;
    return `${lists}<div class="max3">${presence}${daytypes}${school}${pause}${check}${drive}${display}${sidebar}</div>`;
  }

  // -- help

  // Drawing with a numbered legend; the legend uses the same names as the form fields.
  _sketch(key) {
    const sketches = {
      window: [windowSketch, ["covers.window_bottom", "covers.window_top", "covers.depth"]],
      skylight: [skylightSketch, ["covers.sill", "covers.window_length", "covers.pitch", "covers.depth"]],
    };
    if (!sketches[key]) return "";
    const [draw, fields] = sketches[key];
    const legend = fields.map((f) => `<li><strong>${M.esc(this._t(f))}</strong>: ${M.esc(this._t(`help.measure.${f.split(".")[1]}`))}</li>`).join("");
    return `${draw(M.esc(this._t(`help.${key}.title`)))}<ol>${legend}</ol>`;
  }

  _view_help() {
    const groups = [
      ["help.group.intro", ["what"]],
      ["help.group.setup", ["steps", "control", "window", "skylight", "types", "conditions", "times", "safety"]],
      ["help.group.tips", ["priorities", "manual", "overview", "tips"]],
    ];
    return groups
      .map(([title, items]) => `<h2 class="group">${M.esc(this._t(title))}</h2><div class="max2">${items
        .map((key) => `<div class="card help"><h2>${M.esc(this._t(`help.${key}.title`))}</h2>${this._sketch(key)}${this._paragraphs(this._t(`help.${key}.body`))}</div>`)
        .join("")}</div>`)
      .join("");
  }
}

if (typeof customElements !== "undefined" && !customElements.get("simple-cover-plan-panel")) {
  customElements.define("simple-cover-plan-panel", SimpleCoverPlanPanel);
}
