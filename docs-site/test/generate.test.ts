import { afterAll, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { build, categories, pageId, slug } from "../scripts/generate";

const roots: string[] = [];
function project(files: Record<string, string>) {
  const root = mkdtempSync(join(tmpdir(), "docs-site-"));
  roots.push(root);
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(join(root, path, ".."), { recursive: true });
    writeFileSync(join(root, path), text);
  }
  return root;
}
afterAll(() => roots.forEach((root) => rmSync(root, { recursive: true, force: true })));

const WIKI = JSON.stringify({ categories: [
  { title: "Start", blurb: "Begin here.", pages: [{ path: "docs/README.md", label: "Overview" }, "docs/guide/one.md"] },
  { title: "Device ports", blurb: "Devices.", pages: [] },
] });

describe("the documentation generator", () => {
  test("page ids, heading anchors and the grouping from wiki.json", () => {
    expect(pageId("docs/guide/one.md")).toBe("guide/one");
    expect(pageId("foundation/README.md")).toBe("foundation/README");
    expect(slug("What `happens` (and why)?")).toBe("what-happens-and-why");
    const root = project({
      "docs/wiki.json": WIKI, "docs/README.md": "# Hello\n", "docs/guide/one.md": "# One\n", "docs/ports/pc.md": "# PC\n", "docs/loose.md": "# Loose\n",
    });
    expect(categories(root).map((category) => [category.title, category.pages.map((entry) => entry.path)])).toEqual([
      ["Start", ["docs/README.md", "docs/guide/one.md"]], ["Device ports", ["docs/ports/pc.md"]], ["Other", ["docs/loose.md"]],
    ]);
  });

  test("links between pages become routes, anchors are kept, and a link out of the site is shown as text", () => {
    const root = project({
      "docs/wiki.json": WIKI, "docs/README.md": "# Hello\n\nSee [the guide](guide/one.md#second-part), [source](../charon/x.py), [web](https://ersa.dev) and [here](#top).\n",
      "docs/guide/one.md": "# One\n\n## Second part\n\n## Second part\n\nBack to [start](../README.md).\n",
    });
    const [start] = build({ root, images: null }).categories;
    expect(start.pages[0].html).toContain('<a href="#/guide/one:second-part">the guide</a>');
    expect(start.pages[0].html).toContain('<span class="unlinked"');
    expect(start.pages[0].html).toContain('href="https://ersa.dev" target="_blank" rel="noreferrer noopener"');
    expect(start.pages[0].html).toContain('<a href="#/README:top">here</a>');
    expect(start.pages[0].title).toBe("Overview");
    expect(start.pages[1].title).toBe("One");
    expect(start.pages[1].headings.map((heading) => heading.id)).toEqual(["second-part", "second-part-1"]);
    expect(start.pages[1].html).toContain('<a href="#/README">start</a>');
  });

  test("tables are wrapped, mermaid and code are kept as text, and raw HTML is shown, not run", () => {
    const root = project({
      "docs/wiki.json": WIKI,
      "docs/README.md": "# Hello\n\n| a | b |\n| --- | --- |\n| `x|y` | 2 |\n\n```mermaid\nflowchart LR\n  A[<b>x</b>] --> B\n```\n\n```sh\necho \"<hi>\"\n```\n\n<script>alert(1)</script>\n",
      "docs/guide/one.md": "# One\n",
    });
    const html = build({ root, images: null }).categories[0].pages[0].html;
    expect(html).toContain('<div class="table-scroll"><table>');
    expect(html).toContain('<div class="mermaid">flowchart LR');
    expect(html).toContain("A[&lt;b&gt;x&lt;/b&gt;]");
    expect(html).toContain('<code class="language-sh">echo &quot;&lt;hi&gt;&quot;');
    expect(html).not.toContain("<script>");
    expect(html).toContain("&lt;script&gt;");
  });

  test("pictures are found next to the page, and a missing one falls back to its description", () => {
    const root = project({
      "docs/wiki.json": WIKI, "docs/images/shot.webp": "not really an image", "docs/guide/one.md": "# One\n\n![a shot](../images/shot.webp) ![gone](../images/gone.webp)\n", "docs/README.md": "# Hello\n",
    });
    const html = build({ root, images: null }).categories[0].pages[1].html;
    expect(html).toContain('<img src="images/shot.webp" alt="a shot" loading="lazy">');
    expect(html).toContain("gone");
    expect(html).not.toContain("gone.webp");
  });

  test("a page that wiki.json lists but that is missing is an error, not a silent gap", () => {
    const root = project({ "docs/wiki.json": WIKI, "docs/README.md": "# Hello\n" });
    expect(() => build({ root, images: null })).toThrow("docs/guide/one.md");
  });
});
