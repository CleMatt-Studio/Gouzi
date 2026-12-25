/**
 * Carte des formulaires de Gouzi : Détails, Modifier, Saisie après coup,
 * jours plus anciens, corbeille, bébé et parents.
 *
 * Elle affiche des boutons, et ouvre un formulaire quand on les touche ou quand
 * l'adresse se termine par :
 *   #gouzi-details     ma dernière saisie
 *   #gouzi-ligne-3     la troisième ligne du journal (la première est 1)
 *   #gouzi-chrono      la tétée en cours
 *   #gouzi-dodo        le dernier sommeil
 *   #gouzi-biberon     le dernier repas, si c'est un biberon
 *   #gouzi-tummy       le dernier tummy time
 *   #gouzi-cordon      la saisie « Cordon tombé »
 *   #gouzi-mesure      une mesure, ou #gouzi-mesure-weight pour le poids
 *   #gouzi-medicament, #gouzi-note, #gouzi-favoris, #gouzi-relais
 *   #gouzi-apres-coup, #gouzi-ancien, #gouzi-corbeille, #gouzi-identite
 *
 * Deux cartes n'ouvrent rien elles-mêmes. `relay: true` montre le relais, et
 * disparaît quand il n'y a rien à lire. `home: true` ramène au dashboard par
 * défaut du compte : c'est l'onglet en forme de maison. Cet onglet est le premier,
 * donc HA l'ouvre aussi quand on arrive par la barre latérale : la carte mène
 * alors à la vue suivante, « Saisir ».
 *
 * Ce qui est tapé reste sur ce téléphone jusqu'à « Enregistrer ». Les droits et
 * les contrôles sont dans l'intégration ; la carte ne fait que les demander.
 */

const PREFIX = "#gouzi-";
const TYPES = [
  ["breastfeeding", "switch.gouzi_afficher_tetee", "repas"],
  ["bottle", "switch.gouzi_afficher_biberon", "repas"],
  ["solid", "switch.gouzi_diversification", "repas"],
  ["diaper", "switch.gouzi_afficher_couches", "couches"],
  ["sleep", "switch.gouzi_afficher_sommeil", "sommeil"],
  ["vitamin_d", "switch.gouzi_afficher_vitamine_d", "prune"],
  ["medicine", "switch.gouzi_afficher_medicaments", "prune"],
  ["vaccine", "switch.gouzi_afficher_medicaments", "prune"],
  ["bath", "switch.gouzi_afficher_bain", "prune"],
  ["cord", "binary_sensor.gouzi_cordon", "prune"],
  ["tummy_time", "switch.gouzi_afficher_tummy_time", "prune"],
  ["temperature", "switch.gouzi_afficher_mesures", "prune"],
  ["weight", "switch.gouzi_afficher_mesures", "prune"],
  ["height", "switch.gouzi_afficher_mesures", "prune"],
  ["head", "switch.gouzi_afficher_mesures", "prune"],
  ["note", "switch.gouzi_afficher_notes", "prune"],
];
const MEASURES = ["temperature", "weight", "height", "head"];
const MEDICINES = ["medicine", "vaccine"];
// Types sans deux côtés, mais avec une durée.
const TIMED = ["sleep", "tummy_time"];
const TEXTS = { medicine: ["name", "dose"], vaccine: ["name"], solid: ["food"] };
// Détails à cocher, à côté du nom.
const CHECKS = { solid: ["first_taste", "reaction"] };
const FAVORITES = 6;
const SUBTYPES = {
  diaper: ["pee", "poop", "mixed", "change"],
  sleep: ["night", "nap"],
  cord: ["cord_care", "cord_fallen"],
};
const DETAILS = {
  color: ["yellow", "green", "brown"],
  consistency: ["liquid", "soft", "hard"],
  pee_amount: ["little", "normal", "lot"],
};
const BUTTONS = {
  past: ["apres-coup", "mdi:clock-plus-outline"],
  older: ["ancien", "mdi:calendar-search"],
  trash: ["corbeille", "mdi:delete-restore"],
  identity: ["identite", "mdi:account-edit-outline"],
  measure: ["mesure", "mdi:scale-bathroom"],
  medicine: ["medicament", "mdi:medication-outline"],
  note: ["note", "mdi:note-text-outline"],
  favorites: ["favoris", "mdi:medication-outline"],
  relay: ["relais", "mdi:account-switch-outline"],
};

