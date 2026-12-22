/*
 * karni-site: instant navigation between the site's pages (KARNI_SITE_INSTANT_NAV).
 *
 * Every page works without this file. With it, a link to another page of the
 * site is fetched while the pointer rests on it (or a finger touches it), and
 * a click swaps the page in place: the title, the description, the canonical
 * link, the share tags, the JSON-LD and the body change, the address bar
 * follows, and Back and Forward work. Any error loads the page as usual.
 *
 * A link loads as usual when it goes to another origin, has `download` or a
 * `target`, points at a file (a path with an extension other than .html) or
 * at a path in the script's `data-skip` (the API, the staff app, static and
 * media files, KARNI_SITE_INSTANT_NAV_SKIP), or carries `data-no-swap`.
 * An answer is swapped only when it is a page of this site with this script
 * on it: the admin, the staff app and an API answer load as usual, so the
 * admin's path never needs to be written into the page.
 *
 * Events on `document`: `page:leave` before a swap (detail.url, the page
 * being left) and `page:load` after it (detail.url, the new page). The body's
 * scripts run again after each swap, as on a first load. A script marked
 * `data-nav-once` runs once only: it binds again on `page:load` instead
 * (forms.js does).
 *
 * It is a static file of the site, with no inline code, so it runs under
 * Karni's Content-Security-Policy as it is.
 */
