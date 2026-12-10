/* EOS panel for Home Assistant (sidebar). Talks to /api/eos_ha/* via hass.callApi. */
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const fmtNum = (v, d = 2) => (v === null || v === undefined || Number.isNaN(Number(v))) ? "–" : Number(v).toLocaleString("de-DE", {maximumFractionDigits: d});
const fmtTime = (s) => s ? new Date(s).toLocaleString("de-DE", {weekday: "short", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit"}) : "–";

class EosHaPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: "open"});
    this._tab = "plan";
    this._overview = null;
    this._settings = null;
    this._msg = "";
    this._busy = false;
  }

  set hass(hass) { this._hass = hass; if (!this._loaded) this._loadAll(); }
  set panel(p) { this._panel = p; }

  connectedCallback() { this._render(); }

  async _loadAll() {
    this._loaded = true;
    await Promise.all([this._loadOverview(), this._loadSettings()]);
  }

  async _call(method, path, body) {
    return this._hass.callApi(method, path, body);
  }

  async _loadOverview() {
    try { this._overview = await this._call("GET", "eos_ha/overview"); }
    catch (e) { this._msg = `Plan konnte nicht geladen werden: ${e.message || e}`; }
    this._render();
  }

  async _loadSettings() {
    try { this._settings = await this._call("GET", "eos_ha/settings"); }
    catch (e) { this._msg = `Einstellungen konnten nicht geladen werden: ${e.message || e}`; }
    this._render();
  }

  async _run() {
    this._busy = true; this._msg = "EOS rechnet …"; this._render();
    try { await this._call("POST", "eos_ha/run"); this._msg = "Neu berechnet."; await this._loadOverview(); }
    catch (e) { this._msg = `Fehler: ${e.message || e}`; }
    this._busy = false; this._render();
  }

  _readForm() {
    const q = (sel) => this.shadowRoot.querySelector(sel);
    const planes = [...this.shadowRoot.querySelectorAll(".plane")].map((row) => ({
      peakpower: row.querySelector("[name=peakpower]").value,
      tilt: row.querySelector("[name=tilt]").value,
      azimuth: row.querySelector("[name=azimuth]").value,
      inverter_paco: row.querySelector("[name=inverter_paco]").value,
    }));
    const hasBattery = q("#has_battery").checked;
    const battery = hasBattery ? {
      capacity_wh: q("#capacity_wh").value,
      max_charge_w: q("#max_charge_w").value,
      max_discharge_w: q("#max_discharge_w").value,
      min_soc: q("#min_soc").value,
      max_soc: q("#max_soc").value,
      wear_cost_eur_kwh: q("#wear").value,
    } : null;
    return {
      planes,
      battery,
      inverter_ac_charge_w: q("#inv_ac").value,
      price_source: this._settings.price_source,
      fixed_price_eur_kwh: q("#fixed_price").value,
      feed_in_eur_kwh: q("#feed_in").value,
      annual_consumption_kwh: q("#annual").value,
    };
  }

  async _save() {
    this._busy = true; this._msg = "Speichere …"; this._render();
    try {
      await this._call("POST", "eos_ha/settings", this._readForm());
      this._msg = "Gespeichert und neu berechnet.";
      await this._loadSettings(); await this._loadOverview();
    } catch (e) {
      const body = e.body || {};
      const text = body.message || e.message || String(e);
      this._msg = text.startsWith("Gespeichert") ? text : `Nicht gespeichert: ${text}`;
    }
    this._busy = false; this._render();
  }

  _planeRow(p = {}) {
    return `<div class="plane">
      <label>kWp<input name="peakpower" type="number" step="0.1" value="${esc(p.peakpower)}"></label>
      <label>Neigung °<input name="tilt" type="number" value="${esc(p.tilt)}"></label>
      <label>Ausrichtung °<input name="azimuth" type="number" value="${esc(p.azimuth)}"></label>
      <label>WR W<input name="inverter_paco" type="number" value="${esc(p.inverter_paco)}"></label>
      <button class="rm">Entfernen</button></div>`;
  }

  _planTab() {
    const o = this._overview;
    if (!o) return "<p>Noch kein Plan. Mit „Neu berechnen“ startest du eine Berechnung.</p>";
    const instr = (o.instructions || []).slice(0, 24).map((i) =>
      `<tr><td>${fmtTime(i.time)}</td><td>${esc(i.mode)}</td><td>${fmtNum(i.factor, 1)}</td></tr>`).join("");
    const rows = (o.rows || []).slice(0, 36).map((r) =>
      `<tr><td>${fmtTime(r.time)}</td><td>${fmtNum(r.pv_wh, 0)}</td><td>${fmtNum(r.load_wh, 0)}</td>
       <td>${fmtNum(r.grid_import_wh, 0)}</td><td>${fmtNum(r.grid_export_wh, 0)}</td>
       <td>${fmtNum(r.price_kwh, 3)}</td><td>${fmtNum(r.soc_percent, 0)}</td></tr>`).join("");
    return `
      <div class="cards">
        <div class="card"><span>Gesamtkosten</span><b>${fmtNum(o.total_costs_amt)} €</b></div>
        <div class="card"><span>Erlöse</span><b>${fmtNum(o.total_revenues_amt)} €</b></div>
        <div class="card"><span>Verluste</span><b>${fmtNum(o.total_losses_wh, 0)} Wh</b></div>
        <div class="card"><span>Gültig bis</span><b>${fmtTime(o.valid_until)}</b></div>
      </div>
      <h3>Anweisungen</h3>
      <table><tr><th>Zeit</th><th>Modus</th><th>Faktor</th></tr>${instr || "<tr><td colspan=3>keine</td></tr>"}</table>
      <h3>Stündlich</h3>
      <table><tr><th>Zeit</th><th>PV Wh</th><th>Last Wh</th><th>Bezug Wh</th><th>Einsp. Wh</th><th>Preis €/kWh</th><th>SoC %</th></tr>${rows || "<tr><td colspan=7>keine</td></tr>"}</table>`;
  }

  _settingsTab() {
    const s = this._settings;
    if (!s) return "<p>Einstellungen werden geladen …</p>";
    const b = s.battery || {};
    return `
      <h3>PV-Flächen</h3>
      <div id="planes">${(s.planes || []).map((p) => this._planeRow(p)).join("")}</div>
      <button id="add_plane">Fläche hinzufügen</button>
      <h3>Akku</h3>
      <label class="row"><input id="has_battery" type="checkbox" ${s.battery ? "checked" : ""}> Akku vorhanden</label>
      <div class="grid">
        <label>Kapazität Wh<input id="capacity_wh" type="number" value="${esc(b.capacity_wh)}"></label>
        <label>Max. Laden W<input id="max_charge_w" type="number" value="${esc(b.max_charge_w)}"></label>
        <label>Max. Entladen W<input id="max_discharge_w" type="number" value="${esc(b.max_discharge_w)}"></label>
        <label>Mindest-SoC %<input id="min_soc" type="number" value="${esc(b.min_soc)}"></label>
        <label>Maximal-SoC %<input id="max_soc" type="number" value="${esc(b.max_soc)}"></label>
        <label>Verschleiß €/kWh<input id="wear" type="number" step="0.01" value="${esc(b.wear_cost_eur_kwh ?? 0.1)}"></label>
      </div>
      <h3>Allgemein</h3>
      <div class="grid">
        <label>AC-Laden aus dem Netz W<input id="inv_ac" type="number" value="${esc(s.inverter_ac_charge_w)}"></label>
        <label>Fester Preis €/kWh<input id="fixed_price" type="number" step="0.001" value="${esc(s.fixed_price_eur_kwh)}"></label>
        <label>Einspeisung €/kWh<input id="feed_in" type="number" step="0.001" value="${esc(s.feed_in_eur_kwh)}"></label>
        <label>Jahresverbrauch kWh<input id="annual" type="number" value="${esc(s.annual_consumption_kwh)}"></label>
      </div>
      <button id="save" class="primary" ${this._busy ? "disabled" : ""}>Speichern und neu berechnen</button>`;
  }

  _render() {
    if (!this.shadowRoot) return;
    const active = (t) => (this._tab === t ? "active" : "");
    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; padding: 16px; font-family: var(--paper-font-body1_-_font-family, sans-serif); color: var(--primary-text-color); }
        header { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
        h1 { font-size: 22px; margin: 0; flex: 1; }
        nav button { margin-right: 6px; }
        nav button.active { font-weight: 700; text-decoration: underline; }
        button { cursor: pointer; padding: 6px 12px; border-radius: 6px; border: 1px solid var(--divider-color, #888); background: var(--card-background-color, #fff); color: inherit; }
        button.primary { background: var(--primary-color, #03a9f4); color: #fff; border: none; margin-top: 12px; }
        table { width: 100%; border-collapse: collapse; font-size: 13px; margin-bottom: 12px; }
        th, td { border-bottom: 1px solid var(--divider-color, #ddd); padding: 4px 6px; text-align: right; }
        th:first-child, td:first-child { text-align: left; }
        .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 8px; margin-bottom: 12px; }
        .card { background: var(--card-background-color, #fff); border-radius: 10px; padding: 10px; box-shadow: var(--ha-card-box-shadow, none); }
        .card span { display: block; font-size: 12px; opacity: .7; }
        .card b { font-size: 18px; }
        .plane, .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; align-items: end; margin-bottom: 8px; }
        .row { display: flex; gap: 6px; align-items: center; margin: 6px 0; }
        label { display: flex; flex-direction: column; font-size: 12px; gap: 3px; }
        input[type=number] { padding: 6px; border-radius: 6px; border: 1px solid var(--divider-color, #888); background: transparent; color: inherit; }
        .msg { margin: 8px 0; font-size: 14px; }
      </style>
      <header>
        <h1>EOS – Akkudoktor</h1>
        <button id="refresh">Aktualisieren</button>
        <button id="run" ${this._busy ? "disabled" : ""}>Neu berechnen</button>
      </header>
      <nav>
        <button data-tab="plan" class="${active("plan")}">Plan</button>
        <button data-tab="settings" class="${active("settings")}">Einstellungen</button>
      </nav>
      <div class="msg">${esc(this._msg)}</div>
      ${this._tab === "plan" ? this._planTab() : this._settingsTab()}`;

    this.shadowRoot.querySelectorAll("nav button").forEach((btn) => btn.addEventListener("click", () => { this._tab = btn.dataset.tab; this._render(); }));
    this.shadowRoot.querySelector("#refresh").addEventListener("click", () => this._loadAll());
    this.shadowRoot.querySelector("#run").addEventListener("click", () => this._run());
    const save = this.shadowRoot.querySelector("#save");
    if (save) save.addEventListener("click", () => this._save());
    const add = this.shadowRoot.querySelector("#add_plane");
    if (add) add.addEventListener("click", () => {
      this.shadowRoot.querySelector("#planes").insertAdjacentHTML("beforeend", this._planeRow({tilt: 30, azimuth: 180, inverter_paco: 5000}));
      this._bindRemove();
    });
    this._bindRemove();
  }

  _bindRemove() {
    this.shadowRoot.querySelectorAll(".rm").forEach((btn) => btn.onclick = () => btn.closest(".plane").remove());
  }
}

customElements.define("eos-ha-panel", EosHaPanel);
