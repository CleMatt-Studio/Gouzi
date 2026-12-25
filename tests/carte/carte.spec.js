/**
 * Tests de la carte des formulaires, dans un vrai navigateur.
 *
 * Ce que la carte envoie est comparé à `envois.json`. `test_card_payloads.py`
 * rejoue ces mêmes envois contre la vraie intégration.
 */
const { test, expect } = require("playwright/test");
const { openCard, openForm, calls } = require("./page");
const { apres_coup: late, corrections } = require("./envois.json");
const entries = require("./saisies.json");

const PARIS_NOW = "2026-01-15T13:00";
const save = (page) => page.getByRole("button", { name: "Enregistrer" }).click();
// Le champ, et non la pastille du même nom.
const field = (page, label) =>
  page.getByLabel(label, { exact: true }).and(page.locator(":not([type=radio])"));
const choose = (page, label) => page.getByText(label, { exact: true }).click();

/** Ouvrir une saisie comme le fait une ligne du journal. */
async function openEntry(page, name, changes = {}) {
  await openCard(page, {
    states: { "sensor.gouzi_journal": { state: "", attributes: { entries: [{ entry_id: name }] } } },
    reads: { entry: { [name]: { ...entries[name], ...changes } } },
  });
  await openForm(page, "ligne-1");
  await expect(page.getByRole("dialog")).toBeVisible();
}

test.describe("Saisie après coup", () => {
  const scenarios = {
    biberon: async (page) => {
      await choose(page, "Biberon");
      await expect(field(page, "Quantité bue (ml)")).toHaveValue("90");
      await page.getByRole("button", { name: "Plus 10 ml" }).click();
      await field(page, "Début").fill("2026-01-15T11:30");
      await field(page, "Note").fill("  Un peu de reflux ");
    },
    // Sans heure choisie, le début se déduit de la durée.
    tetee: async (page) => {
      await field(page, "Gauche (min)").fill("10");
      await field(page, "Droite (min)").fill("7");
    },
    couche: async (page) => {
      await choose(page, "Couche");
      await choose(page, "Caca");
      await field(page, "Début").fill("2026-01-14T23:55");
    },
    dodo: async (page) => {
      await choose(page, "Sommeil");
      await field(page, "Fin").fill("2026-01-15T12:50");
    },
    repas_solide: async (page) => {
      await choose(page, "Repas solide");
      await field(page, "Aliment").fill("Carotte");
      await field(page, "Premier goût").check();
    },
    medicament: async (page) => {
      await openForm(page, "medicament");
      await field(page, "Nom").fill("Sirop test");
      await field(page, "Dose").fill("2 ml");
    },
    poids: async (page) => {
      await openForm(page, "mesure-weight");
      await field(page, "Poids (kg)").fill("3.45");
    },
    cordon: async (page) => {
      await choose(page, "Cordon");
      await choose(page, "Cordon tombé");
    },
    note: async (page) => {
      await openForm(page, "note");
      await field(page, "Note").fill("Premier sourire");
      await field(page, "Moment important ⭐").check();
    },
  };

  test("chaque envoi partagé est essayé", () => {
    expect(Object.keys(scenarios).sort()).toEqual(Object.keys(late).sort());
  });

  for (const [name, fill] of Object.entries(scenarios)) {
    test(name, async ({ page }) => {
      await openCard(page, { states: { "number.gouzi_biberon_2": { state: "90", attributes: {} } } });
      await page.getByRole("button", { name: "Saisie après coup" }).click();
      await fill(page);
      await save(page);
      await expect(page.getByRole("dialog")).toBeHidden();
      expect(await calls(page)).toEqual([{ action: "gouzi.enregistrer_apres_coup", data: late[name] }]);
      expect(new URL(page.url()).hash).toBe("");
    });
  }

  test("les données masquées ne sont pas proposées", async ({ page }) => {
    await openCard(page, {
      states: {
        "switch.gouzi_diversification": { state: "off", attributes: {} },
        "switch.gouzi_afficher_biberon": { state: "off", attributes: {} },
      },
    });
    await openForm(page, "apres-coup");
    await expect(page.getByText("Tétée", { exact: true })).toBeVisible();
    await expect(page.getByText("Repas solide")).toHaveCount(0);
    await expect(page.getByText("Biberon", { exact: true })).toHaveCount(0);
  });

  test("un nom de médicament est exigé", async ({ page }) => {
    await openCard(page);
    await openForm(page, "medicament");
    await save(page);
    await expect(page.getByRole("dialog")).toBeVisible();
    expect(await calls(page)).toEqual([]);
  });
});

