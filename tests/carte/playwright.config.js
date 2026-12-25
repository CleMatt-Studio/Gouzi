const { defineConfig } = require("playwright/test");

module.exports = defineConfig({
  testDir: ".",
  forbidOnly: Boolean(process.env.CI),
  reporter: "list",
  timeout: 15_000,
  expect: { timeout: 3_000 },
  use: {
    baseURL: "http://gouzi.test",
    locale: "fr-FR",
    // Téléphone resté à l'heure de New York : seul le fuseau de HA doit compter.
    timezoneId: "America/New_York",
    viewport: { width: 390, height: 844 },
  },
});
