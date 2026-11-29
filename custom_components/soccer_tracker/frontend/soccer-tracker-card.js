/*
 * Soccer Tracker dashboard cards.
 *
 *   custom:soccer-tracker-match-card  rotating card with upcoming and live matches
 *   custom:soccer-tracker-table-card  league table around a team
 *
 * Loaded automatically by the integration; no dashboard resource needed.
 * Both cards have a fixed height: space for live events / table rows is always
 * reserved, so the dashboard layout doesn't jump.
 */

const VERSION = "0.3.0";
const DOMAIN = "soccer_tracker";
const LIVE_STATES = new Set([
  "first_half", "half_time", "second_half", "extra_time", "break_time",
  "penalties", "suspended", "interrupted", "live",
]);
const FINISHED_STATES = new Set([
  "finished", "finished_after_extra_time", "finished_after_penalties", "awarded", "walkover",
]);

const TEXTS = {
  en: {
    no_matches: "No matches in the next {days} days",
    no_teams: "No Soccer Tracker teams found",
    tbd: "time to be confirmed",
    not_started: "Live updates start at kick-off",
    no_events: "No events yet",
    full_time: "Full time",
    teams: "Teams (empty: all followed teams)",
    days: "Coming days to show",
    rotate_seconds: "Seconds per match",
    events: "Event rows reserved",
    show_finished: "Keep finished matches for 6 hours",
    title: "Title (optional)",
    entity: "Position sensor",
    rows: "Table rows",
    pens: "pens",
    pos: "#", team: "Team", played: "P", gd: "GD", pts: "Pts",
  },
  nl: {
    no_matches: "Geen wedstrijden in de komende {days} dagen",
    no_teams: "Geen Soccer Tracker-teams gevonden",
    tbd: "tijd nog niet bevestigd",
    not_started: "Live updates starten bij de aftrap",
    no_events: "Nog geen gebeurtenissen",
    full_time: "Einde wedstrijd",
    teams: "Teams (leeg: alle gevolgde teams)",
    days: "Aantal komende dagen",
    rotate_seconds: "Seconden per wedstrijd",
    events: "Gereserveerde regels voor gebeurtenissen",
    show_finished: "Afgelopen wedstrijden 6 uur tonen",
    title: "Titel (optioneel)",
    entity: "Positiesensor",
    rows: "Aantal regels in de stand",
    pens: "pen.",
    pos: "#", team: "Team", played: "G", gd: "DS", pts: "Ptn",
  },
};

