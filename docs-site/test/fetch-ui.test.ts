import { afterAll, describe, expect, test } from "bun:test";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fetchUi } from "../scripts/fetch-ui";

const dirs: string[] = [];
const scratch = () => { const dir = mkdtempSync(join(tmpdir(), "fetch-ui-")); dirs.push(dir); return dir; };
afterAll(() => dirs.forEach((dir) => rmSync(dir, { recursive: true, force: true })));

const REGISTRY = "https://ui.example/r";
function registry(overrides: Record<string, unknown> = {}) {
  const items: Record<string, unknown> = {
    [`${REGISTRY}/components.json`]: { name: "components", registryDependencies: [`${REGISTRY}/tokens.json`], files: [{ path: "packages/ui/src/index.tsx", target: "components/ui/ersa.tsx", content: "export const A = 1;" }] },
    [`${REGISTRY}/tokens.json`]: { name: "tokens", files: [{ path: "packages/ui/src/tokens.css", target: "styles/ersa-tokens.css", content: ":root{}" }] },
    ...overrides,
  };
  return async (url: string) => (url in items ? { ok: true, status: 200, json: async () => items[url] } : { ok: false, status: 404, json: async () => ({}) });
}

describe("fetching the Ersa web UI", () => {
  test("files and their dependencies are written under the names the registry gives, and pinned with --update", async () => {
    const dir = scratch(), lock = join(scratch(), "lock.json");
    const digests = await fetchUi({ registry: REGISTRY, dir, lock, update: true, fetch: registry() });
    expect(Object.keys(digests).sort()).toEqual(["ersa-tokens.css", "ersa.tsx"]);
    expect(readFileSync(join(dir, "ersa.tsx"), "utf8")).toBe("export const A = 1;");
    expect(JSON.parse(readFileSync(lock, "utf8"))).toEqual(digests);
  });

  test("a build checks the files against the lock and refuses a registry that changed", async () => {
    const lock = join(scratch(), "lock.json");
    await fetchUi({ registry: REGISTRY, dir: scratch(), lock, update: true, fetch: registry() });
    await fetchUi({ registry: REGISTRY, dir: scratch(), lock, fetch: registry() });   // unchanged: fine
    const changed = registry({ [`${REGISTRY}/tokens.json`]: { name: "tokens", files: [{ path: "x", target: "styles/ersa-tokens.css", content: ":root{evil:1}" }] } });
    await expect(fetchUi({ registry: REGISTRY, dir: scratch(), lock, fetch: changed })).rejects.toThrow("ersa-tokens.css");
  });

  test("without a lock file it stops and says how to make one", async () => {
    await expect(fetchUi({ registry: REGISTRY, dir: scratch(), lock: join(scratch(), "none.json"), fetch: registry() })).rejects.toThrow("ui:update");
  });

  test("a registry may not send the build to another host", async () => {
    const lock = join(scratch(), "lock.json");
    writeFileSync(lock, "{}");
    const elsewhere = registry({ [`${REGISTRY}/components.json`]: { name: "components", registryDependencies: ["https://evil.example/r/x.json"], files: [] } });
    await expect(fetchUi({ registry: REGISTRY, dir: scratch(), lock, fetch: elsewhere })).rejects.toThrow("may only depend on itself");
  });

  test("an unreachable registry is an error, not an empty UI", async () => {
    await expect(fetchUi({ registry: REGISTRY, dir: scratch(), lock: join(scratch(), "l.json"), fetch: registry({}), items: ["missing"] })).rejects.toThrow("HTTP 404");
  });
});
