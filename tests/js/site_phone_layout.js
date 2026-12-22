/* Phone-width check for the published website (optional; needs Playwright and Chromium).
 *
 * Serves demo/ under /circle/, as GitHub Pages does, opens every page on emulated phones, and
 * requires that no page scrolls sideways and that none logs an error or fails a request. First
 * Light's live path is meant to be used on a phone, so a sideways-scrolling page there is a bug
 * a visitor meets before anything else (it happened: a long <select> option widened its grid).
 *
 * Usage: node tests/js/site_phone_layout.js
 * Prints one JSON document; exits 0 when every check holds.
 */
"use strict";
const assert = require("node:assert/strict");
const fs = require("fs");
const http = require("http");
const path = require("path");
const { chromium, devices } = require("playwright");

const DEMO = path.resolve(__dirname, "..", "..", "demo");
const PAGES = ["", "workbench.html", "first-light.html", "first-light-phantom.html", "circle-3d-viewer.html"];
const PHONES = ["iPhone 13", "Pixel 5"];
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png" };

async function checkSchematic(tab) {
  await tab.emulateMedia({ reducedMotion: "reduce" });
  const displayed = () => tab.locator(".marker:visible").count();
  assert.equal(await displayed(), 5);
  assert.equal(await tab.locator("#orbit").getAttribute("aria-pressed"), "false");
  await tab.locator("button.marker").filter({ hasText: "Main board" }).tap();
  assert.equal(await tab.locator("#title").textContent(), "Main board");
  await tab.locator("#part").selectOption("U1");
  assert.match(await tab.locator("#caption").textContent(), /ESP32-S3-WROOM-1-N16R8/);
  await tab.locator("[data-view=optical]").tap();
  await tab.locator("#part").selectOption("U101");
  assert.match(await tab.locator("#caption").textContent(), /MAX30102 · 14 pads/);
  await tab.locator("#explode").tap();
  await tab.locator("[data-view=chamber]").tap();
  await tab.getByRole("button", { name: /Core.*Dual tetrahedron/ }).tap();
  assert.equal(await tab.locator("#title").textContent(), "Dual tetrahedron");
  await tab.locator("#labels").tap();
  await tab.waitForFunction(() => !document.querySelector(".marker:not([hidden])"));
  await tab.locator("[data-view=isolation]").tap();
  await tab.locator("#plus").tap();
  await tab.waitForFunction(() => document.querySelector("#zoom").textContent === "125%");
  await tab.locator("#reset").tap();
  await tab.waitForFunction(() => document.querySelector("#zoom").textContent === "100%");
  assert.equal(await tab.locator("[aria-current=true]").getAttribute("data-view"), "overview");
  assert.equal(await tab.locator("#explode").getAttribute("aria-pressed"), "false");
  assert.equal(await displayed(), 5);
}

/* A first visit to the workbench: every step here once failed silently for a newcomer. */
async function checkNewcomer(context, url, press) {
  const tab = await context.newPage();
  await tab.emulateMedia({ reducedMotion: "reduce" });
  await tab.goto(url);
  await tab.waitForFunction(() => /started at 04:07/.test(document.querySelector("#recording-outcome").textContent));
  await tab.waitForTimeout(300);
  assert.equal(await tab.evaluate(() => window.scrollY), 0, "opens at the introduction");
  // Every tab brings its view into sight from the top of the page, and stays reachable afterwards.
  assert.equal(await tab.locator('.view-tab[data-view="phantom"]').count(), 0);
  for (const view of ["designer", "dashboard", "studio", "visual", "evidence", "history"]) {
    await tab.evaluate(() => window.scrollTo(0, 0));
    await press(tab.locator(`.view-tab[data-view="${view}"]`));
    await tab.waitForTimeout(50);
    const seen = await tab.evaluate((name) => ({ title: document.querySelector(`#view-${name} h1`).getBoundingClientRect().top,
      tabs: document.querySelector(".views").getBoundingClientRect(), height: window.innerHeight }), view);
    assert.ok(seen.title >= seen.tabs.bottom - 1 && seen.title < seen.height * 0.6, `${view} title at ${seen.title}`);
    assert.ok(seen.tabs.bottom > 0, `${view}: tabs left the screen`);
  }
  // The loose sensor is its own recording, and the evidence link leads to a hold said in plain words.
  await tab.evaluate(() => window.scrollTo(0, 0));
  await press(tab.getByRole("button", { name: "Loose sensor", exact: true }));
  await tab.waitForFunction(() => /never started/.test(document.querySelector("#recording-outcome").textContent));
  await press(tab.getByRole("link", { name: "Open the evidence" }));
  assert.match(await tab.locator("#evidence-detail .said").textContent(), /^Held: signal not good enough/);
  assert.match(await tab.locator("#evidence-chips").textContent(), /poor_contact/);
  // Design plays what was recorded and offers nothing it cannot do.
  await press(tab.locator('.view-tab[data-view="designer"]'));
  assert.deepEqual(await tab.locator("#scenario-list input:enabled").evaluateAll((all) => all.map((i) => i.value)), ["clean", "poor_contact"]);
  assert.equal(await tab.locator("#designer-form input:enabled:not([name=scenario])").count(), 0);
  assert.ok(await tab.locator("#designer-note").isVisible());
  await tab.locator('#scenario-list input[value="clean"]').check();
  await press(tab.locator("#start"));
  await tab.waitForFunction(() => /^clean/.test(document.querySelector("#dash-chips").textContent));
  assert.equal(await tab.locator("#play").textContent(), "⏸ Pause");
  // Asking the demo for a session it does not hold is refused, not answered with another one.
  assert.equal(await tab.evaluate(async () => (await fetch("/api/runs", { method: "POST", body: '{"scenario":"timing_fault"}' })).status), 404);
  // Switching while sound is on: the new session plays, and sound still follows the visitor's choice.
  await press(tab.locator("#hear-session"));
  await tab.getByRole("button", { name: "Mute session" }).waitFor();
  await press(tab.getByRole("button", { name: "Loose sensor", exact: true }));
  await tab.waitForFunction(() => /never started/.test(document.querySelector("#recording-outcome").textContent));
  assert.equal(await tab.locator("#play").textContent(), "⏸ Pause");
  await press(tab.locator("#hear-session"));
  assert.equal(await tab.locator("#demo-audio-status").textContent(), "Muted");
  await tab.close();
  const deep = await context.newPage();
  await deep.goto(url + "#view-evidence");
  await deep.locator("#view-evidence").waitFor({ state: "visible" });
  await deep.close();
}

