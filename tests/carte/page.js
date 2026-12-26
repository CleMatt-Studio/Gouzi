/**
 * Une page avec la vraie carte et un faux Home Assistant.
 *
 * Le faux HA donne les vrais textes français, répond aux lectures avec ce que le
 * test a préparé, et note chaque action demandée au lieu de l'exécuter.
 */
const fs = require("node:fs");
const path = require("node:path");

const INTEGRATION = path.join(__dirname, "../../custom_components/gouzi");
const SCRIPT = fs.readFileSync(path.join(INTEGRATION, "frontend/gouzi.js"), "utf-8");
const TEXTS = JSON.parse(fs.readFileSync(path.join(INTEGRATION, "translations/fr.json"), "utf-8"));

// Le même instant que dans les tests Python : 13 h à Paris.
const NOW = new Date("2026-01-15T12:00:00Z");

/** Ouvrir une page de Gouzi avec une carte. */
async function openCard(page, { config = {}, states = {}, reads = {}, address = "/bebe-gouzi/saisir" } = {}) {
  await page.clock.setFixedTime(NOW);
  await page.route("**/*", (route) => {
    const { pathname } = new URL(route.request().url());
    if (pathname.endsWith("gouzi.js")) return route.fulfill({ contentType: "text/javascript", body: SCRIPT });
    if (pathname.startsWith("/gouzi/")) return route.fulfill({ status: 404 });
    return route.fulfill({
      contentType: "text/html",
      body: '<!doctype html><html lang="fr"><script type="module" src="/gouzi/gouzi.js"></script><main></main></html>',
    });
  });
  await page.goto(address);
  await page.evaluate(
    async ({ config, states, reads, texts }) => {
      const localize = (key, values = {}) => {
        const text = key
          .replace("component.gouzi.", "")
          .split(".")
          .reduce((node, part) => node?.[part], texts);
        return typeof text === "string" ? text.replace(/\{(\w+)\}/g, (_, name) => values[name]) : "";
      };
      window.calls = [];
      window.reads = [];
      window.signed = [];
      window.answers = reads;
      window.hass = {
        language: "fr",
        config: { time_zone: "Europe/Paris" },
        user: { id: "dad", name: "Dad" },
        states,
        localize,
        loadBackendTranslation: async () => localize,
        callWS: async ({ type, ...data }) => {
          window.reads.push({ type, ...data });
          if (type === "auth/sign_path") window.signed.push(data.path);
          const answer = reads[type.replace("gouzi/", "")];
          if (answer?.error) throw answer.error;
          return typeof data.entry_id === "string" && answer?.[data.entry_id] ? answer[data.entry_id] : answer;
        },
        callService: async (domain, action, data) => {
          window.calls.push({ action: `${domain}.${action}`, data });
          await window.answer?.();
        },
      };
      await customElements.whenDefined("gouzi-card");
      const card = document.createElement("gouzi-card");
      card.setConfig(config);
      card.hass = window.hass;
      document.querySelector("main").append(card);
      window.card = card;
    },
    { config, states, reads, texts: TEXTS },
  );
}

/** Ouvrir un formulaire par son adresse, comme le font les boutons du dashboard. */
const openForm = (page, name) => page.evaluate((hash) => (location.hash = hash), `#gouzi-${name}`);

/** Lire les actions demandées à Home Assistant. */
const calls = (page) => page.evaluate(() => window.calls);

module.exports = { openCard, openForm, calls };
