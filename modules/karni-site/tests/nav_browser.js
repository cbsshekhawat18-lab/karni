// The browser half of test_instant_nav.py:
// node nav_browser.js <playwright> <base> <shots> <data prefix> <form id>
const { chromium } = require(process.argv[2]);
const base = process.argv[3];
const P = process.argv[5] || "karni"; // the forms' data prefix: data-<P>-form
const FORM = `form[data-${P}-form="subscriber"]`;
const EMAIL = `#${process.argv[6] || "karni-form-subscriber"}-email`;
const TAG = process.argv[7] || "nav";

(async () => {
  const browser = await chromium.launch();
  const out = { problems: [], widths: {} };
  for (const [name, viewport] of [["desktop", { width: 1280, height: 800 }], ["phone", { width: 390, height: 844 }]]) {
    const page = await browser.newPage({ viewport, hasTouch: name === "phone" });
    const r = {};
    const documents = [];
    const fetched = [];
    page.on("console", (m) => {
      // The failing page's own 500 is the test's, not a problem.
      if (m.type() === "error" && !(m.location().url || "").endsWith("/broken/")) out.problems.push(`${name}: ${m.text()}`);
    });
    page.on("pageerror", (e) => out.problems.push(`${name}: ${e}`));
    page.on("request", (q) => {
      if (q.resourceType() === "document") documents.push(new URL(q.url()).pathname);
      if (q.resourceType() === "fetch") fetched.push(new URL(q.url()).pathname);
    });
    await page.goto(base + "/");
    await page.waitForFunction(() => window.__siteInstantNav === true);
    await page.evaluate(() => {
      window.marker = "kept";
      window.events = [];
      document.addEventListener("page:leave", (e) => window.events.push(["leave", new URL(e.detail.url).pathname]));
      document.addEventListener("page:load", (e) => window.events.push(["load", new URL(e.detail.url).pathname]));
    });

    // Prefetch while the pointer rests on the link (a touch on a phone), then swap on click.
    if (name === "phone") {
      await page.dispatchEvent("#to-two", "touchstart");
    } else {
      await page.hover("#to-two");
    }
    await page.waitForTimeout(300);
    r.prefetched = fetched.filter((p) => p === "/two/").length;
    await page.click("#to-two");
    await page.waitForFunction(() => document.title === "Two");
    // The body's script loads again (from the cache) and runs: wait for it, up to 5 s.
    await page.waitForFunction(() => document.body.hasAttribute("data-runs"), null, { timeout: 5000 }).catch(() => {});
    r.fetchesAfterClick = fetched.filter((p) => p === "/two/").length;
    r.swap = await page.evaluate(() => ({
      marker: window.marker,
      url: location.pathname,
      h1: document.querySelector("h1").textContent,
      lang: document.documentElement.lang,
      description: document.querySelector('meta[name="description"]').content,
      descriptions: document.querySelectorAll('meta[name="description"]').length,
      canonical: document.querySelector('link[rel="canonical"]').href,
      jsonld: JSON.parse(document.querySelector('script[type="application/ld+json"]').textContent).url,
      ogTitle: document.querySelector('meta[property="og:title"]').content,
      runs: document.body.getAttribute("data-runs"),
      events: window.events,
    }));

    // A form on the swapped-in page submits in place (forms.js bound again).
    await page.waitForSelector(`${FORM}[data-${P}-enhanced]`);
    await page.fill(EMAIL, `reader-${name}@example.com`);
    await Promise.all([
      page.waitForResponse((q) => q.url().endsWith("/forms/subscriber/")),
      page.click(`${FORM} [type="submit"]`),
    ]);
    await page.waitForFunction((selector) => {
      const s = document.querySelector(selector);
      return s && s.textContent.trim() !== "";
    }, `${FORM} [data-${P}-form-message]`);
    r.form = {
      message: (await page.textContent(`${FORM} [data-${P}-form-message]`)).trim(),
      url: await page.evaluate(() => location.pathname),
      marker: await page.evaluate(() => window.marker),
    };
    await page.screenshot({ path: process.argv[4] + `/${TAG}-${name}-two.png` });

    // A page further down, to a fragment: the swap scrolls to it.
    await page.click("#to-three");
    await page.waitForFunction(() => document.title === "Three");
    r.fragment = await page.evaluate(() => ({ hash: location.hash, y: window.scrollY > 1000 }));

    // Back and Forward swap the pages again, in the same document.
    await page.goBack();
    await page.waitForFunction(() => document.title === "Two");
    r.back = await page.evaluate(() => ({ url: location.pathname, h1: document.querySelector("h1").textContent, marker: window.marker, lang: document.documentElement.lang }));
    await page.goBack();
    await page.waitForFunction(() => document.title === "One");
    r.backAgain = await page.evaluate(() => ({ url: location.pathname, marker: window.marker, lang: document.documentElement.lang, jsonld: JSON.parse(document.querySelector('script[type="application/ld+json"]').textContent).url }));
    await page.goForward();
    await page.waitForFunction(() => document.title === "Two");
    r.forward = await page.evaluate(() => ({ url: location.pathname, marker: window.marker }));
    r.documents = documents.slice();

    // What loads as usual: a page that fails, the admin, a file, a data-no-swap link.
    const usual = {};
    for (const id of ["to-broken", "to-admin", "to-file", "to-full"]) {
      await page.goto(base + "/");
      await page.waitForFunction(() => window.__siteInstantNav === true);
      await page.evaluate(() => { window.marker = "kept"; });
      await Promise.all([page.waitForEvent("load"), page.click("#" + id)]);
      usual[id] = { url: new URL(page.url()).pathname, marker: await page.evaluate(() => window.marker || null) };
    }
    r.usual = usual;

    // Download, new tab and another origin: the script leaves the click to the browser.
    await page.goto(base + "/");
    await page.waitForFunction(() => window.__siteInstantNav === true);
    // A window listener runs after the script's own (on document): it sees whether the
    // script took the click, then stops the browser from following the link.
    r.taken = await page.evaluate(() => ["to-two", "to-download", "to-tab", "to-away"].map((id) => {
      let taken = null;
      window.addEventListener("click", (e) => { taken = e.defaultPrevented; e.preventDefault(); }, { once: true });
      document.getElementById(id).dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, button: 0 }));
      return [id, taken];
    }));
    out.widths[name] = r;
    await page.close();
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