function texts(hass) {
  const lang = (hass?.locale?.language || hass?.language || "en").split("-")[0];
  return TEXTS[lang] || TEXTS.en;
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function timeZone(hass) {
  return hass?.locale?.time_zone === "server" ? hass.config.time_zone : undefined;
}

function formatKickoff(hass, iso, confirmed, t) {
  const date = new Date(iso);
  const lang = hass?.locale?.language || "en";
  const tz = timeZone(hass);
  const day = new Intl.DateTimeFormat(lang, { weekday: "short", day: "numeric", month: "short", timeZone: tz }).format(date);
  if (!confirmed) return `${day} · ${t.tbd}`;
  const time = new Intl.DateTimeFormat(lang, { hour: "2-digit", minute: "2-digit", timeZone: tz }).format(date);
  return `${day} · ${time}`;
}

/** Match sensors of the integration, optionally limited to devices (teams). */
function matchSensors(hass, config) {
  if (config.entities?.length) return config.entities;
  const teams = new Set(config.teams || []);
  return Object.values(hass.entities || {})
    .filter((e) => e.platform === DOMAIN && e.translation_key === "match")
    .filter((e) => !teams.size || teams.has(e.device_id))
    .map((e) => e.entity_id);
}

const EVENT_ICONS = {
  goal: "mdi:soccer",
  missed_penalty: "mdi:close-circle-outline",
  substitution: "mdi:swap-horizontal",
  var: "mdi:monitor-eye",
};

const BASE_STYLE = `
  ha-card { overflow: hidden; box-sizing: border-box; padding: 12px 16px; display: flex; flex-direction: column; }
  .muted { color: var(--secondary-text-color); }
  .center { display: flex; align-items: center; justify-content: center; text-align: center; }
  img.logo { object-fit: contain; }
`;

/* ------------------------------------------------------------------ */
/* Match card                                                          */
/* ------------------------------------------------------------------ */

// Sections view: a grid row is 56 px with 8 px gaps. Cards take whole rows and use
// the space left over for extra event/table rows, so they end exactly on the grid.
const GRID_ROW = 56;
const GRID_GAP = 8;
function gridFit(minHeight, rowPx) {
  const rows = Math.max(1, Math.ceil((minHeight + GRID_GAP) / (GRID_ROW + GRID_GAP)));
  const height = rows * (GRID_ROW + GRID_GAP) - GRID_GAP;
  return { rows, height, extra: Math.floor((height - minHeight) / rowPx) };
}

const ROW = 22;          // px per event row
const FIXED = 224;       // px for padding, competition, teams, info, live header, dots

class SoccerTrackerMatchCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("soccer-tracker-match-card-editor");
  }

  static getStubConfig() {
    return { days: 7, rotate_seconds: 10, events: 5, show_finished: true };
  }

  setConfig(config) {
    this._config = {
      days: 7,
      rotate_seconds: 10,
      events: 5,
      show_finished: true,
      ...config,
    };
    this._index = 0;
    this._key = null;
    this._setupTimer();
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  get _fit() {
    const events = Math.max(0, Number(this._config.events) || 0);
    return gridFit(FIXED + events * ROW + (this._config.title ? 28 : 0), ROW);
  }

  get _height() {
    return this._fit.height;
  }

  /** Event rows shown: the configured number plus what fits in the leftover space. */
  get _eventRows() {
    return Math.max(0, Number(this._config.events) || 0) + this._fit.extra;
  }

  getCardSize() {
    return Math.ceil(this._height / 50);
  }

  getGridOptions() {
    const { rows } = this._fit;
    return { rows, min_rows: rows, max_rows: rows, columns: 12, min_columns: 6 };
  }

  connectedCallback() {
    this._setupTimer();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
  }

  _setupTimer() {
    clearInterval(this._timer);
    if (!this.isConnected || !this._config) return;
    const seconds = Math.max(3, Number(this._config.rotate_seconds) || 10);
    this._timer = setInterval(() => {
      if (this._paused) return;
      this._index += 1;
      this._render();
    }, seconds * 1000);
  }

  _matches() {
    const hass = this._hass;
    const now = Date.now();
    const horizon = now + (Number(this._config.days) || 7) * 86400000;
    const seen = new Set();
    const matches = [];
    for (const entityId of matchSensors(hass, this._config)) {
      const stateObj = hass.states[entityId];
      if (!stateObj) continue;
      const a = stateObj.attributes;
      const state = stateObj.state;
      if (!a.fixture_id || seen.has(a.fixture_id)) continue;
      const kickoff = Date.parse(a.kickoff);
      const live = LIVE_STATES.has(state);
      const finished = FINISHED_STATES.has(state);
      const upcoming = state === "scheduled" && kickoff <= horizon;
      if (!(live || upcoming || (finished && this._config.show_finished))) continue;
      seen.add(a.fixture_id);
      matches.push({ stateObj, live, finished, kickoff });
    }
    // Live matches first, then by kick-off.
    matches.sort((x, y) => (y.live - x.live) || (x.kickoff - y.kickoff));
    // While matches are being played, rotate between those only.
    const live = matches.filter((m) => m.live);
    return live.length ? live : matches;
  }

  _render() {
    if (!this._config || !this._hass) return;
    const t = texts(this._hass);
    const matches = this._matches();
    const count = matches.length;
    const index = count ? this._index % count : 0;
    const match = matches[index];

    const body = !matchSensors(this._hass, this._config).length
      ? `<div class="empty center muted">${esc(t.no_teams)}</div>`
      : match
        ? this._renderMatch(match, t)
        : `<div class="empty center muted">${esc(t.no_matches.replace("{days}", this._config.days))}</div>`;

    const dots = count > 1
      ? `<div class="dots">${matches.map((_, i) => `<span class="dot ${i === index ? "on" : ""}" data-i="${i}"></span>`).join("")}</div>`
      : `<div class="dots"></div>`;

    const html = `
      <style>${BASE_STYLE}${MATCH_STYLE}</style>
      <ha-card style="height:${this._height}px">
        ${this._config.title ? `<div class="title">${esc(this._config.title)}</div>` : ""}
        ${body}
        ${dots}
      </ha-card>`;
    // Only touch the DOM when something visible changed.
    if (html === this._key) return;
    this._key = html;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.addEventListener("mouseenter", () => { this._paused = true; });
      this.addEventListener("mouseleave", () => { this._paused = false; });
    }
    this.shadowRoot.innerHTML = html;
    this.shadowRoot.querySelectorAll(".dot").forEach((dot) =>
      dot.addEventListener("click", () => {
        this._index = Number(dot.dataset.i);
        this._render();
      }),
    );
    this.shadowRoot.querySelector(".match")?.addEventListener("click", () => {
      this.dispatchEvent(new CustomEvent("hass-more-info", {
        bubbles: true, composed: true, detail: { entityId: match.stateObj.entity_id },
      }));
    });
  }

  _renderMatch(match, t) {
    const hass = this._hass;
    const { stateObj, live, finished } = match;
    const a = stateObj.attributes;
    const started = live || finished;
    const location = [a.venue, a.city].filter(Boolean).join(", ");
    const statusText = hass.formatEntityState ? hass.formatEntityState(stateObj) : stateObj.state;

    let middle = `<div class="vs muted">–</div>`;
    if (started && a.score_home != null) {
      const pens = a.penalties_home != null && a.penalties_away != null
        ? `<div class="pens muted">(${esc(a.penalties_home)}–${esc(a.penalties_away)} ${esc(t.pens)})</div>` : "";
      middle = `<div class="score ${live ? "live" : ""}">${esc(a.score_home)}<span>–</span>${esc(a.score_away)}</div>${pens}`;
    }

    const team = (side) => `
      <div class="team ${side}">
        ${a[`${side}_logo`]
          ? `<img class="logo" src="${esc(a[`${side}_logo`])}" alt="" loading="lazy">`
          : `<ha-icon class="logo" icon="mdi:shield-outline"></ha-icon>`}
        <div class="name">${esc(a[`${side}_team`])}</div>
      </div>`;

    const n = this._eventRows;
    let status = `<div class="status muted">${esc(t.not_started)}</div>`;
    let rows = "";
    if (started) {
      const minute = live && a.minute_text ? ` · ${esc(a.minute_text)}'` : "";
      status = `<div class="status ${live ? "live" : ""}">${live ? '<span class="pulse"></span>' : ""}${esc(statusText)}${minute}</div>`;
      const events = (a.events || []).slice(-n).reverse();
      rows = events.map((e) => this._renderEvent(e, a)).join("");
      if (!events.length && n && live) rows = `<div class="event placeholder muted center">${esc(t.no_events)}</div>`;
    }
    // Reserve the rows that are not used, so the card never changes size.
    const used = (rows.match(/class="event /g) || []).length;
    rows += `<div class="event spacer"></div>`.repeat(Math.max(0, n - used));

    return `
      <div class="match" role="button" tabindex="0">
        <div class="competition muted">
          ${a.competition_logo ? `<img class="logo small" src="${esc(a.competition_logo)}" alt="">` : ""}
          <span>${esc(a.competition || "")}</span>
        </div>
        <div class="teams">
          ${team("home")}
          <div class="middle center">${middle}</div>
          ${team("away")}
        </div>
        <div class="info muted">
          <span class="when"><ha-icon icon="mdi:calendar-clock"></ha-icon><span class="text">${esc(formatKickoff(hass, a.kickoff, a.kickoff_confirmed !== false, t))}</span></span>
          ${location ? `<span class="where"><ha-icon icon="mdi:map-marker"></ha-icon><span class="text">${esc(location)}</span></span>` : ""}
        </div>
      </div>
      <div class="live-box">
        ${status}
        <div class="events" style="height:${n * ROW}px">${rows}</div>
      </div>`;
  }

  _renderEvent(e, a) {
    const home = e.team_id && a.home_team_id ? e.team_id === a.home_team_id : e.team === a.home_team;
    const minute = e.minute != null ? `${e.minute}${e.extra_minute ? `+${e.extra_minute}` : ""}'` : "";
    let icon;
    if (e.kind === "card") {
      icon = `<span class="card-icon ${e.detail === "red_card" ? "red" : "yellow"}"></span>`;
    } else {
      icon = `<ha-icon icon="${EVENT_ICONS[e.kind] || "mdi:circle-small"}"></ha-icon>`;
    }
    let text = esc(e.player || "");
    if (e.kind === "substitution" && e.player_out) {
      text = `<span class="in">${esc(e.player)}</span> <span class="muted">↔ ${esc(e.player_out)}</span>`;
    } else if (e.kind === "goal" && e.detail === "own_goal") {
      text += ` <span class="muted">(OG)</span>`;
    } else if (e.kind === "goal" && e.detail === "penalty") {
      text += ` <span class="muted">(P)</span>`;
    }
    return `
      <div class="event ${e.kind}">
        <div class="side home">${home ? text : ""}</div>
        <div class="mid">${home ? icon : ""}<span class="min">${esc(minute)}</span>${home ? "" : icon}</div>
        <div class="side away">${home ? "" : text}</div>
      </div>`;
  }
}

const MATCH_STYLE = `
  .title { font-size: 1.1em; font-weight: 500; height: 28px; }
  .match { cursor: pointer; flex: 0 0 auto; }
  .competition { display: flex; align-items: center; gap: 6px; height: 20px; font-size: 0.85em; overflow: hidden; white-space: nowrap; }
  .logo.small { width: 16px; height: 16px; }
  .teams { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; height: 92px; gap: 8px; }
  .team { display: flex; flex-direction: column; align-items: center; gap: 6px; min-width: 0; }
  .team .logo { width: 52px; height: 52px; --mdc-icon-size: 52px; color: var(--secondary-text-color); }
  .team .name { font-weight: 500; text-align: center; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%; }
  .middle { flex-direction: column; min-width: 72px; }
  .vs { font-size: 1.6em; }
  .score { font-size: 2em; font-weight: 600; font-variant-numeric: tabular-nums; }
  .score span { margin: 0 4px; color: var(--secondary-text-color); }
  .score.live { color: var(--primary-color); }
  .pens { font-size: 0.8em; }
  .info { display: flex; justify-content: center; flex-wrap: nowrap; gap: 14px; height: 22px; font-size: 0.9em; overflow: hidden; white-space: nowrap; }
  .info > span { display: inline-flex; align-items: center; gap: 4px; min-width: 0; }
  .info .when { flex: 0 0 auto; }
  .info .text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .info ha-icon { --mdc-icon-size: 16px; flex: 0 0 auto; }
  .live-box { border-top: 1px solid var(--divider-color); margin-top: 8px; padding-top: 6px; flex: 0 0 auto; }
  .status { height: 22px; display: flex; align-items: center; justify-content: center; gap: 6px; font-size: 0.9em; }
  .status.live { color: var(--primary-color); font-weight: 500; }
  .pulse { width: 8px; height: 8px; border-radius: 50%; background: var(--error-color, #db4437); animation: pulse 1.6s infinite; }
  @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.25; } }
  .events { overflow: hidden; }
  .event { display: grid; grid-template-columns: 1fr 72px 1fr; align-items: center; height: ${ROW}px; font-size: 0.9em; }
  .event.placeholder { display: flex; }
  .event .side { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .event .side.home { text-align: right; }
  .event .side.away { text-align: left; }
  .event .mid { display: flex; align-items: center; justify-content: center; gap: 4px; }
  .event .min { color: var(--secondary-text-color); font-variant-numeric: tabular-nums; min-width: 34px; text-align: center; }
  .event ha-icon { --mdc-icon-size: 16px; }
  .event.goal ha-icon { color: var(--primary-text-color); }
  .event.goal .side { font-weight: 500; }
  .card-icon { display: inline-block; width: 9px; height: 13px; border-radius: 2px; }
  .card-icon.yellow { background: #f6c700; }
  .card-icon.red { background: #d8232a; }
  .empty { flex: 1 1 auto; }
  .dots { margin-top: auto; height: 12px; display: flex; justify-content: center; gap: 6px; }
  .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--divider-color); cursor: pointer; }
  .dot.on { background: var(--primary-color); }
`;

/* ------------------------------------------------------------------ */
/* Table card                                                          */
/* ------------------------------------------------------------------ */

const TABLE_ROW = 26;

class SoccerTrackerTableCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("soccer-tracker-table-card-editor");
  }

  static getStubConfig(hass) {
    const entity = Object.values(hass?.entities || {}).find(
      (e) => e.platform === DOMAIN && e.translation_key === "position",
    );
    return { entity: entity?.entity_id, rows: 7 };
  }

  setConfig(config) {
    if (!config.entity) throw new Error("entity (a Soccer Tracker position sensor) is required");
    this._config = { rows: 7, ...config };
    this._key = null;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  get _fit() {
    const rows = Math.max(1, Number(this._config.rows) || 7);
    return gridFit(24 + 32 + 22 + rows * TABLE_ROW, TABLE_ROW);
  }

  get _height() {
    return this._fit.height;
  }

  getCardSize() {
    return Math.ceil(this._height / 50);
  }

  getGridOptions() {
    const { rows } = this._fit;
    return { rows, min_rows: rows, max_rows: rows, columns: 12, min_columns: 6 };
  }

  _render() {
    if (!this._config || !this._hass) return;
    const t = texts(this._hass);
    const stateObj = this._hass.states[this._config.entity];
    const a = stateObj?.attributes || {};
    const table = a.table || [];
    const own = Number(stateObj?.state);
    const teamId = table.find((r) => r.rank === own)?.team_id;
    // The configured rows plus what fits in the leftover grid space.
    const n = Math.max(1, Number(this._config.rows) || 7) + this._fit.extra;
    // A window of n rows around the team, kept inside the table.
    let start = Math.max(0, table.findIndex((r) => r.rank === own) - Math.floor(n / 2));
    start = Math.min(start, Math.max(0, table.length - n));
    const shown = table.slice(start, start + n);
    const rows = shown.map((r) => `
      <div class="row ${r.team_id === teamId ? "own" : ""}">
        <span class="num">${esc(r.rank)}</span>
        <span class="team">${r.logo ? `<img class="logo" src="${esc(r.logo)}" alt="" loading="lazy">` : ""}<span class="name">${esc(r.team)}</span></span>
        <span class="num">${esc(r.played)}</span>
        <span class="num">${esc(r.goal_difference > 0 ? `+${r.goal_difference}` : r.goal_difference)}</span>
        <span class="num pts">${esc(r.points)}</span>
      </div>`).join("");
    const spacers = `<div class="row spacer"></div>`.repeat(Math.max(0, n - shown.length));
    const html = `
      <style>${BASE_STYLE}${TABLE_STYLE}</style>
      <ha-card style="height:${this._height}px">
        <div class="head">
          ${a.logo ? `<img class="logo small" src="${esc(a.logo)}" alt="">` : ""}
          <span>${esc(this._config.title || a.competition || stateObj?.attributes?.friendly_name || "")}</span>
        </div>
        <div class="row header muted">
          <span class="num">${t.pos}</span><span class="team">${t.team}</span>
          <span class="num">${t.played}</span><span class="num">${t.gd}</span><span class="num">${t.pts}</span>
        </div>
        ${rows}${spacers}
      </ha-card>`;
    if (html === this._key) return;
    this._key = html;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = html;
  }
}