function serve() {
  const server = http.createServer((request, response) => {
    const url = new URL(request.url, "http://localhost");
    const relative = decodeURIComponent(url.pathname).replace(/^\/circle\//, "") || "index.html";
    const file = path.join(DEMO, relative);
    if (!file.startsWith(DEMO) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      response.writeHead(404); response.end(); return;
    }
    response.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream" });
    fs.createReadStream(file).pipe(response);
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

(async () => {
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}/circle/`;
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
  const results = [];
  try {
    const laptop = await browser.newContext({ viewport: { width: 1366, height: 768 } });
    await checkNewcomer(laptop, base + "workbench.html", (target) => target.click());
    await laptop.close();
    for (const phone of PHONES) {
      const context = await browser.newContext({ ...devices[phone] });
      await checkNewcomer(context, base + "workbench.html", (target) => target.tap());
      const flow = await context.newPage();
      await flow.emulateMedia({ reducedMotion: "reduce" });
      await flow.goto(base);
      await flow.locator(".hero-cta a[href='workbench.html']").tap();
      const hear = flow.locator("#hear-session");
      await flow.waitForFunction(() => document.querySelector("#hear-session")?.disabled === false);
      assert.equal(await flow.locator("#play").textContent(), "▶ Play");
      await hear.tap();
      await flow.getByRole("button", { name: "Mute session" }).waitFor();
      await flow.waitForFunction(() => Number(document.querySelector("#scrub").value) > 0);
      await hear.tap();
      assert.equal(await flow.locator("#demo-audio-status").textContent(), "Muted");
      await flow.close();
      for (const page of PAGES) {
        const tab = await context.newPage();
        const errors = [];
        tab.on("pageerror", (error) => errors.push(error.message));
        tab.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
        tab.on("requestfailed", (request) => errors.push(`failed ${request.url()}`));
        tab.on("response", (response) => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
        await tab.goto(base + page, { waitUntil: "networkidle" });
        await tab.waitForTimeout(500);
        if (page === "circle-3d-viewer.html") await checkSchematic(tab);
        const layout = await tab.evaluate(() => {
          const viewport = document.documentElement.clientWidth;
          const wide = [...document.querySelectorAll("body *")].filter((element) => {
            const box = element.getBoundingClientRect();
            return box.width > 0 && box.right > viewport + 1 && getComputedStyle(element).position !== "fixed";
          }).slice(0, 5).map((element) => element.tagName.toLowerCase() + (element.id ? `#${element.id}` : ""));
          return { viewport, scrollWidth: document.documentElement.scrollWidth, wide };
        });
        const ok = layout.scrollWidth <= layout.viewport && errors.length === 0;
        results.push({ phone, page: "/" + page, ok, ...layout, errors });
        await tab.close();
      }
      await context.close();
    }
  } finally {
    await browser.close();
    server.close();
  }
  const ok = results.every((result) => result.ok);
  console.log(JSON.stringify({ ok, results }, null, 2));
  process.exit(ok ? 0 : 1);
})();
