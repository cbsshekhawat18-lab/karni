/**
 * `@karni/ui/vite`: what a Vite app needs from @karni/ui at build time.
 *
 *   import { karniTheme } from "@karni/ui/vite";
 *   export default defineConfig({ plugins: [react(), karniTheme()] });
 *
 * Typed structurally, so it needs no `vite` types of its own.
 */
import { createHash } from "node:crypto";
import { KARNI_THEME_SCRIPT } from "./src/theme/script";

/** The one tag Vite's `transformIndexHtml` adds to index.html: the theme script, as a file. */
export interface KarniHtmlTag {
  tag: "script";
  attrs: { src: string };
  injectTo: "head-prepend";
}

/** What `karniTheme()` takes. */
export interface KarniThemeOptions {
  /**
   * A single-theme app (pair it with `<ThemeProvider only="light">`). `"light"`
   * adds no script at all: light is what the page paints without one.
   */
  only?: "light" | "dark";
}

/** The parts of Vite's resolved config the plugin reads. */
export interface KarniResolvedConfig {
  base: string;
  build?: { assetsDir?: string };
}

/** The parts of a Node response the dev server's middleware writes. */
export interface KarniServerResponse {
  setHeader(name: string, value: string): unknown;
  end(body: string): unknown;
}

/** The parts of Vite's dev server the plugin uses. */
export interface KarniDevServer {
  middlewares: {
    use(
      handler: (request: { url?: string }, response: KarniServerResponse, next: () => void) => void,
    ): unknown;
  };
}

/** The part of Rollup's plugin context `generateBundle` uses. */
export interface KarniEmitContext {
  emitFile(file: { type: "asset"; fileName: string; source: string }): string;
}

/** The plugin object `karniTheme()` returns (a Vite `Plugin`). */
export interface KarniThemePlugin {
  name: "karni-theme";
  configResolved: (config: KarniResolvedConfig) => void;
  configureServer: (server: KarniDevServer) => void;
  generateBundle: (this: KarniEmitContext) => void;
  transformIndexHtml: () => KarniHtmlTag[];
}

/** The script a single dark theme needs: no choice to read, dark from the first paint. */
const DARK_SCRIPT =
  'document.documentElement.classList.add("dark");document.documentElement.style.colorScheme="dark";';

/** The theme script's file name: its content's hash in it, so a browser may keep it for good. */
export function themeScriptName(source: string, assetsDir = "assets"): string {
  const hash = createHash("sha256").update(source).digest("hex").slice(0, 8);
  const folder = assetsDir.replace(/^\/+|\/+$/g, "");
  return `${folder ? `${folder}/` : ""}karni-theme-${hash}.js`;
}

/**
 * Loads the theme script first in index.html's <head>, as a file of the app
 * (`assets/karni-theme-<hash>.js`), so the page paints in the user's theme
 * (stored, else the system's) before React starts. A file, not an inline
 * script: a Content-Security-Policy of `script-src 'self'` allows it wherever
 * the app is served. Pair it with <ThemeProvider> around the app.
 * `karniTheme({ only: "light" })` is for a light-only app: no script at all.
 * Escape hatch: leave the plugin out and load KARNI_THEME_SCRIPT yourself
 * (another storage key, another framework).
 */
export function karniTheme(options: KarniThemeOptions = {}): KarniThemePlugin {
  const source =
    options.only === "light" ? "" : options.only === "dark" ? DARK_SCRIPT : KARNI_THEME_SCRIPT;
  let base = "/";
  let fileName = themeScriptName(source);
  return {
    name: "karni-theme",
    configResolved: (config) => {
      base = config.base.endsWith("/") ? config.base : `${config.base}/`;
      fileName = themeScriptName(source, config.build?.assetsDir ?? "assets");
    },
    configureServer: (server) => {
      if (!source) return;
      server.middlewares.use((request, response, next) => {
        if ((request.url ?? "").split("?")[0] !== `${base}${fileName}`) {
          next();
          return;
        }
        response.setHeader("Content-Type", "text/javascript; charset=utf-8");
        response.end(source);
      });
    },
    generateBundle() {
      if (source) this.emitFile({ type: "asset", fileName, source });
    },
    transformIndexHtml: () =>
      source
        ? [{ tag: "script", attrs: { src: `${base}${fileName}` }, injectTo: "head-prepend" }]
        : [],
  };
}
