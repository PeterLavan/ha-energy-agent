/*
 * energy agent forecast card for Home Assistant.
 * Shipped and registered by the energy_agent integration; no other cards needed.
 *
 *   type: custom:energy-agent-card
 *   device_id: <device of the community>   # optional, default: first one
 *   target: both | generation | consumption # optional, default: both
 *   hours: 48                               # optional, 6..72
 *   title: Meine Energiegemeinschaft        # optional
 */

const CARD_VERSION = "0.2.1";
const DOMAIN = "energy_agent";
const TARGETS = ["generation", "consumption"];
const COLORS = {
  generation: "var(--energy-agent-generation-color, #f39c12)",
  consumption: "var(--energy-agent-consumption-color, #2e86de)",
};

const I18N = {
  de: {
    generation: "Erzeugung",
    consumption: "Verbrauch",
    power: "Jetzt",
    next_hour: "Nächste Std.",
    today: "Heute",
    today_remaining: "Heute noch",
    tomorrow: "Morgen",
    expected: "erwartet",
    range: "Bandbreite",
    no_device: "Kein energy-agent-Gerät gefunden. Ist die Integration eingerichtet?",
    no_data: "Keine Prognosedaten",
    not_configured: "Für diese Gemeinschaft ist keine Prognose eingerichtet.",
    community: "Energiegemeinschaft",
    target: "Anzeige",
    both: "Erzeugung und Verbrauch",
    hours: "Zeitraum",
    title: "Titel (optional)",
    states: {
      disabled: "deaktiviert", preparing: "in Vorbereitung", estimated: "geschätzt",
      bootstrap: "Anlernphase", healthy: "OK", blocked: "blockiert", stale: "veraltet",
      failed: "fehlgeschlagen", not_eligible: "nicht verfügbar",
    },
  },
  en: {
    generation: "Generation",
    consumption: "Consumption",
    power: "Now",
    next_hour: "Next hour",
    today: "Today",
    today_remaining: "Rest of today",
    tomorrow: "Tomorrow",
    expected: "expected",
    range: "range",
    no_device: "No energy agent device found. Is the integration set up?",
    no_data: "No forecast data",
    not_configured: "No forecast is set up for this community.",
    community: "Energy community",
    target: "Show",
    both: "Generation and consumption",
    hours: "Time span",
    title: "Title (optional)",
    states: {
      disabled: "disabled", preparing: "preparing", estimated: "estimated",
      bootstrap: "bootstrap", healthy: "OK", blocked: "blocked", stale: "stale",
      failed: "failed", not_eligible: "not eligible",
    },
  },
};

function t(hass, key) {
  const lang = hass?.locale?.language || hass?.language || "en";
  const table = I18N[lang.split("-")[0]] || I18N.en;
  return table[key] ?? I18N.en[key] ?? key;
}

function devices(hass) {
  const ids = [];
  for (const entry of Object.values(hass?.entities || {})) {
    if (entry.platform === DOMAIN && entry.device_id && !ids.includes(entry.device_id)) {
      ids.push(entry.device_id);
    }
  }
  return ids;
}

