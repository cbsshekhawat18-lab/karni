/*
 * The site's public forms, submitted in place.
 *
 * A form works without this file: it posts to the site's form view, which
 * redirects back with ?sent=<form> or renders the page again with the errors.
 * This script posts the same data with fetch, asks for JSON, and shows the
 * answer where the form is: the success message, each field's error next to
 * it, the rate-limit message. It is a static file from the site itself, with
 * no inline code, so it runs under the site's Content-Security-Policy as it is.
 * Class names and texts come from the form's data attributes. Their prefix is
 * the script tag's data-prefix (data-<prefix>-form, data-<prefix>-success, ...).
 * With instant navigation it runs once and binds the forms of each page
 * swapped in on `page:load`.
 */
(function () {
  "use strict";

  if (!window.fetch || !window.FormData || !document.querySelectorAll) {
    return;
  }
  var self = document.currentScript;
  var DATA = "data-" + ((self && self.getAttribute("data-prefix")) || "karni") + "-";

  function classes(value) {
    return (value || "").split(/\s+/).filter(Boolean);
  }

  function addClasses(element, value) {
    classes(value).forEach(function (name) {
      element.classList.add(name);
    });
  }

  function removeClasses(element, value) {
    classes(value).forEach(function (name) {
      element.classList.remove(name);
    });
  }

  function controls(form, name) {
    return Array.prototype.filter.call(form.elements, function (element) {
      return element.name === name;
    });
  }

  function enhance(form) {
    if (form.getAttribute(DATA + "enhanced")) {
      return;
    }
    form.setAttribute(DATA + "enhanced", "true");
    var data = function (name) {
      return form.getAttribute(DATA + name);
    };
    var status = form.querySelector("[" + DATA + "form-message]");
    var button = form.querySelector('[type="submit"]');

    function say(kind, text) {
      if (!status) {
        return;
      }
      removeClasses(status, data("success-class"));
      removeClasses(status, data("failure-class"));
      addClasses(status, kind === "success" ? data("success-class") : data("failure-class"));
      status.textContent = text;
      status.hidden = !text;
    }

    function clear() {
      Array.prototype.forEach.call(form.querySelectorAll("[" + DATA + "error]"), function (node) {
        node.parentNode.removeChild(node);
      });
      Array.prototype.forEach.call(form.querySelectorAll('[aria-invalid="true"]'), function (node) {
        node.removeAttribute("aria-invalid");
        removeClasses(node, data("invalid-class"));
        var described = (node.getAttribute("aria-describedby") || "")
          .split(/\s+/)
          .filter(function (id) {
            return id && !/-error$/.test(id);
          })
          .join(" ");
        if (described) {
          node.setAttribute("aria-describedby", described);
        } else {
          node.removeAttribute("aria-describedby");
        }
      });
    }

    function showErrors(errors) {
      var first = null;
      var loose = [];
      Object.keys(errors || {}).forEach(function (name) {
        var messages = [].concat(errors[name]).join(" ");
        var wrapper = name ? form.querySelector("[" + DATA + 'field="' + name + '"]') : null;
        if (!wrapper) {
          loose.push(messages);
          return;
        }
        var id = wrapper.getAttribute(DATA + "field-id") + "-error";
        var note = document.createElement("p");
        note.id = id;
        note.setAttribute(DATA + "error", "");
        addClasses(note, data("error-class"));
        note.textContent = messages;
        wrapper.appendChild(note);
        controls(form, name).forEach(function (control) {
          control.setAttribute("aria-invalid", "true");
          addClasses(control, data("invalid-class"));
          var described = control.getAttribute("aria-describedby");
          control.setAttribute("aria-describedby", described ? described + " " + id : id);
          first = first || control;
        });
      });
      if (first && first.focus) {
        first.focus();
      }
      return loose;
    }

    // A captcha's answer is good for one submission: the widget asks again after each.
    // The provider's script is a global of its name (turnstile, hcaptcha) with reset().
    function resetCaptcha() {
      var provider = data("captcha");
      var widget = provider ? window[provider] : null;
      var element = form.querySelector("[data-sitekey]");
      if (widget && widget.reset && element) {
        var id = element.getAttribute("data-hcaptcha-widget-id") || element;
        try {
          widget.reset(id);
        } catch (error) {
          // a widget that is not rendered yet has nothing to reset
        }
      }
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      clear();
      say("", "");
      if (button) {
        button.disabled = true;
      }
      var token = form.querySelector('[name="csrfmiddlewaretoken"]');
      fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        credentials: "same-origin",
        headers: {
          Accept: "application/json",
          "X-CSRFToken": token ? token.value : "",
        },
      })
        .then(function (response) {
          return response
            .json()
            .catch(function () {
              return {};
            })
            .then(function (body) {
              return { code: response.status, body: body || {} };
            });
        })
        .then(function (result) {
          var body = result.body;
          var kind = body.status || (result.code === 429 ? "throttled" : "failed");
          if (body.ok) {
            if (form.hasAttribute(DATA + "follow") && body.redirect) {
              window.location.assign(body.redirect);
              return;
            }
            form.reset();
            say("success", data("success") || body.message || "");
            return;
          }
          var loose = kind === "invalid" ? showErrors(body.errors) : [];
          var text = data(kind);
          say("failure", [text || body.message || ""].concat(loose).join(" ").trim());
        })
        .catch(function () {
          say("failure", data("failed") || "");
        })
        .then(function () {
          resetCaptcha();
          if (button) {
            button.disabled = false;
          }
        });
    });
  }

  function start() {
    Array.prototype.forEach.call(document.querySelectorAll("form[" + DATA + "form]"), enhance);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
  document.addEventListener("page:load", start);
})();