const STYLE = `
  :host { display: block; }
  * { box-sizing: border-box; }
  button, input, select, textarea { font: inherit; color: inherit; }
  button { cursor: pointer; border: 0; -webkit-tap-highlight-color: transparent; }
  :focus-visible { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .buttons { display: grid; gap: 16px; }
  .open, .row {
    display: flex; align-items: center; gap: 12px; width: 100%; min-height: 56px;
    padding: 8px 20px 8px 8px; border-radius: 28px; text-align: left; font-size: 18px;
    font-weight: 700; background: var(--ha-card-background, var(--card-background-color));
    color: var(--primary-text-color);
  }
  .relay { padding-block: 0; }
  .relay .disc { background: var(--gouzi-prune, var(--primary-color)); color: var(--gouzi-on-prune, #fff); }
  .relay .lines { min-width: 0; line-height: 1.25; }
  .relay .titles {
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    font-size: 14px; font-weight: 400; color: var(--secondary-text-color);
  }
  .disc {
    flex: none; display: grid; place-items: center; width: 40px; height: 40px;
    border-radius: 50%; background: var(--secondary-background-color);
  }
  dialog {
    width: min(100vw, 560px); max-width: none; max-height: 92dvh; margin: auto auto 0;
    padding: 0; border: 0; border-radius: 28px 28px 0 0; overflow: auto;
    overscroll-behavior: contain; background: var(--primary-background-color);
    color: var(--primary-text-color); font-size: 18px;
    font-family: var(--ha-font-family-body, system-ui, sans-serif);
  }
  dialog::backdrop { background: rgb(0 0 0 / 55%); }
  @media (min-width: 600px) { dialog { margin: auto; border-radius: 28px; } }
  header {
    position: sticky; top: 0; z-index: 1; display: flex; align-items: center; gap: 12px;
    padding: 12px 12px 12px 20px; background: var(--primary-background-color);
  }
  h2 { flex: 1; margin: 0; font-size: 22px; line-height: 1.2; }
  .close {
    flex: none; display: grid; place-items: center; width: 48px; height: 48px;
    border-radius: 50%; background: var(--secondary-background-color);
  }
  form, .list { display: grid; gap: 20px; padding: 4px 20px 24px; }
  .list { gap: 12px; }
  .hint { margin: 0; font-size: 16px; color: var(--secondary-text-color); }
  .field { display: grid; gap: 8px; min-width: 0; margin: 0; padding: 0; border: 0; }
  .field > span, legend { padding: 0; font-size: 16px; font-weight: 600; }
  legend { margin-bottom: 8px; }
  .pair { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  input:not([type=checkbox], [type=radio]), select, textarea {
    width: 100%; min-width: 0; min-height: 56px; padding: 12px 16px; font-size: 18px;
    border: 2px solid transparent; border-radius: 18px; appearance: none;
    background: var(--ha-card-background, var(--card-background-color));
  }
  textarea { min-height: 88px; resize: vertical; }
  .stepper { display: grid; grid-template-columns: 56px 1fr 56px; gap: 12px; }
  .stepper input { text-align: center; }
  .stepper button { min-height: 56px; border-radius: 18px; background: var(--secondary-background-color); }
  .chips { display: flex; flex-wrap: wrap; gap: 10px; }
  .chip {
    position: relative; display: grid; place-items: center; min-height: 48px;
    padding: 8px 18px; border-radius: 24px; font-size: 17px; font-weight: 600;
    background: var(--ha-card-background, var(--card-background-color));
  }
  .chip input { position: absolute; inset: 0; margin: 0; opacity: 0; cursor: pointer; }
  .chip:has(:checked) { background: var(--primary-color); color: var(--text-primary-color); }
  .chip:has(:focus-visible) { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .check { display: flex; align-items: center; gap: 12px; min-height: 48px; font-size: 18px; }
  .check input { width: 28px; height: 28px; accent-color: var(--primary-color); }
  .actions { display: grid; gap: 12px; }
  .main, .danger {
    min-height: 56px; border-radius: 28px; font-size: 18px; font-weight: 700;
    background: var(--primary-color); color: var(--text-primary-color);
  }
  .danger { background: var(--secondary-background-color); color: var(--primary-text-color); }
  button:disabled { opacity: .5; cursor: default; }
  .error {
    margin: 0; padding: 14px 16px; border-radius: 18px; font-weight: 600;
    background: var(--gouzi-alerte-voile, var(--secondary-background-color));
    color: var(--gouzi-alerte-encre, var(--error-color));
  }
  .row { font-weight: 600; }
  .row .text { flex: 1; min-width: 0; }
  .row small { display: block; font-size: 15px; font-weight: 400; color: var(--secondary-text-color); }
  .row time { flex: none; }
  .row .disc { color: #fff; }
  [hidden] { display: none !important; }
`;

