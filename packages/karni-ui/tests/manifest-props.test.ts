/**
 * scripts/generate-manifest.mjs — each component's props and each hook's signature
 * (scripts/manifest-props.mjs), which `karni explain ui <Component>` prints.
 */
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

const packageRoot = process.cwd();
const script = resolve(packageRoot, "scripts/generate-manifest.mjs");

interface Prop {
  name: string;
  type: string;
  required: boolean;
  default?: string;
}

interface Manifest {
  props: Record<string, { props: Prop[]; inherited: number; from: string[] }>;
  signatures: Record<string, { signature: string; returns: string[] }>;
}

const cleanups: string[] = [];

afterEach(() => {
  for (const dir of cleanups.splice(0)) {
    rmSync(dir, { recursive: true, force: true });
  }
});

function generate(root: string): Manifest {
  execFileSync(process.execPath, [script, "--root", root], { encoding: "utf8" });
  return JSON.parse(readFileSync(join(root, "dist/manifest.json"), "utf8")) as Manifest;
}

describe("generate-manifest props", () => {
  it("lists a component's own props with type, required and default", () => {
    const root = mkdtempSync(join(tmpdir(), "karni-manifest-props-"));
    cleanups.push(root);
    mkdirSync(join(root, "src"), { recursive: true });
    writeFileSync(
      join(root, "src/index.ts"),
      'export { Badge, Panel, useCounter } from "./parts";\n',
    );
    writeFileSync(
      join(root, "src/parts.ts"),
      [
        'export interface BadgeProps { label: string; tone?: "info" | "warn"; count?: number }',
        'export function Badge({ tone = "info", count = 0, label }: BadgeProps) {',
        "  return label + tone + count;",
        "}",
        "export function Panel(props: { open?: boolean; title: string }) {",
        "  const { open = false, title } = props;",
        "  return String(open) + title;",
        "}",
        "export function useCounter(start: number): { count: number; reset?: () => void } {",
        "  return { count: start };",
        "}",
        "",
      ].join("\n"),
    );
    const manifest = generate(root);
    expect(manifest.props.Badge).toEqual({
      props: [
        { name: "label", type: "string", required: true },
        { name: "tone", type: '"info" | "warn"', required: false, default: '"info"' },
        { name: "count", type: "number", required: false, default: "0" },
      ],
      inherited: 0,
      from: [],
    });
    expect(manifest.props.Panel?.props).toEqual([
      { name: "title", type: "string", required: true },
      { name: "open", type: "boolean", required: false, default: "false" },
    ]);
    expect(manifest.signatures.useCounter).toEqual({
      signature: "(start: number): { count: number; reset?: (() => void) | undefined; }",
      returns: ["count: number", "reset?: () => void"],
    });
  });

  it("describes the package's own components and hooks", () => {
    const manifest = generate(packageRoot);
    const table = manifest.props.ResourceTable;
    expect(table?.props[0]).toEqual({ name: "resource", type: "string", required: true });
    expect(table?.props).toContainEqual({
      name: "syncUrl",
      type: "boolean",
      required: false,
      default: "true",
    });
    const button = manifest.props.Button;
    expect(button?.inherited).toBeGreaterThan(100);
    expect(button?.from).toContain("ButtonHTMLAttributes");
    expect(manifest.signatures.useToast?.returns).toContain("dismiss: (id?: string) => void");
  });
});
