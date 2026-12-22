/*
 * Runs gift.js on a rendered gift page in jsdom, for test_white_label.py.
 *
 * node gift_dom.js <jsdom module> <page.html> <gift.js> [<data-prefix>]
 *
 * The script is added the way the page loads it (with its data-prefix), then a
 * preset amount and the second frequency are clicked. Prints what changed, as JSON.
 * With GIFT_DOM_SWAP=1 the form is first replaced by a fresh copy and `page:load`
 * fires, as instant navigation does after a swap.
 */
"use strict";

const fs = require("fs");
const { JSDOM } = require(process.argv[2]);
const html = fs.readFileSync(process.argv[3], "utf8");
const code = fs.readFileSync(process.argv[4], "utf8");
const prefix = process.argv[5] || "";

const dom = new JSDOM(html, { runScripts: "dangerously" });
const document = dom.window.document;
const script = document.createElement("script");
if (prefix) {
  script.setAttribute("data-prefix", prefix);
}
script.textContent = code;
document.body.appendChild(script);

document.addEventListener("DOMContentLoaded", () => setTimeout(check, 0));

function check() {
  if (process.env.GIFT_DOM_SWAP === "1") {
    const old = document.querySelector("form");
    const fresh = old.cloneNode(true);
    fresh.removeAttribute("data-" + (prefix || "karni") + "-gift-ready");
    old.replaceWith(fresh);
    document.dispatchEvent(new dom.window.Event("page:load"));
  }
  const form = document.querySelector("form");
  const amount = form.querySelector('input[name="amount"]');
  const preset = Array.from(form.querySelectorAll("button[aria-pressed]")).find(
    (button) => button.textContent.trim() === "$100",
  );
  const frequency = form.querySelector(
    'input[type="hidden"][name="frequency"]',
  );
  const monthly = Array.from(
    form.querySelectorAll("button[aria-pressed]"),
  ).find((button) => button.textContent.trim() === "Monthly");
  if (preset) {
    preset.click();
  }
  if (monthly) {
    monthly.click();
  }
  const shows = {};
  form
    .querySelectorAll("[data-" + (prefix || "karni") + "-gift-show]")
    .forEach((node) => {
      shows[node.getAttribute("data-" + (prefix || "karni") + "-gift-show")] =
        node.textContent.trim();
    });
  process.stdout.write(
    JSON.stringify({
      ready: Boolean(
        form.getAttribute("data-" + (prefix || "karni") + "-gift-ready"),
      ),
      amount: amount ? amount.value : null,
      pressed: preset ? preset.getAttribute("aria-pressed") : null,
      frequency: frequency ? frequency.value : null,
      shows: shows,
    }),
  );
}
