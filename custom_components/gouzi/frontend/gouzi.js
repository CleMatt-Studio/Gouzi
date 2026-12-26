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
 *   #gouzi-visite, #gouzi-medecins, #gouzi-album
 *   #gouzi-apres-coup, #gouzi-ancien, #gouzi-corbeille, #gouzi-identite
 *
 * Trois cartes n'ouvrent rien elles-mêmes. `curve: weight` (ou height, head) dessine
 * une mesure selon l'âge, avec les courbes de référence si la famille en a.
 * `relay: true` montre le relais, et disparaît quand il n'y a rien à lire. `home: true` ramène au dashboard par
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
// Mesures qui se lisent selon l'âge, et leur capteur.
const CURVES = {
  weight: "sensor.gouzi_poids",
  height: "sensor.gouzi_taille",
  head: "sensor.gouzi_perimetre_cranien",
};
// Lignes de référence, comme dans le carnet de santé.
const LINES = { 3: "3 %", 97: "97 %", "-2": "−2 σ", M: "M", "+2": "+2 σ" };
const MONTH = 30.4375;
const FAVORITES = 6;
const SUBTYPES = {
  diaper: ["pee", "poop", "mixed", "change"],
  sleep: ["night", "nap"],
  cord: ["cord_care", "cord_fallen"],
};
const DETAILS = {
  color: ["yellow", "green", "brown", "pale"],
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
  visit: ["visite", "mdi:stethoscope"],
  doctors: ["medecins", "mdi:stethoscope"],
  album: ["album", "mdi:book-heart-outline"],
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
  .check input { flex: none; width: 28px; height: 28px; accent-color: var(--primary-color); }
  .check small { display: block; font-size: 15px; color: var(--secondary-text-color); }
  .summary {
    display: grid; gap: 12px; padding: 20px; border-radius: 28px;
    background: var(--ha-card-background, var(--card-background-color));
  }
  .summary h3 { margin: 0; font-size: 18px; }
  .summary .danger { display: flex; align-items: center; justify-content: center; gap: 10px; }
  .after { display: grid; gap: 20px; padding: 0 20px 24px; }
  .curve { display: grid; gap: 12px; padding: 4px 4px 0; }
  .curve svg { width: 100%; height: auto; overflow: visible; }
  .curve text { font-size: 12px; fill: var(--secondary-text-color); }
  .curve .grid { stroke: var(--gouzi-trait, var(--divider-color)); stroke-width: 1; opacity: .5; }
  .curve .zone { fill: var(--gouzi-prune, var(--primary-color)); opacity: .12; }
  .curve .guide { fill: none; stroke: var(--gouzi-prune, var(--primary-color)); stroke-width: 1.2; opacity: .6; }
  .curve .mine { fill: none; stroke: var(--gouzi-prune, var(--primary-color)); stroke-width: 3; stroke-linejoin: round; }
  .curve .dot { fill: var(--gouzi-prune, var(--primary-color)); }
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

/** Créer un élément de dessin. */
function draw(tag, attributes = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

/** Avancer ou reculer une date « 2026-01-15 » d'un nombre de jours. */
function shiftDay(day, days) {
  const date = new Date(`${day}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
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
    if (config.curve && !CURVES[config.curve]) throw new Error(`curve: ${Object.keys(CURVES).join(", ")}`);
    this._curve = config.curve ?? null;
    this._entrance = config.entrance ?? "saisir";
    const buttons = config.buttons ?? (this._relay || this._home || this._curve ? [] : ["past"]);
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
    if (this._curve && this._localize) this._updateCurve();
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
    if (this._curve) {
      // La fenêtre s'ouvre par l'adresse : relire, au cas où un réglage a changé.
      this._onLocation = () => location.hash.startsWith("#graphique-") && this._localize && this._updateCurve(true);
      window.addEventListener("location-changed", this._onLocation);
      window.addEventListener("hashchange", this._onLocation);
      return;
    }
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
    if (this._curve) {
      this._drawing = h("div", { className: "curve" });
      this.shadowRoot.replaceChildren(h("style", { textContent: STYLE }), this._drawing);
      this._updateCurve(true);
      return;
    }
    this._dialog = h("dialog");
    this._dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      this._dismiss();
    });
    // Toucher à côté ferme, sauf si quelque chose a été saisi.
    this._dialog.addEventListener("click", (event) => {
      if (event.target === this._dialog && !this._touched) this._dismiss();
    });
    this._dialog.addEventListener("input", () => (this._touched = true));
    this.shadowRoot.replaceChildren(
      h("style", { textContent: STYLE }),
      h(
        "div",
        { className: "buttons" },
        ...this._buttons.filter((name) => name !== "album" || this._isParent()).map((name) =>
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

  _t(key, values) {
    return this._localize(`component.gouzi.selector.form.options.${key}`, values) || key;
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

  /** Quitter un formulaire : revenir à la liste d'où il vient, ou fermer. */
  _dismiss() {
    const back = this._back;
    this._back = null;
    if (back) back();
    else this._leave();
  }

  _close() {
    this._back = null;
    this._shown = null;
    this._opening = null;
    if (this._dialog?.open) this._dialog.close();
  }

  /** Cacher un bouton n'est qu'un confort : Gouzi vérifie les droits à chaque demande. */
  _isParent() {
    return this._attribute("sensor.gouzi_age", "parents")?.includes(this._hass.user.name) ?? true;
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
      else if (name === "medecins") await this._openDoctors(current);
      else if (name === "visite") await this._openVisit(current);
      else if (name === "album") await this._openAlbum(current);
      else if (name === "relais") await this._openRelay(current);
      else if (name === "ancien") await this._openDay(current);
      else if (name === "a-verifier") await this._openChecks(current);
      else if (name === "corbeille") await this._openTrash(current);
      else if (name === "identite") await this._openIdentity(current);
      else this._show(this._t("nothing"), h("form", {}, h("p", { className: "hint" }, this._t("nothing_here"))));
    } catch (error) {
      if (current()) this._show(this._t("problem"), h("form", {}, this._problem(error)));
    }
  }

  /** `back` rouvre la liste d'où l'on vient quand on quitte ce formulaire. */
  _show(title, body, back = null) {
    this._touched = false;
    this._back = back;
    this._dialog.replaceChildren(
      h(
        "header",
        {},
        h("h2", {}, title),
        h(
          "button",
          { className: "close", type: "button", ariaLabel: this._t("close"), onclick: () => this._dismiss() },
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
        this._dismiss();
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

  async _openEntry(entryId, current, back = null) {
    const entry = await this._read("entry", { entry_id: entryId });
    const visits = entry.type === "visit" ? await this._read("visits", { entry_id: entryId }) : null;
    if (!current()) return;
    const body = entry.can_edit ? this._entryForm(entry, visits) : this._entryText(entry);
    this._show(this._title(entry), visits ? this._withSummary(body, visits, current, entry) : body, back);
  }

  _entryText(entry) {
    return h(
      "form",
      {},
      h("p", { className: "hint" }, `${this._when(entry.started_at)}, ${entry.author}`),
      entry.type === "visit" ? h("p", {}, this._doctorName(entry.details)) : null,
      entry.note ? h("p", {}, entry.note) : null,
      h("p", { className: "hint" }, this._t("not_yours")),
    );
  }

  _entryForm(entry, visits) {
    const form = this._entryFields(entry, visits);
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
  _entryFields(entry, visits) {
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
    if (visits) {
      const doctor = this._doctor(visits.doctors, entry.details);
      nodes.push(doctor.node);
      const before = JSON.stringify(doctor.read());
      readers.push((changes) => {
        if (JSON.stringify(doctor.read()) !== before) changes.details = doctor.read();
      });
    }
    const start = this._input(this._startLabel(entry.type), {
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
      const star = this._check("starred", entry.starred, "starred_hint");
      const question = this._check("question", entry.details.question, "question_hint");
      nodes.push(star.node, question.node);
      compare("starred", () => star.input.checked, entry.starred);
      readers.push((changes) => {
        if (question.input.checked !== Boolean(entry.details.question)) {
          changes.details = question.input.checked ? { question: true } : {};
        }
      });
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

  _startLabel(type) {
    return this._t({ note: "time", visit: "date" }[type] ?? "start");
  }

  _check(key, checked, hint = null) {
    const input = h("input", { type: "checkbox", checked: Boolean(checked) });
    if (!hint) return { input, node: h("label", { className: "check" }, input, this._t(key)) };
    // Le nom seul est lu comme nom de la case, l'explication vient après.
    input.ariaLabel = this._t(key);
    input.ariaDescription = this._t(hint);
    return {
      input,
      node: h(
        "label",
        { className: "check" },
        input,
        h("span", {}, this._t(key), h("small", {}, this._t(hint))),
      ),
    };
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
    const step = (amount) => () => {
      field.input.value = Math.max(1, Number(field.input.value) + amount);
      this._touched = true;
    };
    this._surround(field, ["less", "mdi:minus", step(-10)], ["more", "mdi:plus", step(10)]);
    return field;
  }

  /** Entourer un champ de deux boutons. Les renvoie, dans l'ordre. */
  _surround(field, ...sides) {
    const buttons = sides.map(([key, name, onclick]) =>
      h("button", { type: "button", ariaLabel: this._t(key), onclick }, icon(name)),
    );
    // Sinon, toucher le libellé reviendrait à toucher le premier bouton.
    field.input.id = `field-${Math.random()}`;
    field.node.htmlFor = field.input.id;
    const row = h("div", { className: "stepper" }, buttons[0]);
    field.input.replaceWith(row);
    row.append(field.input, buttons[1]);
    return buttons;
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
      const star = this._check("starred", false, "starred_hint");
      const question = this._check("question", false, "question_hint");
      nodes.push(note.node, star.node, question.node);
      data.push(() => ({
        starred: star.input.checked,
        ...(question.input.checked && { details: { question: true } }),
      }));
    }
    const start = this._input(this._startLabel(type), {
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
      h("time", {}, row.when ?? this._local(new Date(row.started_at)).slice(11)),
    );
  }

  async _openDay(current, day = this._local(new Date()).slice(0, 10), scroll = 0) {
    const today = this._local(new Date()).slice(0, 10);
    const date = this._input(this._t("day"), { type: "date", value: day, max: today, required: true });
    const move = (days) => () => {
      date.input.value = shiftDay(date.input.value || wanted, days);
      load();
    };
    const [, next] = this._surround(
      date,
      ["previous_day", "mdi:chevron-left", move(-1)],
      ["next_day", "mdi:chevron-right", move(1)],
    );
    const rows = h("div", { className: "list", style: "padding: 0" });
    let wanted = day;
    // Une saisie quittée ramène ici, au même jour et au même endroit.
    const open = (row) => () => {
      const place = this._dialog.scrollTop;
      this._openEntry(row.entry_id, current, () => this._openDay(current, wanted, place)).catch(fail);
    };
    const load = async () => {
      if (!date.input.value) return;
      wanted = date.input.value;
      next.disabled = wanted >= today;
      const asked = wanted;
      try {
        const entries = await this._read("day", { day: asked });
        // Deux dates choisies vite : seule la dernière compte.
        if (!current() || asked !== wanted) return;
        rows.replaceChildren(
          ...(entries.length
            ? entries.map((row) => this._row(row, open(row)))
            : [h("p", { className: "hint" }, this._t("empty_day"))]),
        );
      } catch (error) {
        fail(error);
      }
    };
    const fail = (error) => rows.replaceChildren(this._problem(error));
    date.input.addEventListener("change", load);
    await load();
    if (!current()) return;
    this._show(this._t("open_older"), h("div", { className: "list" }, date.node, rows));
    this._dialog.scrollTop = scroll;
  }

  /** Une seule durée douteuse s'ouvre tout de suite. Plusieurs : une liste, jusqu'à la dernière. */
  async _openChecks(current, back = false) {
    const entries = await this._read("checks");
    if (!current()) return;
    if (back && !entries.length) {
      this._leave();
      return;
    }
    if (!back && entries.length === 1) {
      await this._openEntry(entries[0].entry_id, current);
      return;
    }
    const list = h("div", { className: "list" });
    list.append(h("p", { className: "hint" }, this._t(entries.length ? "checks_hint" : "empty_checks")));
    const fail = (error) => list.append(this._problem(error));
    const open = (row) => () =>
      this._openEntry(row.entry_id, current, () => this._openChecks(current, true).catch(fail)).catch(fail);
    list.append(...entries.map((row) => this._row({ ...row, author: this._when(row.started_at), when: "" }, open(row))));
    this._show(this._t("open_checks"), list);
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
    this._favorites(saved, ["name", "dose"], ["open_favorites", "favorites_hint"], "medicaments_favoris");
  }

  async _openDoctors(current) {
    const { doctors } = await this._read("visits");
    if (!current()) return;
    this._favorites(doctors, ["function", "name"], ["open_doctors", "doctors_hint"], "medecins_favoris");
  }

  /** Une liste de favoris : le premier champ est obligatoire, le second non. */
  _favorites(saved, keys, [title, hint], action) {
    const lines = Array.from({ length: FAVORITES }, (_, index) => {
      const pair = keys.map((key) =>
        this._input(`${this._t(key)} ${index + 1}`, {
          type: "text",
          maxLength: 100,
          value: saved[index]?.[key] ?? "",
        }),
      );
      const [first, second] = pair.map((field) => field.input);
      // Vider le premier retire la ligne. Un second écrit tout seul serait perdu.
      second.addEventListener("input", () => (first.required = Boolean(second.value.trim())));
      return pair;
    });
    this._show(
      this._t(title),
      this._form(
        [
          h("p", { className: "hint" }, this._t(hint)),
          ...lines.map((pair) => h("div", { className: "pair" }, ...pair.map((field) => field.node))),
        ],
        this._t("save"),
        () =>
          this._act(action, {
            favorites: lines
              .map((pair) => pair.map((field) => field.input.value.trim()))
              .filter(([first]) => first)
              .map(([first, second]) => ({ [keys[0]]: first, ...(second && { [keys[1]]: second }) })),
          }),
      ),
    );
  }

  // Visites chez le médecin

  _doctorName(details) {
    return [details.function, details.name].filter(Boolean).join(", ");
  }

  /** Choisir un médecin favori d'un appui, ou écrire sa fonction et son nom. */
  _doctor(doctors, details = null) {
    const same = (doctor) => details && this._doctorName(doctor) === this._doctorName(details);
    const known = doctors.findIndex(same);
    const fields = ["function", "name"].map((key) =>
      this._input(this._t(key), { type: "text", maxLength: 100, value: (known < 0 && details?.[key]) || "" }),
    );
    const pair = h("div", { className: "pair" }, ...fields.map((field) => field.node));
    const start = known >= 0 ? known : details || !doctors.length ? "other" : 0;
    const follow = (choice) => {
      pair.hidden = choice !== "other";
      fields[0].input.required = choice === "other";
    };
    const chips = this._chips(
      this._t("doctor"),
      [...doctors.map((doctor, index) => [String(index), this._doctorName(doctor)]), ["other", this._t("other")]],
      String(start),
      { onChange: follow },
    );
    chips.node.hidden = !doctors.length;
    follow(String(start));
    return {
      node: h("div", { className: "field" }, chips.node, pair),
      read: () => {
        if (chips.value !== "other") return doctors[chips.value];
        const [role, name] = fields.map((field) => field.input.value.trim());
        return { ...(role && { function: role }), ...(name && { name }) };
      },
    };
  }

  /** La prochaine visite si elle est notée, sinon de quoi la noter. */
  async _openVisit(current) {
    const visits = await this._read("visits");
    if (!current()) return;
    if (visits.coming.length) await this._openEntry(visits.coming[0].entry_id, current);
    else this._addVisit(visits, current);
  }

  _addVisit(visits, current, back = null) {
    const doctor = this._doctor(visits.doctors);
    const start = this._input(this._t("date"), {
      type: "datetime-local",
      required: true,
      value: this._local(new Date()),
    });
    const note = this._note("visit");
    const form = this._form([doctor.node, start.node, note.node], this._t("save"), () =>
      this._act("enregistrer_apres_coup", {
        type: "visit",
        details: doctor.read(),
        started_at: start.input.value,
        ...(note.input.value.trim() && { note: note.input.value.trim() }),
      }),
    );
    this._show(this._t("open_visit"), back ? form : this._withSummary(form, visits, current), back);
  }

  /** Sous une visite : le PDF, et les autres visites à venir. */
  _withSummary(form, visits, current, entry = null) {
    const after = h("div", { className: "after" });
    if (visits.can_prepare) {
      const day = visits.previous && this._day(visits.previous);
      const text = this._t(day ? "previous_visit" : "no_previous_visit", { date: day, questions: visits.questions });
      const path = entry ? `visit/${entry.entry_id}` : "visit";
      after.append(this._pdfPanel(this._t("summary"), text, () => path));
    }
    if (entry) {
      const back = () => this._openEntry(entry.entry_id, current).catch((error) => this._failed(error));
      const others = visits.coming.filter((row) => row.entry_id !== entry.entry_id);
      if (others.length) after.append(h("p", { className: "hint" }, this._t("coming")));
      after.append(
        ...others.map((row) =>
          this._row({ ...row, when: this._day(row.started_at) }, () =>
            this._openEntry(row.entry_id, current, back).catch((error) => this._failed(error)),
          ),
        ),
        h(
          "button",
          { className: "danger", type: "button", onclick: () => this._addVisit(visits, current, back) },
          this._t("other_visit"),
        ),
      );
    }
    return h("div", {}, form, after);
  }

  _failed(error) {
    this._show(this._t("problem"), h("form", {}, this._problem(error)));
  }

  _day(iso) {
    const text = new Intl.DateTimeFormat(this._hass.language, {
      timeZone: this._hass.config.time_zone,
      day: "numeric",
      month: "long",
    }).format(new Date(iso));
    // Le navigateur écrit « 1 décembre ».
    return this._hass.language.startsWith("fr") ? text.replace(/^1(?=\s)/, "1er") : text;
  }

  // PDF

  _pdfPanel(title, text, path) {
    const status = h("div", { role: "status" });
    const label = h("span", {}, this._t("prepare"));
    const button = h("button", { className: "danger", type: "button" }, icon("mdi:file-pdf-box"), label);
    button.onclick = async () => {
      if (this._touched) {
        status.replaceChildren(h("p", { className: "hint" }, this._t("save_first")));
        return;
      }
      button.disabled = true;
      label.textContent = this._t("preparing");
      status.replaceChildren();
      try {
        // Une adresse signée, valable une minute : le téléphone télécharge sans mot de passe.
        const signed = await this._hass.callWS({
          type: "auth/sign_path",
          path: `/api/gouzi/pdf/${path()}`,
          expires: 60,
        });
        const link = h("a", { href: signed.path, download: "", target: "_blank", hidden: true });
        this.shadowRoot.append(link);
        link.click();
        link.remove();
        status.replaceChildren(h("p", { className: "hint" }, this._t("prepared")));
      } catch (error) {
        status.replaceChildren(this._problem(error));
      } finally {
        button.disabled = false;
        label.textContent = this._t("prepare");
      }
    };
    return h(
      "section",
      { className: "summary" },
      title ? h("h3", {}, title) : null,
      h("p", { className: "hint" }, text),
      button,
      status,
    );
  }

  async _openAlbum(current) {
    const album = await this._read("album");
    if (!current()) return;
    if (!album.born) {
      this._show(this._t("open_album"), h("form", {}, h("p", { className: "hint" }, this._t("album_no_birth"))));
      return;
    }
    const period = this._chips(
      this._t("album_what"),
      [
        ["year", this._t("album_first_year")],
        ["everything", this._t("album_everything")],
      ],
      album.year ? "year" : "everything",
      // Choisir la période n'est pas une saisie à enregistrer.
      { onChange: () => queueMicrotask(() => (this._touched = false)) },
    );
    period.node.hidden = !album.year;
    const text = this._t("album_hint", { count: album.souvenirs });
    const panel = this._pdfPanel(null, text, () => (period.value === "year" ? "album/year" : "album"));
    this._show(this._t("open_album"), h("div", { className: "after" }, period.node, panel));
  }

  // Courbe d'une mesure selon l'âge

  async _updateCurve(again = false) {
    const state = this._hass.states[CURVES[this._curve]];
    const born = this._attribute("sensor.gouzi_age", "birth_date");
    if (!again && state === this._curveState && born === this._curveBorn) return;
    this._curveState = state;
    this._curveBorn = born;
    try {
      const curve = await this._read("curve", { kind: this._curve });
      this._drawing.replaceChildren(...this._drawCurve(curve));
    } catch (error) {
      this._drawing.replaceChildren(this._problem(error));
    }
  }

  _drawCurve({ birth_date: born, sex, points, reference }) {
    if (!born) return [];
    const age = (day) => (new Date(day) - new Date(born)) / 864e5 / MONTH;
    const mine = points.map(({ day, value }) => [age(day), value]).filter(([month]) => month >= 0);
    const now = Math.max(age(this._local(new Date()).slice(0, 10)), ...mine.map(([month]) => month));
    const months = [6, 12, 24, 36, 48, 60].find((limit) => limit > now) ?? Math.ceil(now / 12 + 0.1) * 12;
    const guides = (reference?.lines ?? []).map(({ key, values }) => ({
      key,
      points: values.map((value, index) => [reference.ages[index], value]).filter(([month]) => month <= months),
    }));
    const values = [...mine, ...guides.flatMap((guide) => guide.points)].map(([, value]) => value);
    if (!values.length) return [];
    const spread = Math.max(...values) - Math.min(...values) || 1;
    const step = [0.5, 1, 2, 5, 10, 20].find((size) => spread / size <= 6) ?? 50;
    const low = Math.floor(Math.min(...values) / step) * step;
    const high = Math.max(Math.ceil(Math.max(...values) / step) * step, low + step);

    const [left, right, top, bottom] = [36, 312, 12, 268];
    const x = (month) => left + (month / months) * (right - left);
    const y = (value) => bottom - ((value - low) / (high - low)) * (bottom - top);
    const at = ([month, value]) => `${x(month).toFixed(1)},${y(value).toFixed(1)}`;
    const text = (px, py, content, anchor) => draw("text", { x: px, y: py, "text-anchor": anchor }, content);
    const number = new Intl.NumberFormat(this._hass.language);
    const svg = draw("svg", { viewBox: "0 0 360 310", role: "img", "aria-label": this._t(this._curve) });
    for (let value = low; value <= high + step / 2; value += step) {
      svg.append(draw("line", { class: "grid", x1: left, x2: right, y1: y(value), y2: y(value) }));
      svg.append(text(left - 8, y(value) + 4, number.format(value), "end"));
    }
    for (let month = 0; month <= months; month += months / 6) {
      svg.append(text(x(month), bottom + 18, number.format(month), "middle"));
    }
    svg.append(text((left + right) / 2, bottom + 38, this._t("age_months"), "middle"));
    if (guides.length > 1 && guides[0].points.length) {
      const [first, last] = [guides[0].points, guides.at(-1).points.toReversed()];
      svg.append(draw("polygon", { class: "zone", points: [...first, ...last].map(at).join(" ") }));
      for (const { key, points: line } of guides) {
        const [endMonth, endValue] = line.at(-1);
        svg.append(draw("polyline", { class: "guide", points: line.map(at).join(" ") }));
        svg.append(text(x(endMonth) + 5, y(endValue) + 4, LINES[key] ?? this._t("median"), "start"));
      }
    }
    svg.append(draw("polyline", { class: "mine", points: mine.map(at).join(" ") }));
    svg.append(...mine.map(([month, value]) => draw("circle", { class: "dot", cx: x(month), cy: y(value), r: 4.5 })));
    return [svg, reference ? h("p", { className: "hint" }, this._t({ girl: "reference_girl", boy: "reference_boy" }[sex])) : null].filter(Boolean);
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
    const list = (key, value, empty, options) => {
      const select = h(
        "select",
        {},
        h("option", { value: "" }, this._t(empty)),
        ...options.map(([id, label]) => h("option", { value: id }, label)),
      );
      select.value = value ?? "";
      return { select, node: h("label", { className: "field" }, h("span", {}, this._t(key)), select) };
    };
    const accounts = saved.accounts.map((user) => [user.id, user.name || user.id]);
    const sexes = ["girl", "boy"].map((key) => [key, this._t(key)]);
    const sex = list("sex", saved.sex, "unknown", sexes);
    const dad = list("dad", saved.dad_user, "nobody", accounts);
    const mum = list("mum", saved.mum_user, "nobody", accounts);
    const hint = h("p", { className: "hint" }, this._t("sex_hint"));
    this._show(
      this._t("open_identity"),
      this._form([name.node, birth.node, sex.node, hint, dad.node, mum.node], this._t("save"), () =>
        this._act("identite", {
          baby_name: name.input.value,
          birth_date: birth.input.value || null,
          sex: sex.select.value || null,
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
