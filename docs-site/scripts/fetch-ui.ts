// Fetches the Ersa web UI (components and tokens) from the shadcn registry that ui.ersa.dev serves, into src/ersa-ui/, so this site builds
// on a machine that has no ../ersa-web checkout (a CI runner). What is fetched is pinned: ersa-ui.lock.json holds the SHA-256 of every file,
// and a build fails when the registry no longer matches it, so a change to the UI is something you review (bun run ui:update), not something
// that arrives in a build. ERSA_UI_SOURCE=<ersa-web>/packages/ui/src copies the files from a local checkout instead (not pinned; for working on the UI).
import { createHash } from "node:crypto";
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename, join, resolve } from "node:path";

const HERE = resolve(import.meta.dirname, "..");
export const DEFAULT_REGISTRY = "https://ui.ersa.dev/r";

type Fetch = (url: string) => Promise<{ ok: boolean; status: number; json(): Promise<unknown> }>;
interface Item { name: string; registryDependencies?: string[]; files: Array<{ target?: string; path: string; content: string }> }
export interface Options { registry?: string; dir?: string; lock?: string; update?: boolean; fetch?: Fetch; items?: string[] }

const sha256 = (text: string) => createHash("sha256").update(text).digest("hex");

/** The files of `items` (and what they depend on, from the same origin), keyed by the name they get in src/ersa-ui/. */
export async function download(registry: string, items: string[], doFetch: Fetch): Promise<Record<string, string>> {
  const origin = new URL(registry).origin;
  const files: Record<string, string> = {};
  const seen = new Set<string>();
  const queue = items.map((name) => `${registry}/${name}.json`);
  while (queue.length) {
    const url = queue.shift()!;
    if (seen.has(url)) continue;
    seen.add(url);
    if (new URL(url).origin !== origin) throw new Error(`${url} is not on ${origin}; the registry may only depend on itself`);
    const response = await doFetch(url);
    if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
    const item = (await response.json()) as Item;
    for (const file of item.files) files[basename(file.target ?? file.path)] = file.content;
    queue.push(...(item.registryDependencies ?? []));
  }
  return files;
}

export async function fetchUi(options: Options = {}) {
  const dir = options.dir ?? join(HERE, "src/ersa-ui");
  const lockPath = options.lock ?? join(HERE, "ersa-ui.lock.json");
  const files = await download(options.registry ?? process.env.ERSA_UI_REGISTRY ?? DEFAULT_REGISTRY, options.items ?? ["components"], options.fetch ?? (fetch as unknown as Fetch));
  const digests = Object.fromEntries(Object.entries(files).sort().map(([name, text]) => [name, sha256(text)]));
  if (options.update) {
    writeFileSync(lockPath, JSON.stringify(digests, null, 2) + "\n");
  } else {
    if (!existsSync(lockPath)) throw new Error("ersa-ui.lock.json is missing; run `bun run ui:update` once and review it");
    const locked = JSON.parse(readFileSync(lockPath, "utf8")) as Record<string, string>;
    const drift = [...new Set([...Object.keys(locked), ...Object.keys(digests)])].filter((name) => locked[name] !== digests[name]);
    if (drift.length) throw new Error(`the UI served by the registry differs from ersa-ui.lock.json (${drift.join(", ")}); review it and run \`bun run ui:update\``);
  }
  mkdirSync(dir, { recursive: true });
  for (const [name, text] of Object.entries(files)) writeFileSync(join(dir, name), text);
  return digests;
}

/** Copies the same files from a local ersa-web checkout (packages/ui/src), under the names the registry gives them. */
export function copyLocal(source: string, dir = join(HERE, "src/ersa-ui")) {
  mkdirSync(dir, { recursive: true });
  for (const [from, to] of [["index.tsx", "ersa.tsx"], ["shell.tsx", "shell.tsx"], ["docs.tsx", "docs.tsx"], ["icons.tsx", "icons.tsx"], ["tokens.css", "ersa-tokens.css"]]) copyFileSync(join(source, from), join(dir, to));
}

if (import.meta.main) {
  try {
    if (process.env.ERSA_UI_SOURCE) {
      copyLocal(resolve(process.env.ERSA_UI_SOURCE));
      console.log(`Copied the Ersa web UI from ${process.env.ERSA_UI_SOURCE} (not pinned)`);
    } else {
      const digests = await fetchUi({ update: process.argv.includes("--update") });
      console.log(`${process.argv.includes("--update") ? "Pinned" : "Fetched and checked"} ${Object.keys(digests).length} files of the Ersa web UI from ${DEFAULT_REGISTRY}`);
    }
  } catch (error) {
    console.error(`fetch-ui: ${(error as Error).message}`);
    process.exit(1);
  }
}