(function () {
  "use strict";

  if (
    !window.fetch ||
    !window.DOMParser ||
    !window.history ||
    !history.pushState
  ) {
    return;
  }
  var self = document.currentScript;
  if (!self || window.__siteInstantNav) {
    return;
  }
  window.__siteInstantNav = true;
  var scriptPath = new URL(self.src, location.href).pathname;
  var skip = (self.getAttribute("data-skip") || "")
    .split(/\s+/)
    .filter(Boolean);
  var REST_MS = 65;
  var TTL_MS = 30000;
  var cache = new Map();
  var ran = new Set();
  var HEAD = [
    'meta[name="description"]',
    'meta[name="robots"]',
    'link[rel="canonical"]',
    'link[rel="alternate"][hreflang]',
    'meta[property^="og:"]',
    'meta[name^="twitter:"]',
    'script[type="application/ld+json"]',
  ].join(",");

  Array.prototype.forEach.call(
    document.querySelectorAll("script[src]"),
    function (script) {
      ran.add(script.src);
    },
  );

  function target(link) {
    if (
      !link ||
      !link.href ||
      link.hasAttribute("download") ||
      link.hasAttribute("data-no-swap")
    ) {
      return null;
    }
    var name = (link.getAttribute("target") || "").toLowerCase();
    if (name && name !== "_self") {
      return null;
    }
    var url;
    try {
      url = new URL(link.href, location.href);
    } catch (error) {
      return null;
    }
    if (url.origin !== location.origin || !/^https?:$/.test(url.protocol)) {
      return null;
    }
    var path = url.pathname;
    for (var i = 0; i < skip.length; i += 1) {
      if (path.indexOf(skip[i]) === 0) {
        return null;
      }
    }
    var last = path.split("/").pop();
    if (/\.[a-z0-9]+$/i.test(last) && !/\.html?$/i.test(last)) {
      return null;
    }
    if (
      url.pathname === location.pathname &&
      url.search === location.search &&
      url.hash
    ) {
      return null; // a jump within this page
    }
    return url;
  }

  function key(url) {
    return url.origin + url.pathname + url.search;
  }

  function load(url) {
    var found = cache.get(key(url));
    if (found && Date.now() - found.at < TTL_MS) {
      return found.page;
    }
    var page = fetch(key(url), {
      credentials: "same-origin",
      headers: { Accept: "text/html" },
    }).then(function (response) {
      var type = response.headers.get("Content-Type") || "";
      if (!response.ok || type.indexOf("text/html") === -1) {
        throw new Error("not a page");
      }
      if (new URL(response.url).origin !== location.origin) {
        throw new Error("another origin");
      }
      return response.text().then(function (text) {
        return { url: response.url, text: text };
      });
    });
    page.catch(function () {
      cache.delete(key(url));
    });
    cache.set(key(url), { at: Date.now(), page: page });
    return page;
  }

  function parse(page) {
    var next = new DOMParser().parseFromString(page.text, "text/html");
    var ours = Array.prototype.some.call(
      next.querySelectorAll("script[src]"),
      function (script) {
        return (
          new URL(script.getAttribute("src"), page.url).pathname === scriptPath
        );
      },
    );
    if (!ours || !next.body) {
      throw new Error("not a page of this site");
    }
    return next;
  }

  function runScripts(body) {
    Array.prototype.forEach.call(
      body.querySelectorAll("script"),
      function (old) {
        var type = (old.getAttribute("type") || "").toLowerCase();
        if (type && type !== "text/javascript" && type !== "module") {
          return; // data, such as JSON
        }
        var src = old.src;
        if (src && new URL(src).pathname === scriptPath) {
          return;
        }
        if (src && old.hasAttribute("data-nav-once") && ran.has(src)) {
          return;
        }
        if (type === "module" && src && ran.has(src)) {
          return; // a module runs once per document in any case
        }
        var script = document.createElement("script");
        Array.prototype.forEach.call(old.attributes, function (attribute) {
          script.setAttribute(attribute.name, attribute.value);
        });
        script.textContent = old.textContent;
        if (src) {
          script.async = false;
          ran.add(src);
        }
        old.parentNode.replaceChild(script, old);
      },
    );
  }

  function swapHead(next) {
    document.title = next.title;
    Array.prototype.forEach.call(
      document.head.querySelectorAll(HEAD),
      function (node) {
        node.parentNode.removeChild(node);
      },
    );
    Array.prototype.forEach.call(
      next.head.querySelectorAll(HEAD),
      function (node) {
        document.head.appendChild(document.importNode(node, true));
      },
    );
    var have = new Set();
    Array.prototype.forEach.call(
      document.head.querySelectorAll('link[rel="stylesheet"]'),
      function (node) {
        have.add(node.href);
      },
    );
    Array.prototype.forEach.call(
      next.head.querySelectorAll('link[rel="stylesheet"]'),
      function (node) {
        var href = new URL(node.getAttribute("href"), location.href).href;
        if (!have.has(href)) {
          document.head.appendChild(document.importNode(node, true));
        }
      },
    );
    var lang = next.documentElement.getAttribute("lang");
    if (lang) {
      document.documentElement.setAttribute("lang", lang);
    } else {
      document.documentElement.removeAttribute("lang");
    }
  }

  function place(url, y) {
    if (y !== undefined) {
      window.scrollTo(0, y); // Back or Forward: where the page was
      return;
    }
    var spot = url.hash
      ? document.getElementById(decodeURIComponent(url.hash.slice(1)))
      : null;
    if (spot) {
      spot.scrollIntoView();
    } else {
      window.scrollTo(0, 0);
    }
    var main = document.querySelector("main") || document.querySelector("h1");
    if (main) {
      if (!main.hasAttribute("tabindex")) {
        main.setAttribute("tabindex", "-1");
      }
      main.focus({ preventScroll: true });
    }
  }

  function emit(name, url) {
    document.dispatchEvent(new CustomEvent(name, { detail: { url: url } }));
  }

  function go(url, how, y) {
    return load(url)
      .then(function (page) {
        var next = parse(page);
        var landed = new URL(page.url);
        if (url.hash && !landed.hash) {
          landed.hash = url.hash;
        }
        emit("page:leave", location.href);
        if (how === "push") {
          history.replaceState(
            { siteNav: true, y: window.scrollY },
            "",
            location.href,
          );
          history.pushState({ siteNav: true, y: 0 }, "", landed.href);
          if ("scrollRestoration" in history) {
            history.scrollRestoration = "manual"; // this script restores it, after the swap
          }
        } else if (how === "replace") {
          history.replaceState({ siteNav: true, y: y || 0 }, "", landed.href);
        }
        swapHead(next);
        var body = document.importNode(next.body, true);
        document.body.replaceWith(body);
        runScripts(body);
        place(landed, y);
        emit("page:load", landed.href);
      })
      .catch(function () {
        if (how === "pop") {
          location.reload();
        } else {
          location.assign(url.href);
        }
      });
  }

  var resting = null;
  function prefetch(event) {
    var link = event.target.closest ? event.target.closest("a[href]") : null;
    var url = target(link);
    if (!url || key(url) === key(new URL(location.href))) {
      return;
    }
    if (event.type === "touchstart") {
      load(url).catch(function () {});
      return;
    }
    clearTimeout(resting);
    resting = setTimeout(function () {
      load(url).catch(function () {});
    }, REST_MS);
  }

  document.addEventListener("mouseover", prefetch, { passive: true });
  document.addEventListener("touchstart", prefetch, { passive: true });
  document.addEventListener("focusin", prefetch);
  document.addEventListener("mouseout", function () {
    clearTimeout(resting);
  });

  document.addEventListener("click", function (event) {
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    var link = event.target.closest ? event.target.closest("a[href]") : null;
    var url = target(link);
    if (!url) {
      return;
    }
    event.preventDefault();
    go(url, "push");
  });

  window.addEventListener("popstate", function (event) {
    if (!event.state || !event.state.siteNav) {
      return;
    }
    go(new URL(location.href), "pop", event.state.y);
  });

  // Remember where each page is scrolled to, for Back and Forward.
  var settle = null;
  window.addEventListener(
    "scroll",
    function () {
      clearTimeout(settle);
      settle = setTimeout(function () {
        history.replaceState(
          { siteNav: true, y: window.scrollY },
          "",
          location.href,
        );
      }, 100);
    },
    { passive: true },
  );
  history.replaceState({ siteNav: true, y: window.scrollY }, "", location.href);
})();
