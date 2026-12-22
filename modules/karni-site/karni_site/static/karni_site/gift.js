/*
 * karni-site: the gift planner {% karni_gift %} renders.
 *
 * A frequency button puts its value in the form's hidden input, a preset
 * amount button puts its amount in the visitor's own amount, and the summary
 * follows the program, the frequency and the amount. The pressed button gets
 * aria-pressed="true" and the chosen class (data-karni-chosen-class). forms.js
 * posts the form and follows the answer to the payment page. A static file
 * with no inline code, so it runs under Karni's Content-Security-Policy.
 */
(function () {
  "use strict";

  if (!document.querySelectorAll) {
    return;
  }

  function each(nodes, callback) {
    Array.prototype.forEach.call(nodes, callback);
  }

  function press(buttons, chosen, on) {
    var names = (chosen || "").split(/\s+/).filter(Boolean);
    each(buttons, function (button) {
      var pressed = on(button);
      button.setAttribute("aria-pressed", pressed ? "true" : "false");
      names.forEach(function (name) {
        button.classList.toggle(name, pressed);
      });
    });
  }

  function money(value, symbol, places) {
    var fixed = value.toFixed(places);
    var parts = fixed.split(".");
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    return symbol + parts.join(".");
  }

  function enhance(form) {
    if (form.getAttribute("data-karni-gift-ready")) {
      return;
    }
    form.setAttribute("data-karni-gift-ready", "true");
    var data = form.dataset;
    var places = parseInt(data.karniPlaces || "2", 10);
    var amount = form.querySelector("[data-karni-gift-amount]");
    var frequencies = form.querySelectorAll("[data-karni-frequency]");
    var presets = form.querySelectorAll("[data-karni-amount]");
    var hidden = null;
    if (frequencies.length) {
      var holder = frequencies[0].closest("[data-karni-field]");
      hidden = holder ? holder.querySelector('input[type="hidden"]') : null;
    }

    function show(name, text) {
      each(form.querySelectorAll('[data-karni-gift-show="' + name + '"]'), function (node) {
        node.textContent = text;
      });
    }

    function update() {
      var value = amount ? Number(amount.value) : NaN;
      press(presets, data.karniChosenClass, function (button) {
        return Number(button.getAttribute("data-karni-amount")) === value;
      });
      var per = "";
      each(frequencies, function (button) {
        if (button.getAttribute("aria-pressed") === "true") {
          per = button.getAttribute("data-karni-per") || "";
          if (hidden) {
            show(hidden.name, button.textContent);
          }
        }
      });
      if (amount) {
        show(
          amount.name,
          isFinite(value) && value > 0 ? money(value, data.karniSymbol || "", places) + per : ""
        );
      }
      each(form.querySelectorAll("select"), function (select) {
        var option = select.options[select.selectedIndex];
        show(select.name, option ? option.textContent : "");
      });
    }

    each(frequencies, function (button) {
      button.addEventListener("click", function () {
        press(frequencies, data.karniChosenClass, function (other) {
          return other === button;
        });
        if (hidden) {
          hidden.value = button.getAttribute("data-karni-frequency");
        }
        update();
      });
    });
    each(presets, function (button) {
      button.addEventListener("click", function () {
        if (amount) {
          amount.value = button.getAttribute("data-karni-amount");
        }
        update();
      });
    });
    if (amount) {
      amount.addEventListener("input", update);
    }
    each(form.querySelectorAll("select"), function (select) {
      select.addEventListener("change", update);
    });
    update();
  }

  function start() {
    each(document.querySelectorAll("form[data-karni-gift]"), enhance);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
