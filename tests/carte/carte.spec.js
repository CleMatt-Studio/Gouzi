/**
 * Tests de la carte des formulaires, dans un vrai navigateur.
 *
 * Ce que la carte envoie est comparé à `envois.json`. `test_card_payloads.py`
 * rejoue ces mêmes envois contre la vraie intégration.
 */
const { test, expect } = require("playwright/test");
const { openCard, openForm, calls } = require("./page");
const { apres_coup: late, corrections, visites: visits } = require("./envois.json");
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
      await field(page, "Souvenir").check();
    },
    question: async (page) => {
      await openForm(page, "note");
      await expect(page.getByText("pour la prochaine visite chez le médecin")).toBeVisible();
      await field(page, "Note").fill("Le bain, tous les jours ?");
      await field(page, "Question").check();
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

  test("médecins favoris : une fonction manquante est réclamée", async ({ page }) => {
    const doctors = [{ function: "Pédiatre", name: "Dr Exemple" }, { function: "Sage-femme" }];
    await openCard(page, { reads: { visits: { doctors, coming: [] } } });
    await openForm(page, "medecins");
    await field(page, "Fonction 2").fill("");
    await field(page, "Nom 3").fill("Dr Test");
    await save(page);
    await expect(page.getByRole("dialog")).toBeVisible();
    expect(await calls(page)).toEqual([]);
    await field(page, "Fonction 3").fill("Généraliste");
    await save(page);
    await expect(page.getByRole("dialog")).toBeHidden();
    const favorites = [
      { function: "Pédiatre", name: "Dr Exemple" },
      { function: "Généraliste", name: "Dr Test" },
    ];
    expect(await calls(page)).toEqual([{ action: "gouzi.medecins_favoris", data: { favorites } }]);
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
        data: { baby_name: "Bébé test", birth_date: "2026-01-10", sex: null, dad_user: "dad", mum_user: "mum" },
      },
    ]);
  });

  test("album : la première année ou tout, puis le téléchargement", async ({ page }) => {
    await openCard(page, {
      reads: { album: { born: true, souvenirs: 4, year: true }, "auth/sign_path": { path: "/api/signed" } },
    });
    await openForm(page, "album");
    await expect(page.getByText("Souvenirs cochés : 4")).toBeVisible();
    await choose(page, "Depuis la naissance");
    await page.getByRole("button", { name: "Préparer le PDF" }).click();
    await expect(page.getByText("dans les téléchargements")).toBeVisible();
    expect(await page.evaluate(() => window.signed)).toEqual(["/api/gouzi/pdf/album"]);
  });

  test("album : sans date de naissance, la carte dit quoi faire", async ({ page }) => {
    await openCard(page, { reads: { album: { born: false, souvenirs: 0, year: false } } });
    await openForm(page, "album");
    await expect(page.getByText("Indiquez d'abord la date de naissance")).toBeVisible();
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

test.describe("Jours précédents", () => {
  const row = { entry_id: "couche", type: "diaper", icon: "mdi:water", title: "Pipi", summary: "", author: "Dad" };
  const reads = {
    day: [{ ...row, started_at: "2026-01-13T09:00:00Z" }],
    entry: { couche: entries.couche },
  };
  const asked = (page) => page.evaluate(() => window.reads.filter(({ type }) => type === "gouzi/day").at(-1).day);

  test("les flèches passent d'un jour à l'autre, sans dépasser aujourd'hui", async ({ page }) => {
    await openCard(page, { reads });
    await openForm(page, "ancien");
    const next = page.getByRole("button", { name: "Jour suivant" });
    await expect(field(page, "Jour")).toHaveValue("2026-01-15");
    await expect(next).toBeDisabled();
    await page.getByRole("button", { name: "Jour précédent" }).click({ clickCount: 2 });
    await expect(field(page, "Jour")).toHaveValue("2026-01-13");
    expect(await asked(page)).toBe("2026-01-13");
    await next.click();
    await expect(field(page, "Jour")).toHaveValue("2026-01-14");
  });

  for (const [name, leave] of [
    ["fermée", (page) => page.getByRole("button", { name: "Fermer" }).click()],
    ["enregistrée", save],
    ["supprimée", (page) => page.getByRole("button", { name: "Supprimer" }).click()],
  ]) {
    test(`une saisie ${name} ramène au même jour`, async ({ page }) => {
      await openCard(page, { reads });
      await openForm(page, "ancien");
      await page.getByRole("button", { name: "Jour précédent" }).click();
      await page.getByRole("button", { name: /Pipi/ }).click();
      await expect(field(page, "Début")).toBeVisible();
      await leave(page);
      await expect(field(page, "Jour")).toHaveValue("2026-01-14");
      await page.getByRole("button", { name: "Fermer" }).click();
      await expect(page.getByRole("dialog")).toBeHidden();
    });
  }
});

test.describe("À vérifier", () => {
  const row = { type: "breastfeeding", icon: "mdi:mother-nurse", title: "Tétée", summary: "à vérifier", author: "Dad" };
  const rows = ["couche", "autre"].map((entry_id) => ({ ...row, entry_id, started_at: "2026-01-13T09:00:00Z" }));
  const entry = { couche: entries.couche, autre: entries.couche };
  const answer = (page, checks) => page.evaluate((checks) => (window.answers.checks = checks), checks);

  test("une seule durée douteuse s'ouvre directement", async ({ page }) => {
    await openCard(page, { reads: { checks: rows.slice(0, 1), entry } });
    await openForm(page, "a-verifier");
    await expect(field(page, "Début")).toBeVisible();
    await page.getByRole("button", { name: "Fermer" }).click();
    await expect(page.getByRole("dialog")).toBeHidden();
  });

  test("plusieurs s'ouvrent en liste, jusqu'à la dernière", async ({ page }) => {
    await openCard(page, { reads: { checks: rows, entry } });
    await openForm(page, "a-verifier");
    const lines = page.getByRole("button", { name: /à vérifier/ });
    await expect(lines).toHaveCount(2);
    await lines.first().click();
    await expect(field(page, "Début")).toBeVisible();
    await answer(page, rows.slice(1));
    await save(page);
    await expect(lines).toHaveCount(1);
    await lines.first().click();
    await expect(field(page, "Début")).toBeVisible();
    await answer(page, []);
    await save(page);
    await expect(page.getByRole("dialog")).toBeHidden();
  });

  test("sans rien à vérifier, la fenêtre le dit", async ({ page }) => {
    await openCard(page, { reads: { checks: [] } });
    await openForm(page, "a-verifier");
    await expect(page.getByText("Il n'y a plus rien à vérifier.")).toBeVisible();
  });
});

test("seuls les parents voient le bouton de l'album", async ({ page }) => {
  const button = page.getByRole("button", { name: "Album souvenir en PDF" });
  for (const [parents, count] of [[["Dad"], 1], [["Mum"], 0]]) {
    await openCard(page, { config: { buttons: ["album"] }, states: { "sensor.gouzi_age": { attributes: { parents } } } });
    await expect(button).toHaveCount(count);
  }
});

test.describe("Visites", () => {
  const doctors = [{ function: "Pédiatre", name: "Dr Exemple" }, { function: "Sage-femme" }];
  const none = { doctors, coming: [], previous: null, questions: 0, can_prepare: true };

  test("un médecin favori se choisit en un appui", async ({ page }) => {
    await openCard(page, { reads: { visits: none } });
    await openForm(page, "visite");
    await choose(page, "Sage-femme");
    await field(page, "Date").fill("2026-01-20T10:30");
    await save(page);
    await expect(page.getByRole("dialog")).toBeHidden();
    expect(await calls(page)).toEqual([{ action: "gouzi.enregistrer_apres_coup", data: visits.favori }]);
  });

  test("« Autre » demande une fonction", async ({ page }) => {
    await openCard(page, { reads: { visits: none } });
    await openForm(page, "visite");
    await choose(page, "Autre");
    await save(page);
    expect(await calls(page)).toEqual([]);
    await field(page, "Fonction").fill("ORL");
    await field(page, "Nom").fill("Dr Test");
    await field(page, "Date").fill("2026-01-20T10:30");
    await field(page, "Note").fill("Apporter le carnet");
    await save(page);
    await expect(page.getByRole("dialog")).toBeHidden();
    expect(await calls(page)).toEqual([{ action: "gouzi.enregistrer_apres_coup", data: visits.autre }]);
  });

  test("la prochaine visite s'ouvre, avec son résumé", async ({ page }) => {
    const visit = {
      ...entries.couche,
      entry_id: "visite",
      type: "visit",
      subtype: null,
      details: { function: "Pédiatre", name: "Dr Exemple" },
      started_at: "2026-01-20T09:30:00Z",
      ended_at: "2026-01-20T09:30:00Z",
    };
    const coming = [{ entry_id: "visite", type: "visit", title: "Visite", started_at: visit.started_at }];
    await openCard(page, {
      reads: {
        entry: { visite: visit },
        visits: { ...none, coming, previous: "2025-12-01T09:00:00Z", questions: 2 },
        "auth/sign_path": { path: "/api/signed" },
      },
    });
    await openForm(page, "visite");
    await expect(field(page, "Date")).toHaveValue("2026-01-20T10:30");
    await expect(page.getByText("Dernière visite : 1er décembre. Questions à poser : 2.")).toBeVisible();
    await page.getByRole("button", { name: "Préparer le PDF" }).click();
    await expect(page.getByText("dans les téléchargements")).toBeVisible();
    expect(await page.evaluate(() => window.signed)).toEqual(["/api/gouzi/pdf/visit/visite"]);

    // Une correction pas encore enregistrée manquerait dans le résumé.
    await choose(page, "Sage-femme");
    await page.getByRole("button", { name: "Préparer le PDF" }).click();
    await expect(page.getByText("Enregistrez la visite avant")).toBeVisible();
    await save(page);
    expect(await calls(page)).toEqual([
      { action: "gouzi.modifier", data: { entry_id: "visite", details: { function: "Sage-femme" } } },
    ]);
  });

  test("la tierce personne ne voit pas le résumé", async ({ page }) => {
    await openCard(page, { reads: { visits: { ...none, can_prepare: false } } });
    await openForm(page, "visite");
    await expect(field(page, "Date")).toBeVisible();
    await expect(page.getByRole("button", { name: "Préparer le PDF" })).toHaveCount(0);
  });
});

test.describe("Courbe selon l'âge", () => {
  const states = {
    "sensor.gouzi_age": { state: "60", attributes: { birth_date: "2025-11-15" } },
    "sensor.gouzi_poids": { state: "4.6", attributes: {} },
  };
  const curve = {
    birth_date: "2025-11-15",
    sex: "girl",
    points: [
      { day: "2025-11-15", value: 3.3 },
      { day: "2026-01-15", value: 4.6 },
    ],
    // Valeurs inventées : les vraies courbes ne vont jamais dans ce dépôt.
    reference: {
      ages: [1, 12, 24],
      lines: [
        { key: "3", values: [2, 4, 6] },
        { key: "50", values: [3, 6, 9] },
        { key: "97", values: [4, 8, 12] },
      ],
    },
  };

  test("les mesures et les repères sont dessinés", async ({ page }) => {
    await openCard(page, { config: { curve: "weight" }, states, reads: { curve } });
    await expect(page.locator(".dot")).toHaveCount(2);
    await expect(page.locator(".guide")).toHaveCount(3);
    await expect(page.getByText("97 %")).toBeVisible();
    await expect(page.getByText("Ce n'est pas un avis médical")).toBeVisible();
  });

  test("sans fichier privé, il n'y a aucun repère", async ({ page }) => {
    await openCard(page, { config: { curve: "weight" }, states, reads: { curve: { ...curve, reference: null } } });
    await expect(page.locator(".dot")).toHaveCount(2);
    await expect(page.locator(".guide")).toHaveCount(0);
    await expect(page.getByText("Repères")).toHaveCount(0);
  });

  test("une nouvelle mesure redessine la courbe", async ({ page }) => {
    await openCard(page, { config: { curve: "weight" }, states, reads: { curve } });
    await expect(page.locator(".dot")).toHaveCount(2);
    await page.evaluate(() => {
      window.answers.curve.points.push({ day: "2026-01-16", value: 4.7 });
      const weight = { state: "4.7", attributes: {} };
      window.card.hass = { ...window.hass, states: { ...window.hass.states, "sensor.gouzi_poids": weight } };
    });
    await expect(page.locator(".dot")).toHaveCount(3);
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
