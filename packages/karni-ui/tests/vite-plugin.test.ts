import { describe, expect, it, vi } from "vitest";
import { KARNI_THEME_SCRIPT, THEME_STORAGE_KEY } from "../src/index";
import { karniTheme, themeScriptName } from "../vite-plugin";

function emitted(
  plugin: ReturnType<typeof karniTheme>,
): Array<{ fileName: string; source: string }> {
  const files: Array<{ fileName: string; source: string }> = [];
  plugin.generateBundle.call({
    emitFile: (file) => {
      files.push({ fileName: file.fileName, source: file.source });
      return file.fileName;
    },
  });
  return files;
}

describe("karniTheme (@karni/ui/vite)", () => {
  it("loads the theme script first in <head> as a file of the app, never inline", () => {
    const plugin = karniTheme();
    plugin.configResolved({ base: "/app/" });
    const name = themeScriptName(KARNI_THEME_SCRIPT);
    expect(name).toMatch(/^assets\/karni-theme-[0-9a-f]{8}\.js$/);
    expect(plugin.name).toBe("karni-theme");
    expect(plugin.transformIndexHtml()).toEqual([
      { tag: "script", attrs: { src: `/app/${name}` }, injectTo: "head-prepend" },
    ]);
    expect(JSON.stringify(plugin.transformIndexHtml())).not.toContain("children");
    expect(emitted(plugin)).toEqual([{ fileName: name, source: KARNI_THEME_SCRIPT }]);
  });

  it("serves the same file from the dev server", () => {
    const plugin = karniTheme();
    plugin.configResolved({ base: "/" });
    let handler: Parameters<
      Parameters<typeof plugin.configureServer>[0]["middlewares"]["use"]
    >[0] = () => undefined;
    plugin.configureServer({ middlewares: { use: (fn) => (handler = fn) } });
    const response = { setHeader: vi.fn(), end: vi.fn() };
    const next = vi.fn();
    handler({ url: `/${themeScriptName(KARNI_THEME_SCRIPT)}?v=1` }, response, next);
    expect(response.end).toHaveBeenCalledWith(KARNI_THEME_SCRIPT);
    handler({ url: "/src/main.tsx" }, response, next);
    expect(next).toHaveBeenCalledOnce();
  });

  it("adds no script for a light-only app", () => {
    const plugin = karniTheme({ only: "light" });
    plugin.configResolved({ base: "/" });
    expect(plugin.transformIndexHtml()).toEqual([]);
    expect(emitted(plugin)).toEqual([]);
  });

  it("reads the key ThemeProvider writes", () => {
    expect(KARNI_THEME_SCRIPT).toContain(`localStorage.getItem("${THEME_STORAGE_KEY}")`);
  });
});