const TABLE_STYLE = `
  .head { display: flex; align-items: center; gap: 8px; height: 32px; font-weight: 500; white-space: nowrap; overflow: hidden; }
  .head span { overflow: hidden; text-overflow: ellipsis; }
  .logo.small { width: 20px; height: 20px; flex: 0 0 auto; }
  .row { display: grid; grid-template-columns: 28px minmax(0, 1fr) 30px 38px 34px; gap: 6px; align-items: center;
         height: ${TABLE_ROW}px; border-top: 1px solid var(--divider-color); font-size: 0.9em; }
  .row.header { height: 22px; border-top: none; }
  .row.spacer { border-top: none; }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .team { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .team .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .team .logo { width: 18px; height: 18px; flex: 0 0 auto; }
  .row.own { color: var(--primary-color); font-weight: 600; }
  .pts { font-weight: 500; }
`;

/* ------------------------------------------------------------------ */
/* Editors                                                             */
/* ------------------------------------------------------------------ */

class BaseEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (field) => texts(this._hass)[field.name] || field.name;
      this._form.addEventListener("value-changed", (ev) => {
        this.dispatchEvent(new CustomEvent("config-changed", {
          bubbles: true, composed: true, detail: { config: ev.detail.value },
        }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = this.schema;
    this._form.data = { ...this.defaults, ...this._config };
  }
}

class SoccerTrackerMatchCardEditor extends BaseEditor {
  get defaults() {
    return SoccerTrackerMatchCard.getStubConfig();
  }

  get schema() {
    return [
      { name: "teams", selector: { device: { multiple: true, filter: { integration: DOMAIN } } } },
      { name: "days", selector: { number: { min: 1, max: 60, mode: "box" } } },
      { name: "rotate_seconds", selector: { number: { min: 3, max: 120, mode: "box", unit_of_measurement: "s" } } },
      { name: "events", selector: { number: { min: 0, max: 12, mode: "box" } } },
      { name: "show_finished", selector: { boolean: {} } },
      { name: "title", selector: { text: {} } },
    ];
  }
}

class SoccerTrackerTableCardEditor extends BaseEditor {
  get defaults() {
    return { rows: 7 };
  }

  get schema() {
    return [
      { name: "entity", selector: { entity: { filter: { integration: DOMAIN, domain: "sensor" } } } },
      { name: "rows", selector: { number: { min: 3, max: 24, mode: "box" } } },
      { name: "title", selector: { text: {} } },
    ];
  }
}

const define = (name, cls) => customElements.get(name) || customElements.define(name, cls);
define("soccer-tracker-match-card", SoccerTrackerMatchCard);
define("soccer-tracker-table-card", SoccerTrackerTableCard);
define("soccer-tracker-match-card-editor", SoccerTrackerMatchCardEditor);
define("soccer-tracker-table-card-editor", SoccerTrackerTableCardEditor);

window.customCards = window.customCards || [];
for (const card of [
  { type: "soccer-tracker-match-card", name: "Soccer Tracker: matches", description: "Upcoming and live matches of your teams, rotating." },
  { type: "soccer-tracker-table-card", name: "Soccer Tracker: table", description: "League table around your team." },
]) {
  if (!window.customCards.some((c) => c.type === card.type)) window.customCards.push({ ...card, preview: true });
}

console.info(`%c SOCCER-TRACKER-CARDS %c ${VERSION} `, "background:#1f7a3a;color:#fff", "background:#ddd;color:#000");