/** Créer un élément : h("p", {className: "hint"}, "texte"). Jamais de HTML brut. */
function h(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

function icon(name) {
  const node = document.createElement("ha-icon");
  node.setAttribute("icon", name);
  return node;
}

// Une vue peut avoir plusieurs cartes : la première seule ouvre les formulaires.
const cards = new Set();

// Chargés une fois pour toutes les cartes : HA ne rend les textes qu'au premier appel.
const texts = {};
function loadTexts(hass) {
  texts[hass.language] ??= Promise.all(
    ["selector", "exceptions"].map((part) => hass.loadBackendTranslation(part, "gouzi")),
  ).catch((error) => {
    delete texts[hass.language];
    throw error;
  });
  return texts[hass.language];
}

// Page d'où l'on vient, pour savoir si l'onglet de la maison a été touché.
let page = location.pathname;
let previous = null;
function followPage() {
  if (location.pathname === page) return;
  previous = page;
  page = location.pathname;
}
for (const event of ["location-changed", "popstate"]) window.addEventListener(event, followPage, true);

class GouziCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._onLocation = () => this._followHash();
    // Sans quoi HA retire la carte cachée, qui ne reviendrait plus.
    this.connectedWhileHidden = true;
  }

  setConfig(config) {
    this._relay = config.relay === true;
    this._home = config.home === true;
    this._entrance = config.entrance ?? "saisir";
    const buttons = config.buttons ?? (this._relay || this._home ? [] : ["past"]);
    if (!Array.isArray(buttons) || buttons.some((name) => !BUTTONS[name])) {
      throw new Error(`buttons: ${Object.keys(BUTTONS).join(", ")}`);
    }
    this._buttons = buttons;
    this._drawn = false;
    if (this._hass) this._draw();
  }

  /** HA envoie ses états en continu : ne jamais redessiner un formulaire ouvert. */
  set hass(hass) {
    const language = this._hass?.language;
    this._hass = hass;
    if (!this._drawn || language !== hass.language) this._draw();
    if (this._relay) this._updateRelay();
  }

  /** HA le dit quand le dashboard est en cours de modification. */
  set preview(preview) {
    const finished = this._preview && !preview;
    this._preview = preview;
    if (this._home && finished && this.isConnected) this._goHome();
    if (this._relay && this._hass) this._updateRelay();
  }

  /** Montrer ce que les autres ont noté, ou cacher la carte s'il n'y a rien. */
  _updateRelay() {
    const relay = this._attribute("sensor.gouzi_journal", "relay")?.[this._hass.user.name];
    const name = this.shadowRoot.querySelector(".relay .name");
    if (name) {
      const count = relay ? ` : ${relay.count} ${this._t("to_read")}` : "";
      name.textContent = this._t("open_relay") + count;
      name.nextSibling.textContent = relay?.text ?? this._t("empty_relay");
    }
    // Toujours visible pendant une modification, sinon on ne pourrait pas la déplacer.
    const hidden = !relay && !this._preview;
    if (this.hidden === hidden) return;
    this.hidden = hidden;
    this.dispatchEvent(new Event("card-visibility-changed", { bubbles: true, composed: true }));
  }

  getCardSize() {
    return this._buttons.length;
  }

  getGridOptions() {
    return { columns: 12, rows: "auto" };
  }

  static getStubConfig() {
    return { buttons: ["past"] };
  }

  connectedCallback() {
    if (this._home) {
      // Pendant une modification, rester sur l'onglet pour pouvoir le régler.
      if (this._preview || new URLSearchParams(location.search).has("edit")) return;
      this._goHome();
      return;
    }
    // Le relais peut se cacher : il laisse les formulaires aux autres cartes.
    if (this._relay) return;
    cards.add(this);
    window.addEventListener("location-changed", this._onLocation);
    window.addEventListener("popstate", this._onLocation);
    window.addEventListener("hashchange", this._onLocation);
    if (this._hass) this._followHash();
  }

  _goHome() {
    followPage();
    const [, dashboard, view] = location.pathname.split("/");
    const [, from, fromView] = (previous ?? "").split("/");
    const touched = from === dashboard && fromView && fromView !== view;
    // Remplacer l'adresse : « Retour » ramène à Gouzi, pas à cet onglet.
    history.replaceState(null, "", touched ? "/" : `/${dashboard}/${this._entrance}`);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: true } }));
  }

  disconnectedCallback() {
    window.removeEventListener("location-changed", this._onLocation);
    window.removeEventListener("popstate", this._onLocation);
    window.removeEventListener("hashchange", this._onLocation);
    this._close();
    cards.delete(this);
    for (const card of cards) card._followHash();
  }

  async _draw() {
    this._drawn = true;
    const [localize] = await loadTexts(this._hass);
    this._localize = localize;
    if (this._relay) {
      const name = h("div", { className: "name" });
      const lines = h("div", { className: "lines" }, name, h("div", { className: "titles" }));
      const disc = h("span", { className: "disc" }, icon("mdi:account-switch-outline"));
      const open = { className: "open relay", type: "button", onclick: () => this._go(`${PREFIX}relais`) };
      this.shadowRoot.replaceChildren(h("style", { textContent: STYLE }), h("button", open, disc, lines));
      this._updateRelay();
      return;
    }
    this._dialog = h("dialog");
    this._dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      this._leave();
    });
    // Toucher à côté ferme, sauf si quelque chose a été saisi.
    this._dialog.addEventListener("click", (event) => {
      if (event.target === this._dialog && !this._touched) this._leave();
    });
    this._dialog.addEventListener("input", () => (this._touched = true));
    this.shadowRoot.replaceChildren(
      h("style", { textContent: STYLE }),
      h(
        "div",
        { className: "buttons" },
        ...this._buttons.map((name) =>
          h(
            "button",
            {
              className: "open",
              type: "button",
              onclick: () => this._go(PREFIX + BUTTONS[name][0]),
            },
            h("span", { className: "disc" }, icon(BUTTONS[name][1])),
            this._t(`open_${name}`),
          ),
        ),
      ),
      this._dialog,
    );
    this._followHash();
  }

  _t(key) {
    return this._localize(`component.gouzi.selector.form.options.${key}`) || key;
  }

  _title(entry) {
    const kind = entry.subtype || entry.type;
    return this._hass.localize(`component.gouzi.entity.sensor.journal.state.${kind}`) || kind;
  }

  _go(hash) {
    history.pushState(null, "", hash);
    window.dispatchEvent(new Event("location-changed"));
  }

  /** Fermer retire le dièse, sans reculer plus loin que la vue. */
  _leave() {
    if (location.hash.startsWith(PREFIX)) {
      history.replaceState(null, "", location.pathname + location.search);
      window.dispatchEvent(new Event("location-changed"));
    }
    this._close();
  }

  _close() {
    this._shown = null;
    this._opening = null;
    if (this._dialog?.open) this._dialog.close();
  }

  _attribute(entityId, name) {
    return this._hass.states[entityId]?.attributes[name];
  }

  async _followHash() {
    if (!this._dialog || cards.values().next().value !== this) return;
    const hash = location.hash;
    if (!hash.startsWith(PREFIX)) {
      this._close();
      return;
    }
    if (hash === this._shown) return;
    this._shown = hash;
    // Une ouverture plus récente annule celle qui attend encore sa réponse.
    const opening = (this._opening = {});
    const current = () => this._opening === opening;
    const name = hash.slice(PREFIX.length);
    const measure = /^mesure(?:-(\w+))?$/.exec(name);
    const line = /^ligne-(\d+)$/.exec(name);
    const entryId = line
      ? this._attribute("sensor.gouzi_journal", "entries")?.[line[1] - 1]?.entry_id
      : {
          details: this._attribute("binary_sensor.gouzi_annulation_possible", "taps")?.[
            this._hass.user.name
          ]?.entry_id,
          chrono: this._attribute("sensor.gouzi_chrono", "entry_id"),
          dodo: this._attribute("binary_sensor.gouzi_dort", "entry_id"),
          biberon:
            this._attribute("sensor.gouzi_dernier_repas", "type") === "bottle" &&
            this._attribute("sensor.gouzi_dernier_repas", "entry_id"),
          tummy: this._attribute("binary_sensor.gouzi_tummy_time", "entry_id"),
          cordon:
            this._hass.states["binary_sensor.gouzi_cordon"]?.state === "off" &&
            this._attribute("binary_sensor.gouzi_cordon", "entry_id"),
        }[name];
    try {
      if (entryId) await this._openEntry(entryId, current);
      else if (name === "apres-coup") this._openPast();
      else if (measure) this._openPast("open_measure", MEASURES, measure[1]);
      else if (name === "medicament") this._openPast("open_medicine", MEDICINES);
      else if (name === "note") this._openPast("open_note", ["note"]);
      else if (name === "favoris") this._openFavorites();
      else if (name === "relais") await this._openRelay(current);
      else if (name === "ancien") await this._openDay(current);
      else if (name === "corbeille") await this._openTrash(current);
      else if (name === "identite") await this._openIdentity(current);
      else this._show(this._t("nothing"), h("form", {}, h("p", { className: "hint" }, this._t("nothing_here"))));
    } catch (error) {
      if (current()) this._show(this._t("problem"), h("form", {}, this._problem(error)));
    }
  }

  _show(title, body) {
    this._touched = false;
    this._dialog.replaceChildren(
      h(
        "header",
        {},
        h("h2", {}, title),
        h(
          "button",
          { className: "close", type: "button", ariaLabel: this._t("close"), onclick: () => this._leave() },
          icon("mdi:close"),
        ),
      ),
      body,
    );
    if (!this._dialog.open) this._dialog.showModal();
    this._dialog.scrollTop = 0;
  }

  _read(command, data = {}) {
    return this._hass.callWS({ type: `gouzi/${command}`, ...data });
  }

  /** Appeler une action sans la bulle d'erreur de HA : le formulaire l'affiche. */
  _act(action, data) {
    return this._hass.callService("gouzi", action, data, undefined, false);
  }

  _problem(error) {
    const key = error?.translation_key;
    const known =
      key && this._hass.localize(`component.gouzi.exceptions.${key}.message`, error.translation_placeholders);
    return h("p", { className: "error", role: "alert" }, known || error?.message || this._t("problem"));
  }

  /** Construire un formulaire dont l'envoi ne part qu'une fois à la fois. */
  _form(fields, label, submit, ...more) {
    const alert = h("div");
    const buttons = [h("button", { className: "main" }, label), ...more];
    const form = h("form", { noValidate: false }, ...fields, alert, h("div", { className: "actions" }, ...buttons));
    form.run = async (work) => {
      if (form.busy) return;
      form.busy = true;
      buttons.forEach((button) => (button.disabled = true));
      alert.replaceChildren();
      try {
        await work();
        this._leave();
      } catch (error) {
        alert.replaceChildren(this._problem(error));
        alert.scrollIntoView({ block: "center" });
      } finally {
        form.busy = false;
        buttons.forEach((button) => (button.disabled = false));
      }
    };
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      form.run(submit);
    });
    return form;
  }

  // Champs

  _input(label, props) {
    const input = h("input", props);
    return { input, node: h("label", { className: "field" }, h("span", {}, label), input) };
  }

  _minutes(key, seconds) {
    return this._input(this._t(key), {
      type: "number",
      inputMode: "decimal",
      min: 0,
      max: 1440,
      step: "any",
      value: seconds === null || seconds === undefined ? "" : String(Math.round(seconds / 6) / 10),
    });
  }

  /** Choix en pastilles. Un choix facultatif se retire en le touchant encore. */
  _chips(legend, options, value, { optional = false, onChange } = {}) {
    const name = `chips-${Math.random()}`;
    let chosen = value ?? null;
    const inputs = options.map(([key, label]) => {
      const input = h("input", { type: optional ? "checkbox" : "radio", name, value: key, checked: key === chosen });
      input.addEventListener("change", () => {
        chosen = input.checked ? key : null;
        for (const other of inputs) other.input.checked = other.input.value === chosen;
        onChange?.(chosen);
      });
      return { input, node: h("label", { className: "chip" }, input, label) };
    });
    return {
      get value() {
        return chosen;
      },
      set value(key) {
        chosen = key;
        for (const other of inputs) other.input.checked = other.input.value === chosen;
      },
      node: h(
        "fieldset",
        { className: "field" },
        h("legend", {}, legend),
        h("div", { className: "chips" }, ...inputs.map((item) => item.node)),
      ),
    };
  }

  // Heures, toujours dans le fuseau de Home Assistant

  _parts(date) {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: this._hass.config.time_zone,
      hourCycle: "h23",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    }).formatToParts(date);
    return Object.fromEntries(parts.map((part) => [part.type, part.value]));
  }

  _local(date) {
    const p = this._parts(date);
    return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
  }

  _when(iso) {
    return new Intl.DateTimeFormat(this._hass.language, {
      timeZone: this._hass.config.time_zone,
      weekday: "long",
      day: "numeric",
      month: "long",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(iso));
  }

  // Modifier et Détails

  async _openEntry(entryId, current) {
    const entry = await this._read("entry", { entry_id: entryId });
    if (!current()) return;
    this._show(this._title(entry), entry.can_edit ? this._entryForm(entry) : this._entryText(entry));
  }

  _entryText(entry) {
    return h(
      "form",
      {},
      h("p", { className: "hint" }, `${this._when(entry.started_at)}, ${entry.author}`),
      entry.note ? h("p", {}, entry.note) : null,
      h("p", { className: "hint" }, this._t("not_yours")),
    );
  }

  _entryForm(entry) {
    const form = this._entryFields(entry);
    const stop = entry.ended_at === null;
    const remove = h("button", { className: "danger", type: "button" }, this._t(stop ? "abandon" : "delete"));
    const node = this._form(
      [h("p", { className: "hint" }, `${this._when(entry.started_at)}, ${entry.author}`), ...form.nodes],
      this._t("save"),
      async () => {
        const { ended_at: end, ...changes } = form.changes();
        if (stop) {
          if (Object.keys(changes).length) await this._act("modifier", { entry_id: entry.entry_id, ...changes });
          if (end) await this._act("terminer", { type: entry.type, ended_at: end });
        } else if (end || Object.keys(changes).length) {
          await this._act("modifier", { entry_id: entry.entry_id, ...changes, ...(end && { ended_at: end }) });
        }
      },
      remove,
    );
    remove.onclick = () => node.run(() => this._act("supprimer", { entry_id: entry.entry_id }));
    return node;
  }

  /** Champs d'une saisie. `changes()` ne rend que ce qui a changé. */
  _entryFields(entry) {
    const nodes = [];
    const readers = [];
    const compare = (name, read, before) =>
      readers.push((changes) => {
        const value = read();
        if (value !== before) changes[name] = value;
      });
    const running = entry.ended_at === null;

    if (SUBTYPES[entry.type]) {
      const chips = this._chips(this._t("kind"), this._subtypes(entry.type), entry.subtype);
      nodes.push(chips.node);
      compare("subtype", () => chips.value, entry.subtype);
    }
    const start = this._input(this._t("start"), {
      type: "datetime-local",
      required: true,
      value: this._local(new Date(entry.started_at)),
    });
    nodes.push(start.node);
    compare("started_at", () => start.input.value, start.input.value);

    if (TIMED.includes(entry.type) || running) {
      const end = this._input(this._t(running ? "end_forgotten" : "end"), {
        type: "datetime-local",
        required: !running,
        value: running ? "" : this._local(new Date(entry.ended_at)),
      });
      nodes.push(end.node);
      compare("ended_at", () => end.input.value, end.input.value);
    } else if (entry.type === "breastfeeding") {
      const left = this._minutes("left", entry.left_seconds);
      const right = this._minutes("right", entry.right_seconds);
      nodes.push(h("div", { className: "pair" }, left.node, right.node));
      const read = (side) => Number(side.input.value || 0);
      compare("left_minutes", () => read(left), read(left));
      compare("right_minutes", () => read(right), read(right));
    }
    if (entry.value !== null) {
      const amount = this._value(entry.type, entry.value);
      nodes.push(amount.node);
      compare("value", () => Number(amount.input.value), entry.value);
    }
    if (TEXTS[entry.type]) {
      const texts = this._texts(entry.type, entry.details);
      nodes.push(...texts.nodes);
      const before = JSON.stringify(texts.read());
      readers.push((changes) => {
        if (JSON.stringify(texts.read()) !== before) changes.details = texts.read();
      });
    }
    if (entry.type === "diaper") {
      const chips = Object.entries(DETAILS).map(([name, values]) => [
        name,
        this._chips(
          this._t(name),
          values.map((value) => [value, this._t(value)]),
          entry.details[name],
          { optional: true },
        ),
      ]);
      const irritation = this._check("irritation", entry.details.irritation);
      nodes.push(...chips.map(([, item]) => item.node), irritation.node);
      const read = () =>
        Object.fromEntries(
          [...chips.map(([name, item]) => [name, item.value]), ["irritation", irritation.input.checked]].filter(
            ([, value]) => value,
          ),
        );
      const before = JSON.stringify(read());
      readers.push((changes) => {
        if (JSON.stringify(read()) !== before) changes.details = read();
      });
    } else if (entry.needs_check || entry.details.checked) {
      const checked = this._check("checked", entry.details.checked);
      nodes.push(checked.node);
      readers.push((changes) => {
        if (checked.input.checked !== Boolean(entry.details.checked)) {
          changes.details = checked.input.checked ? { checked: true } : {};
        }
      });
    }
    const note = this._note(entry.type, entry.note);
    nodes.push(note.node);
    compare("note", () => note.input.value.trim() || null, entry.note ?? null);
    if (entry.type === "note") {
      const star = this._check("starred", entry.starred);
      nodes.push(star.node);
      compare("starred", () => star.input.checked, entry.starred);
    }
    return {
      nodes,
      changes: () => {
        const changes = {};
        for (const read of readers) read(changes);
        return changes;
      },
    };
  }

  _subtypes(type) {
    return SUBTYPES[type].map((subtype) => [subtype, this._title({ type, subtype })]);
  }

  _check(key, checked) {
    const input = h("input", { type: "checkbox", checked: Boolean(checked) });
    return { input, node: h("label", { className: "check" }, input, this._t(key)) };
  }

  _note(type, value) {
    const input = h("textarea", { value: value ?? "", rows: type === "note" ? 4 : 2, required: type === "note" });
    return { input, node: h("label", { className: "field" }, h("span", {}, this._t("note")), input) };
  }

  /** Nom, dose ou aliment, écrits librement, et ce qui se coche avec. */
  _texts(type, details = {}) {
    const fields = TEXTS[type].map((name) => [
      name,
      this._input(this._t(name), {
        type: "text",
        maxLength: 100,
        required: type === "medicine" && name === "name",
        value: details[name] ?? "",
      }),
    ]);
    const checks = (CHECKS[type] ?? []).map((name) => [name, this._check(name, details[name])]);
    return {
      nodes: [...fields, ...checks].map(([, field]) => field.node),
      read: () =>
        Object.fromEntries(
          [
            ...fields.map(([name, field]) => [name, field.input.value.trim()]),
            ...checks.map(([name, check]) => [name, check.input.checked]),
          ].filter(([, value]) => value),
        ),
    };
  }

  /** Quantité bue, avec moins et plus, ou valeur d'une mesure. */
  _value(type, value) {
    const bottle = type === "bottle";
    const field = this._input(this._t(bottle ? "amount" : type), {
      type: "number",
      inputMode: "decimal",
      min: bottle ? 1 : 0,
      max: bottle ? 500 : 30000,
      step: "any",
      required: true,
      value: value ?? "",
    });
    if (!bottle) return field;
    const step = (key, name, amount) =>
      h(
        "button",
        {
          type: "button",
          ariaLabel: this._t(key),
          onclick: () => {
            field.input.value = Math.max(1, Number(field.input.value) + amount);
            this._touched = true;
          },
        },
        icon(name),
      );
    // Sinon, toucher le libellé reviendrait à toucher « moins ».
    field.input.id = "amount";
    field.node.htmlFor = "amount";
    const row = h("div", { className: "stepper" }, step("less", "mdi:minus", -10));
    field.input.replaceWith(row);
    row.append(field.input, step("more", "mdi:plus", 10));
    return field;
  }

  // Saisie après coup, mesure, médicament et note

  _openPast(title = "open_past", only = null, first = null) {
    const types = TYPES.filter(
      ([type, entityId]) =>
        (!only || only.includes(type)) && this._hass.states[entityId]?.state !== "off",
    );
    if (!types.length) {
      this._show(this._t(title), h("form", {}, h("p", { className: "hint" }, this._t("all_hidden"))));
      return;
    }
    const body = h("div");
    const labels = types.map(([type]) => [
      type,
      SUBTYPES[type] ? this._t(type) : this._title({ type }),
    ]);
    const chosen = types.some(([type]) => type === first) ? first : types[0][0];
    const chips = this._chips(this._t("what"), labels, chosen, {
      onChange: (type) => body.replaceChildren(this._pastForm(type, chips.node)),
    });
    body.append(this._pastForm(chosen, chips.node));
    chips.node.hidden = types.length === 1;
    this._show(this._t(title), body);
  }

  _pastForm(type, chooser) {
    const now = Date.now();
    const nodes = [chooser];
    const data = [];
    if (type === "diaper" || type === "cord") {
      const kind = this._chips(this._t("kind"), this._subtypes(type), SUBTYPES[type][0]);
      nodes.push(kind.node);
      data.push(() => ({ subtype: kind.value }));
    }
    // Ce qu'on vient écrire passe avant l'heure, qui est déjà la bonne.
    if (type === "bottle" || MEASURES.includes(type)) {
      const usual = type === "bottle" ? this._hass.states["number.gouzi_biberon_2"]?.state : null;
      const amount = this._value(type, usual);
      nodes.push(amount.node);
      data.push(() => ({ value: Number(amount.input.value) }));
    }
    if (TEXTS[type]) {
      const texts = this._texts(type);
      nodes.push(...texts.nodes);
      data.push(() => ({ details: texts.read() }));
    }
    const note = this._note(type);
    if (type === "note") {
      const star = this._check("starred", false);
      nodes.push(note.node, star.node);
      data.push(() => ({ starred: star.input.checked }));
    }
    const start = this._input(this._t("start"), {
      type: "datetime-local",
      required: true,
      value: this._local(new Date(now - ({ sleep: 3600e3, tummy_time: 300e3 }[type] ?? 0))),
    });
    nodes.push(start.node);
    data.push(() => ({ started_at: start.input.value }));
    if (TIMED.includes(type)) {
      const end = this._input(this._t("end"), {
        type: "datetime-local",
        required: true,
        value: this._local(new Date(now)),
      });
      nodes.push(end.node);
      data.push(() => ({ ended_at: end.input.value }));
    }
    if (type === "breastfeeding") {
      const left = this._minutes("left");
      const right = this._minutes("right");
      nodes.push(h("div", { className: "pair" }, left.node, right.node));
      let moved = false;
      start.input.addEventListener("input", () => (moved = true));
      // Sans heure choisie, la tétée vient de finir.
      const guess = () => {
        const total = Number(left.input.value) + Number(right.input.value);
        if (!moved) start.input.value = this._local(new Date(now - total * 60e3));
      };
      left.input.addEventListener("input", guess);
      right.input.addEventListener("input", guess);
      data.push(() => ({
        ...(left.input.value && { left_minutes: Number(left.input.value) }),
        ...(right.input.value && { right_minutes: Number(right.input.value) }),
      }));
    }
    if (type !== "note") nodes.push(note.node);
    data.push(() => (note.input.value.trim() ? { note: note.input.value.trim() } : {}));
    return this._form(nodes, this._t("save"), () =>
      this._act("enregistrer_apres_coup", Object.assign({ type }, ...data.map((read) => read()))),
    );
  }

  // Jours plus anciens et corbeille

  _row(row, onclick) {
    const domain = TYPES.find(([type]) => type === row.type)?.[2] ?? "prune";
    const disc = h("span", { className: "disc" }, icon(row.icon));
    disc.style.background = `var(--gouzi-${domain}, var(--primary-color))`;
    disc.style.color = `var(--gouzi-on-${domain}, var(--text-primary-color))`;
    return h(
      "button",
      { className: "row", type: "button", onclick },
      disc,
      h(
        "span",
        { className: "text" },
        row.title,
        h("small", {}, [row.summary, row.author].filter(Boolean).join(", ")),
        row.note ? h("small", {}, `« ${row.note} »`) : null,
      ),
      h("time", {}, this._local(new Date(row.started_at)).slice(11)),
    );
  }

  async _openDay(current, day = this._local(new Date()).slice(0, 10)) {
    const date = this._input(this._t("day"), {
      type: "date",
      value: day,
      max: this._local(new Date()).slice(0, 10),
      required: true,
    });
    const rows = h("div", { className: "list", style: "padding: 0" });
    let wanted = day;
    const load = async () => {
      if (!date.input.value) return;
      wanted = date.input.value;
      const asked = wanted;
      try {
        const entries = await this._read("day", { day: asked });
        // Deux dates choisies vite : seule la dernière compte.
        if (!current() || asked !== wanted) return;
        rows.replaceChildren(
          ...(entries.length
            ? entries.map((row) => this._row(row, () => this._openEntry(row.entry_id, current).catch(fail)))
            : [h("p", { className: "hint" }, this._t("empty_day"))]),
        );
      } catch (error) {
        fail(error);
      }
    };
    const fail = (error) => rows.replaceChildren(this._problem(error));
    date.input.addEventListener("change", load);
    await load();
    if (current()) this._show(this._t("open_older"), h("div", { className: "list" }, date.node, rows));
  }

  async _openTrash(current) {
    const entries = await this._read("trash");
    if (!current()) return;
    const list = h("div", { className: "list" }, h("p", { className: "hint" }, this._t("trash_hint")));
    if (!entries.length) list.append(h("p", {}, this._t("empty_trash")));
    for (const entry of entries) {
      const node = this._row({ ...entry, author: this._when(entry.started_at) }, async () => {
        node.disabled = true;
        try {
          await this._act("restaurer", { entry_id: entry.entry_id });
          this._leave();
        } catch (error) {
          node.disabled = false;
          node.after(this._problem(error));
        }
      });
      node.querySelector("time").replaceWith(h("span", {}, this._t("restore")));
      list.append(node);
    }
    this._show(this._t("open_trash"), list);
  }

  // Relais et médicaments favoris

  async _openRelay(current) {
    const entries = await this._read("relay");
    if (!current()) return;
    const list = h("div", { className: "list" });
    list.append(h("p", { className: "hint" }, this._t(entries.length ? "relay_hint" : "empty_relay")));
    const open = (row) => () =>
      this._openEntry(row.entry_id, current).catch((error) => list.append(this._problem(error)));
    list.append(...entries.map((row) => this._row(row, open(row))));
    this._show(this._t("open_relay"), list);
  }

  _openFavorites() {
    const saved = this._attribute("sensor.gouzi_medicaments", "favorites") ?? [];
    const lines = Array.from({ length: FAVORITES }, (_, index) =>
      ["name", "dose"].map((key) =>
        this._input(`${this._t(key)} ${index + 1}`, {
          type: "text",
          maxLength: 100,
          value: saved[index]?.[key] ?? "",
        }),
      ),
    );
    this._show(
      this._t("open_favorites"),
      this._form(
        [
          h("p", { className: "hint" }, this._t("favorites_hint")),
          ...lines.map((pair) => h("div", { className: "pair" }, ...pair.map((field) => field.node))),
        ],
        this._t("save"),
        () =>
          this._act("medicaments_favoris", {
            favorites: lines
              .map(([name, dose]) => ({ name: name.input.value.trim(), dose: dose.input.value.trim() }))
              .filter(({ name }) => name)
              .map(({ name, dose }) => (dose ? { name, dose } : { name })),
          }),
      ),
    );
  }

  // Bébé et parents

  async _openIdentity(current) {
    const saved = await this._read("identity");
    if (!current()) return;
    const name = this._input(this._t("baby_name"), { type: "text", required: true, value: saved.baby_name });
    const birth = this._input(this._t("birth_date"), {
      type: "date",
      value: saved.birth_date ?? "",
      max: this._local(new Date()).slice(0, 10),
    });
    const account = (key, value) => {
      const select = h(
        "select",
        {},
        h("option", { value: "" }, this._t("nobody")),
        ...saved.accounts.map((user) => h("option", { value: user.id }, user.name || user.id)),
      );
      select.value = value ?? "";
      return { select, node: h("label", { className: "field" }, h("span", {}, this._t(key)), select) };
    };
    const dad = account("dad", saved.dad_user);
    const mum = account("mum", saved.mum_user);
    this._show(
      this._t("open_identity"),
      this._form([name.node, birth.node, dad.node, mum.node], this._t("save"), () =>
        this._act("identite", {
          baby_name: name.input.value,
          birth_date: birth.input.value || null,
          dad_user: dad.select.value || null,
          mum_user: mum.select.value || null,
        }),
      ),
    );
  }
}

// Polices du thème, livrées avec l'intégration : aucun appel réseau.
for (const [family, file, weight] of [
  ["Bagel Fat One", "bagel-fat-one-latin-400-normal", "400"],
  ["Atkinson Hyperlegible Next", "atkinson-hyperlegible-next-latin-wght-normal", "200 800"],
]) {
  document.fonts.add(
    new FontFace(family, `url(/gouzi/fonts/${file}.woff2) format("woff2")`, { weight, display: "swap" }),
  );
}

if (!customElements.get("gouzi-card")) {
  customElements.define("gouzi-card", GouziCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "gouzi-card", name: "Gouzi", description: "Formulaires de Gouzi" });
}
