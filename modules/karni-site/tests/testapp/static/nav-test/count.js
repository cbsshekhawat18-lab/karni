// A design's own script at the end of the body: it runs on every page, swapped or loaded.
window.navTestRuns = (window.navTestRuns || 0) + 1;
document.body.setAttribute("data-runs", String(window.navTestRuns));