test.describe("Corriger une saisie", () => {
  const scenarios = {
    couche: async (page) => {
      await choose(page, "Mixte");
      await choose(page, "Vert");
      // Un choix facultatif se retire en le touchant encore.
      await choose(page, "Mou");
      await choose(page, "Mou");
      await field(page, "Irritation").check();
      await field(page, "Note").fill("À surveiller");
      await save(page);
    },
    biberon: async (page) => {
      await page.getByRole("button", { name: "Moins 10 ml" }).click({ clickCount: 2 });
      await save(page);
    },
    repas_solide: async (page) => {
      await field(page, "Aliment").fill("Poire");
      await field(page, "Réaction (à décrire dans la note)").check();
      await save(page);
    },
    tetee: async (page) => {
      await field(page, "Droite (min)").fill("8");
      await save(page);
    },
    dodo_oublie: async (page) => {
      await field(page, "Début").fill("2026-01-15T11:00");
      await field(page, "Terminé à (si vous avez oublié)").fill("2026-01-15T12:30");
      await save(page);
    },
    suppression: (page) => page.getByRole("button", { name: "Supprimer" }).click(),
  };

  test("chaque envoi partagé est essayé", () => {
    expect(Object.keys(scenarios).sort()).toEqual(Object.keys(corrections).sort());
  });

  for (const [name, fill] of Object.entries(scenarios)) {
    test(name, async ({ page }) => {
      await openEntry(page, name);
      await fill(page);
      await expect(page.getByRole("dialog")).toBeHidden();
      expect(await calls(page)).toEqual(
        corrections[name].envois.map(({ action, data }) => ({
          action: `gouzi.${action}`,
          data: action === "terminer" ? data : { entry_id: name, ...data },
        })),
      );
    });
  }

  test("enregistrer sans rien changer n'envoie rien", async ({ page }) => {
    for (const name of Object.keys(entries)) {
      await openEntry(page, name);
      await save(page);
      await expect(page.getByRole("dialog")).toBeHidden();
      expect(await calls(page), name).toEqual([]);
    }
  });

  test("les heures sont celles de Home Assistant, pas du téléphone", async ({ page }) => {
    await openEntry(page, "couche");
    await expect(field(page, "Début")).toHaveValue(PARIS_NOW);
  });

  test("la tierce personne lit sans pouvoir changer", async ({ page }) => {
    await openEntry(page, "couche", { can_edit: false, note: "Note lisible" });
    await expect(page.getByText("Note lisible")).toBeVisible();
    await expect(page.getByText("Seuls les parents peuvent changer")).toBeVisible();
    await expect(page.getByRole("button", { name: "Enregistrer" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Supprimer" })).toHaveCount(0);
  });

  test("une note ne peut pas glisser du code dans la page", async ({ page }) => {
    await openEntry(page, "couche", { can_edit: false, note: "<img src=x onerror='window.hacked=1'>" });
    await expect(page.getByText("<img src=x")).toBeVisible();
    expect(await page.evaluate(() => window.hacked)).toBeUndefined();
  });
});

test.describe("Quand ça se passe mal", () => {
  test("toucher le mot « Quantité » ne change pas la quantité", async ({ page }) => {
    await openEntry(page, "biberon");
    await page.getByText("Quantité bue (ml)").click();
    await expect(field(page, "Quantité bue (ml)")).toHaveValue("60");
  });

  test("un refus s'affiche, et rien de ce qui est tapé n'est perdu", async ({ page }) => {
    await openEntry(page, "biberon");
    await page.evaluate(() => {
      window.answer = () => Promise.reject({ translation_key: "parents_only", message: "refused" });
    });
    await field(page, "Note").fill("À ne pas perdre");
    await save(page);
    await expect(page.getByRole("alert")).toContainText("parents");
    await expect(field(page, "Note")).toHaveValue("À ne pas perdre");

    await page.evaluate(() => (window.answer = null));
    await save(page);
    await expect(page.getByRole("dialog")).toBeHidden();
    expect(await calls(page)).toHaveLength(2);
  });

  test("deux appuis rapides n'enregistrent qu'une fois", async ({ page }) => {
    await openCard(page);
    await openForm(page, "note");
    await field(page, "Note").fill("Une seule");
    await page.evaluate(() => (window.answer = () => new Promise((done) => (window.finish = done))));
    await page.getByRole("button", { name: "Enregistrer" }).dblclick({ force: true });
    await expect(page.getByRole("button", { name: "Enregistrer" })).toBeDisabled();
    await page.evaluate(() => window.finish());
    await expect(page.getByRole("dialog")).toBeHidden();
    expect(await calls(page)).toHaveLength(1);
  });

  test("toucher à côté ne ferme pas un formulaire commencé", async ({ page }) => {
    await openCard(page);
    await openForm(page, "note");
    await field(page, "Note").fill("Commencé");
    await page.mouse.click(5, 5);
    await expect(field(page, "Note")).toHaveValue("Commencé");
    await page.getByRole("button", { name: "Fermer" }).click();
    await openForm(page, "note");
    await page.mouse.click(5, 5);
    await expect(page.getByRole("dialog")).toBeHidden();
    expect(await calls(page)).toEqual([]);
  });

  test("les états de HA ne redessinent jamais un formulaire ouvert", async ({ page }) => {
    await openCard(page);
    await openForm(page, "note");
    await field(page, "Note").fill("En train d'écrire");
    await page.evaluate(() => (window.card.hass = { ...window.hass, states: {} }));
    await expect(field(page, "Note")).toHaveValue("En train d'écrire");
  });

  test("une saisie disparue est expliquée", async ({ page }) => {
    await openCard(page);
    await openForm(page, "ligne-7");
    await expect(page.getByText("Cette saisie n'est plus là.")).toBeVisible();
  });
});

test.describe("Autres formulaires", () => {
  test("corbeille : un appui récupère la saisie", async ({ page }) => {
    const row = { entry_id: "couche", type: "diaper", icon: "mdi:water", title: "Pipi", summary: "" };
    await openCard(page, { reads: { trash: [{ ...row, author: "Dad", started_at: "2026-01-14T12:00:00Z" }] } });
    await openForm(page, "corbeille");
    await page.getByRole("button", { name: /Pipi/ }).click();
    await expect(page.getByRole("dialog")).toBeHidden();
    expect(await calls(page)).toEqual([{ action: "gouzi.restaurer", data: { entry_id: "couche" } }]);
  });

  test("médicaments favoris : une ligne vidée est retirée", async ({ page }) => {
    const favorites = [{ name: "Un", dose: "1 ml" }, { name: "Deux" }];
    await openCard(page, { states: { "sensor.gouzi_medicaments": { state: "", attributes: { favorites } } } });
    await openForm(page, "favoris");
    await field(page, "Nom 1").fill("");
    await field(page, "Nom 3").fill("Trois");
    await save(page);
    await expect(page.getByRole("dialog")).toBeHidden();
    expect(await calls(page)).toEqual([
      { action: "gouzi.medicaments_favoris", data: { favorites: [{ name: "Deux" }, { name: "Trois" }] } },
    ]);
  });

  test("bébé et parents", async ({ page }) => {
    const accounts = [
      { id: "dad", name: "Dad" },
      { id: "mum", name: "Mum" },
    ];
    const identity = { baby_name: "Bébé test", birth_date: null, dad_user: "dad", mum_user: null, accounts };
    await openCard(page, { reads: { identity } });
    await openForm(page, "identite");
    await field(page, "Date de naissance").fill("2026-01-10");
    await page.getByRole("combobox", { name: "Maman" }).selectOption("mum");
    await save(page);
    await expect(page.getByRole("dialog")).toBeHidden();
    expect(await calls(page)).toEqual([
      {
        action: "gouzi.identite",
        data: { baby_name: "Bébé test", birth_date: "2026-01-10", dad_user: "dad", mum_user: "mum" },
      },
    ]);
  });

  test("le relais se cache quand il n'y a rien à lire", async ({ page }) => {
    const relay = { Dad: { count: 2, text: "Pipi, Biberon" } };
    const states = { "sensor.gouzi_journal": { state: "", attributes: { relay } } };
    await openCard(page, { config: { relay: true }, states });
    await expect(page.getByText("Relais : 2 à lire")).toBeVisible();
    await page.evaluate(() => {
      window.card.hass = { ...window.hass, states: { "sensor.gouzi_journal": { state: "", attributes: {} } } };
    });
    await expect(page.locator("gouzi-card")).toHaveAttribute("hidden");
  });
});

test.describe("Onglet de la maison", () => {
  const move = (page, address) =>
    page.evaluate((to) => {
      history.pushState(null, "", to);
      window.dispatchEvent(new Event("location-changed"));
    }, address);
  const path = (page) => new URL(page.url()).pathname;

  test("touché depuis Gouzi, il ouvre l'accueil du compte", async ({ page }) => {
    await openCard(page, { address: "/bebe-gouzi/saisir" });
    await move(page, "/bebe-gouzi/accueil");
    await page.evaluate(() => {
      window.card.setConfig({ home: true });
      document.querySelector("main").replaceChildren(window.card);
    });
    expect(path(page)).toBe("/");
  });

  for (const [from, address] of [
    ["la barre latérale", "/bebe-gouzi/accueil"],
    ["un lien direct", "/bebe-gouzi"],
  ]) {
    test(`ouvert depuis ${from}, il mène à Saisir`, async ({ page }) => {
      await openCard(page, { config: { home: true }, address });
      expect(path(page)).toBe("/bebe-gouzi/saisir");
    });
  }
});
