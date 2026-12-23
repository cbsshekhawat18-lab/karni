/*
 * The gift planner of a site's gift form, the one {% karni_gift %} renders.
 *
 * A frequency button puts its value in the form's hidden input, a preset
 * amount button puts its amount in the visitor's own amount, and the summary
 * follows the program, the frequency and the amount. The pressed button gets
 * aria-pressed="true" and the chosen class (data-<prefix>-chosen-class). forms.js
 * posts the form and follows the answer to the payment page. A static file
 * with no inline code, so it runs under the site's Content-Security-Policy.
 * The data attributes' prefix is the script tag's data-prefix, as in forms.js
 * (data-<prefix>-gift, data-<prefix>-amount, ...). With instant navigation it
 * runs once and binds the gift forms of each page swapped in on `page:load`.
 */
(function () {
  "use strict";

  if (!document.querySelectorAll) {
    return;
  }
  var self = document.currentScript;
  var DATA = "data-" + ((self && self.getAttribute("data-prefix")) || "karni") + "-";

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
    if (form.getAttribute(DATA + "gift-ready")) {
      return;
    }
    form.setAttribute(DATA + "gift-ready", "true");
    var data = function (name) {
      return form.getAttribute(DATA + name) || "";
    };
    var places = parseInt(data("places") || "2", 10);
    var amount = form.querySelector("[" + DATA + "gift-amount]");
    var frequencies = form.querySelectorAll("[" + DATA + "frequency]");
    var presets = form.querySelectorAll("[" + DATA + "amount]");
    var hidden = null;
    if (frequencies.length) {
      var holder = frequencies[0].closest("[" + DATA + "field]");
      hidden = holder ? holder.querySelector('input[type="hidden"]') : null;
    }

    function show(name, text) {
      each(form.querySelectorAll("[" + DATA + 'gift-show="' + name + '"]'), function (node) {
        node.textContent = text;
      });
    }

    function update() {
      var value = amount ? Number(amount.value) : NaN;
      press(presets, data("chosen-class"), function (button) {
        return Number(button.getAttribute(DATA + "amount")) === value;
      });
      var per = "";
      each(frequencies, function (button) {
        if (button.getAttribute("aria-pressed") === "true") {
          per = button.getAttribute(DATA + "per") || "";
          if (hidden) {
            show(hidden.name, button.textContent);
          }
        }
      });
      if (amount) {
        show(
          amount.name,
          isFinite(value) && value > 0 ? money(value, data("symbol"), places) + per : ""
        );
      }
      each(form.querySelectorAll("select"), function (select) {
        var option = select.options[select.selectedIndex];
        show(select.name, option ? option.textContent : "");
      });
    }

    each(frequencies, function (button) {
      button.addEventListener("click", function () {
        press(frequencies, data("chosen-class"), function (other) {
          return other === button;
        });
        if (hidden) {
          hidden.value = button.getAttribute(DATA + "frequency");
        }
        update();
      });
    });
    each(presets, function (button) {
      button.addEventListener("click", function () {
        if (amount) {
          amount.value = button.getAttribute(DATA + "amount");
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
    each(document.querySelectorAll("form[" + DATA + "gift]"), enhance);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
  document.addEventListener("page:load", start);
})();