/** Map sensor key ("power", "today", ...) to entity_id for one target. */
function findEntities(hass, deviceId, target) {
  const found = {};
  const prefix = `${target}_`;
  for (const entry of Object.values(hass?.entities || {})) {
    if (entry.platform !== DOMAIN || entry.device_id !== deviceId) continue;
    const key = entry.translation_key;
    if (key && key.startsWith(prefix)) found[key.slice(prefix.length)] = entry.entity_id;
  }
  return found;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function niceMax(v) {
  if (!(v > 0)) return 1;
  const exp = Math.pow(10, Math.floor(Math.log10(v)));
  for (const m of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (v <= m * exp) return m * exp;
  return 10 * exp;
}

class EnergyAgentCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._width = 0;
    this._signature = "";
    this._charts = {};
  }

  setConfig(config) {
    const target = config.target || "both";
    if (!["both", ...TARGETS].includes(target)) {
      throw new Error("target must be both, generation or consumption");
    }
    const hours = Number(config.hours ?? 48);
    if (!(hours >= 6 && hours <= 72)) throw new Error("hours must be between 6 and 72");
    this._config = { ...config, target, hours };
    this._signature = "";
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const sig = this._computeSignature();
    if (sig !== this._signature) {
      this._signature = sig;
      this._render();
    }
  }

  connectedCallback() {
    this._resize = new ResizeObserver((entries) => {
      const w = Math.round(entries[0].contentRect.width);
      if (w && Math.abs(w - this._width) > 4) {
        this._width = w;
        this._render();
      }
    });
    this._resize.observe(this);
  }

  disconnectedCallback() {
    this._resize?.disconnect();
  }

  getCardSize() {
    return this._targets().length * 5 + 1;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  static getConfigElement() {
    return document.createElement("energy-agent-card-editor");
  }

  static getStubConfig(hass) {
    const [deviceId] = devices(hass);
    return deviceId ? { device_id: deviceId, target: "both" } : { target: "both" };
  }

  _deviceId() {
    return this._config?.device_id || devices(this._hass)[0];
  }

  _targets() {
    const target = this._config?.target || "both";
    return target === "both" ? TARGETS : [target];
  }

  _computeSignature() {
    if (!this._hass || !this._config) return "";
    const deviceId = this._deviceId();
    const parts = [deviceId, this._hass.locale?.language];
    for (const target of this._targets()) {
      for (const id of Object.values(findEntities(this._hass, deviceId, target))) {
        const st = this._hass.states[id];
        parts.push(id, st?.state, st?.last_updated);
      }
    }
    return parts.join("|");
  }

  _fmt(value, digits) {
    const lang = this._hass?.locale?.language || "de";
    return new Intl.NumberFormat(lang, { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(value);
  }

  _fmtValue(stateObj) {
    if (!stateObj || ["unknown", "unavailable"].includes(stateObj.state)) return "–";
    const v = Number(stateObj.state);
    if (Number.isNaN(v)) return esc(stateObj.state);
    const digits = Math.abs(v) >= 100 ? 0 : Math.abs(v) >= 10 ? 1 : 2;
    return `${this._fmt(v, digits)} <span class="unit">${esc(stateObj.attributes.unit_of_measurement || "")}</span>`;
  }

  _render() {
    if (!this._hass || !this._config) return;
    const hass = this._hass;
    const deviceId = this._deviceId();
    const device = deviceId ? hass.devices?.[deviceId] : undefined;
    const title = this._config.title ?? (device?.name_by_user || device?.name || "energy agent");

    let body;
    if (!deviceId) {
      body = `<div class="msg">${esc(t(hass, "no_device"))}</div>`;
    } else {
      body = this._targets().map((target) => this._renderTarget(target, deviceId)).join("");
    }

    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <ha-card>
        ${title ? `<div class="header">${esc(title)}</div>` : ""}
        <div class="content">${body}</div>
      </ha-card>`;

    this.shadowRoot.querySelectorAll("[data-entity]").forEach((el) => {
      el.addEventListener("click", () => {
        this.dispatchEvent(new CustomEvent("hass-more-info", {
          detail: { entityId: el.dataset.entity }, bubbles: true, composed: true,
        }));
      });
    });
    this.shadowRoot.querySelectorAll(".chart").forEach((el) => this._bindHover(el));
  }

  _renderTarget(target, deviceId) {
    const hass = this._hass;
    const ids = findEntities(hass, deviceId, target);
    const label = t(hass, target);
    if (!ids.power) {
      return `<section><div class="title"><span class="dot" style="background:${COLORS[target]}"></span>${esc(label)}</div>
        <div class="msg">${esc(t(hass, "not_configured"))}</div></section>`;
    }
    const status = hass.states[ids.state]?.state;
    const statusBadge = status && status !== "healthy"
      ? `<span class="badge ${["failed", "blocked", "stale"].includes(status) ? "warn" : ""}" data-entity="${esc(ids.state)}">${esc(t(hass, "states")[status] || status)}</span>`
      : "";
    const kpis = ["power", "next_hour", "today", "today_remaining", "tomorrow"]
      .filter((k) => ids[k])
      .map((k) => `
        <div class="kpi" data-entity="${esc(ids[k])}">
          <div class="value">${this._fmtValue(hass.states[ids[k]])}</div>
          <div class="label">${esc(t(hass, k))}</div>
        </div>`).join("");

    return `
      <section>
        <div class="title"><span class="dot" style="background:${COLORS[target]}"></span>${esc(label)}${statusBadge}</div>
        <div class="kpis">${kpis}</div>
        ${this._renderChart(target, hass.states[ids.power])}
      </section>`;
  }

  _renderChart(target, stateObj) {
    const hass = this._hass;
    const now = Date.now();
    const end = now + this._config.hours * 3600e3;
    const points = (stateObj?.attributes?.forecast || [])
      .map((p) => ({ t: new Date(p.datetime).getTime(), p10: p.p10_kw, p50: p.p50_kw, p90: p.p90_kw }))
      .filter((p) => p.t + 15 * 60e3 > now && p.t < end);
    if (points.length < 2) return `<div class="msg">${esc(t(hass, "no_data"))}</div>`;

    const W = Math.max(this._width - 32, 280);
    const H = 170;
    const pad = { l: 44, r: 8, t: 18, b: 22 };
    const x0 = points[0].t;
    const x1 = Math.max(points[points.length - 1].t + 15 * 60e3, x0 + 3600e3);
    const yMax = niceMax(Math.max(...points.map((p) => p.p90)) * 1.05);
    const X = (ts) => pad.l + ((ts - x0) / (x1 - x0)) * (W - pad.l - pad.r);
    const Y = (v) => pad.t + (1 - v / yMax) * (H - pad.t - pad.b);
    const mid = (p) => p.t + 7.5 * 60e3; // value is the energy of the interval -> draw at its middle

    const line = (key) => points.map((p, i) => `${i ? "L" : "M"}${X(mid(p)).toFixed(1)},${Y(p[key]).toFixed(1)}`).join("");
    const band = `${line("p90")}${points.slice().reverse().map((p) => `L${X(mid(p)).toFixed(1)},${Y(p.p10).toFixed(1)}`).join("")}Z`;
    const area = `${line("p50")}L${X(mid(points[points.length - 1])).toFixed(1)},${Y(0)}L${X(mid(points[0])).toFixed(1)},${Y(0)}Z`;

    // Horizontal grid: 0, 1/2, max
    const yDigits = yMax >= 10 ? 0 : 1;
    const grid = [0, yMax / 2, yMax].map((v) => `
      <line x1="${pad.l}" x2="${W - pad.r}" y1="${Y(v)}" y2="${Y(v)}" class="grid"/>
      <text x="${pad.l - 6}" y="${Y(v) + 4}" class="axis" text-anchor="end">${this._fmt(v, yDigits)}</text>`).join("");

    // Vertical ticks every 6 h in local time, midnight with weekday
    const lang = hass.locale?.language || "de";
    const wd = new Intl.DateTimeFormat(lang, { weekday: "short" });
    let ticks = "";
    const first = new Date(x0);
    first.setMinutes(0, 0, 0);
    for (let d = new Date(first); d.getTime() <= x1; d.setHours(d.getHours() + 1)) {
      const h = d.getHours();
      if (h % 6 !== 0 || d.getTime() < x0) continue;
      const x = X(d.getTime());
      const midnight = h === 0;
      ticks += `<line x1="${x}" x2="${x}" y1="${pad.t}" y2="${H - pad.b}" class="${midnight ? "grid strong" : "grid"}"/>
        <text x="${x}" y="${H - 6}" class="axis${midnight ? " bold" : ""}" text-anchor="middle">${midnight ? esc(wd.format(d)) : String(h).padStart(2, "0")}</text>`;
    }

    const color = COLORS[target];
    this._charts[target] = { points, X, Y, mid, W, H, pad, color };
    return `
      <div class="chart" data-target="${target}">
        <svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
          ${grid}${ticks}
          <path d="${band}" fill="${color}" opacity="0.18"/>
          <path d="${area}" fill="${color}" opacity="0.12"/>
          <path d="${line("p50")}" fill="none" stroke="${color}" stroke-width="2.5" stroke-linejoin="round"/>
          <line x1="${X(now)}" x2="${X(now)}" y1="${pad.t}" y2="${H - pad.b}" class="now"/>
          <text x="${pad.l + 4}" y="10" class="axis">kW</text>
          <g class="hover" style="display:none">
            <line class="hline" y1="${pad.t}" y2="${H - pad.b}"/>
            <circle r="4" fill="${color}" stroke="var(--card-background-color, #fff)" stroke-width="2"/>
          </g>
          <rect x="${pad.l}" y="0" width="${W - pad.l - pad.r}" height="${H}" fill="transparent" class="overlay"/>
        </svg>
        <div class="tooltip" style="display:none"></div>
        <div class="legend"><span><i style="background:${color}"></i>P50 ${esc(t(hass, "expected"))}</span>
          <span><i class="band" style="background:${color}"></i>P10–P90 ${esc(t(hass, "range"))}</span></div>
      </div>`;
  }

  _bindHover(el) {
    const chart = this._charts[el.dataset.target];
    if (!chart) return;
    const overlay = el.querySelector(".overlay");
    const hover = el.querySelector(".hover");
    const tip = el.querySelector(".tooltip");
    const lang = this._hass.locale?.language || "de";
    const tf = new Intl.DateTimeFormat(lang, { weekday: "short", hour: "2-digit", minute: "2-digit" });
    const move = (ev) => {
      const rect = overlay.getBoundingClientRect();
      const x = ev.clientX - rect.left + chart.pad.l;
      let best = chart.points[0];
      for (const p of chart.points) {
        if (Math.abs(chart.X(chart.mid(p)) - x) < Math.abs(chart.X(chart.mid(best)) - x)) best = p;
      }
      const px = chart.X(chart.mid(best));
      const py = chart.Y(best.p50);
      hover.style.display = "";
      hover.querySelector("line").setAttribute("x1", px);
      hover.querySelector("line").setAttribute("x2", px);
      hover.querySelector("circle").setAttribute("cx", px);
      hover.querySelector("circle").setAttribute("cy", py);
      const digits = best.p90 >= 100 ? 0 : best.p90 >= 10 ? 1 : 2;
      tip.innerHTML = `<b>${esc(tf.format(new Date(best.t)))}</b><br>
        ${this._fmt(best.p50, digits)} kW <span class="dim">(${this._fmt(best.p10, digits)}–${this._fmt(best.p90, digits)})</span>`;
      tip.style.display = "";
      const left = Math.min(Math.max(px - tip.offsetWidth / 2, 0), chart.W - tip.offsetWidth);
      tip.style.left = `${left}px`;
    };
    const leave = () => {
      hover.style.display = "none";
      tip.style.display = "none";
    };
    overlay.addEventListener("pointermove", move);
    overlay.addEventListener("pointerdown", move);
    overlay.addEventListener("pointerleave", leave);
  }
}

const STYLE = `
  :host { display: block; }
  ha-card { overflow: hidden; }
  .header { padding: 16px 16px 0; font-size: 1.25rem; font-weight: 500; color: var(--primary-text-color); }
  .content { padding: 8px 16px 12px; }
  section + section { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--divider-color); }
  .title { display: flex; align-items: center; gap: 8px; font-weight: 500; color: var(--primary-text-color); margin-bottom: 8px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
  .badge { margin-left: auto; font-size: 0.75rem; padding: 2px 8px; border-radius: 10px; cursor: pointer;
           background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .badge.warn { background: var(--warning-color, #ffa600); color: #fff; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(84px, 1fr)); gap: 6px; margin-bottom: 8px; }
  .kpi { cursor: pointer; padding: 6px 8px; border-radius: 10px; background: var(--secondary-background-color, rgba(127,127,127,.08)); }
  .kpi .value { font-size: 1.1rem; font-weight: 500; color: var(--primary-text-color); white-space: nowrap; }
  .kpi .unit { font-size: 0.75rem; font-weight: 400; color: var(--secondary-text-color); }
  .kpi .label { font-size: 0.75rem; color: var(--secondary-text-color); }
  .chart { position: relative; }
  svg { display: block; touch-action: pan-y; }
  .grid { stroke: var(--divider-color, #ddd); stroke-width: 1; }
  .grid.strong { stroke: var(--secondary-text-color); opacity: .45; }
  .axis { font-size: 10px; fill: var(--secondary-text-color); }
  .axis.bold { font-weight: 600; }
  .now { stroke: var(--primary-color); stroke-width: 1.5; stroke-dasharray: 3 3; }
  .hline { stroke: var(--secondary-text-color); stroke-width: 1; opacity: .6; }
  .tooltip { position: absolute; top: 0; pointer-events: none; white-space: nowrap; font-size: 0.8rem; line-height: 1.35;
             padding: 4px 8px; border-radius: 6px; background: var(--card-background-color, #fff);
             color: var(--primary-text-color); box-shadow: 0 1px 4px rgba(0,0,0,.25); }
  .tooltip .dim { color: var(--secondary-text-color); }
  .legend { display: flex; gap: 14px; font-size: 0.75rem; color: var(--secondary-text-color); margin-top: 2px; padding-left: 44px; }
  .legend i { display: inline-block; width: 12px; height: 3px; vertical-align: middle; margin-right: 4px; border-radius: 2px; }
  .legend i.band { height: 8px; opacity: .3; }
  .msg { color: var(--secondary-text-color); padding: 8px 0; }
`;

class EnergyAgentCardEditor extends HTMLElement {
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
    const hass = this._hass;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => t(this._hass, { device_id: "community" }[s.name] || s.name);
      this._form.addEventListener("value-changed", (ev) => {
        const config = { ...ev.detail.value };
        for (const k of Object.keys(config)) if (config[k] === "" || config[k] === undefined) delete config[k];
        this._config = config;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = hass;
    this._form.schema = [
      { name: "device_id", selector: { device: { filter: { integration: DOMAIN } } } },
      {
        name: "target",
        selector: {
          select: {
            mode: "dropdown",
            options: [
              { value: "both", label: t(hass, "both") },
              { value: "generation", label: t(hass, "generation") },
              { value: "consumption", label: t(hass, "consumption") },
            ],
          },
        },
      },
      { name: "hours", selector: { number: { min: 6, max: 72, step: 6, mode: "slider", unit_of_measurement: "h" } } },
      { name: "title", selector: { text: {} } },
    ];
    this._form.data = { target: "both", hours: 48, ...this._config };
  }
}

if (!customElements.get("energy-agent-card")) {
  customElements.define("energy-agent-card", EnergyAgentCard);
  customElements.define("energy-agent-card-editor", EnergyAgentCardEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "energy-agent-card",
    name: "energy agent Prognose",
    description: "Prognose der Energiegemeinschaft: Kennzahlen und 48-h-Verlauf mit P10–P90-Band.",
    preview: true,
    documentationURL: "https://app.energy-agent.at/api/v0/docs",
  });
  console.info(`%c energy-agent-card ${CARD_VERSION} `, "background:#f39c12;color:#fff;border-radius:3px");
}
