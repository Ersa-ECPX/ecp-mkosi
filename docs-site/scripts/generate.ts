// Reads the project's Markdown (docs/ and foundation/README.md, grouped by docs/wiki.json) and writes what the site shows:
// src/generated/docs.json (pages as HTML, with their headings) and public/images/ (the pictures the pages use).
// Everything the site says is generated from the Markdown, so edit the Markdown and run this again (`bun run build` does).
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { basename, dirname, join, normalize, resolve } from "node:path";
import { Marked, Renderer } from "marked";

export const ROOT = resolve(import.meta.dirname, "../..");
const OUT = resolve(import.meta.dirname, "../src/generated");
const IMAGES = resolve(import.meta.dirname, "../public/images");

export interface Entry { path: string; label?: string }
export interface Category { title: string; section?: string; blurb: string; pages: Entry[] }
export interface Heading { id: string; text: string; level: number }
export interface Page { id: string; title: string; category: string; headings: Heading[]; summary: string; html: string }
export interface Output { categories: Array<{ title: string; section: string; blurb: string; pages: Page[] }> }

export const pageId = (path: string) => path.replace(/^docs\//, "").replace(/\.md$/, "");
const escapeHtml = (text: string) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** GitHub's heading anchors, which the Markdown links use: lowercase, punctuation dropped, spaces to hyphens. */
export function slug(text: string) {
  return text.toLowerCase().replace(/<[^>]+>/g, "").replace(/[^\p{L}\p{N}\s-]/gu, "").trim().replace(/\s/g, "-");
}

/** The categories of docs/wiki.json, "Device ports" filled from docs/ports, and an "Other" group for documents it does not list. */
export function categories(root = ROOT): Category[] {
  const config = JSON.parse(readFileSync(join(root, "docs/wiki.json"), "utf8")).categories as Array<{ title: string; section?: string; blurb: string; pages: Array<string | Entry> }>;
  const result: Category[] = config.map((category) => ({ ...category, pages: category.pages.map((entry) => (typeof entry === "string" ? { path: entry } : entry)) }));
  const ports = result.find((category) => category.title === "Device ports");
  if (ports && existsSync(join(root, "docs/ports"))) {
    ports.pages.push(...readdirSync(join(root, "docs/ports")).filter((name) => name.endsWith(".md")).sort().map((name) => ({ path: `docs/ports/${name}` })));
  }
  const listed = new Set(result.flatMap((category) => category.pages.map((entry) => entry.path)));
  const other: Entry[] = [];
  for (const dir of ["docs", "docs/features"]) {
    if (!existsSync(join(root, dir))) continue;
    for (const name of readdirSync(join(root, dir)).sort()) if (name.endsWith(".md") && !listed.has(`${dir}/${name}`)) other.push({ path: `${dir}/${name}` });
  }
  if (other.length) result.push({ title: "Other", section: "Devices", blurb: "Documents not yet placed in a category.", pages: other });
  const missing = result.flatMap((category) => category.pages).filter((entry) => !existsSync(join(root, entry.path)));
  if (missing.length) {
    throw new Error(`docs/wiki.json lists ${missing.map((entry) => entry.path).join(", ")}, which ${missing.length > 1 ? "do" : "does"} not exist` +
      (missing.some((entry) => entry.path.startsWith("foundation/")) ? " (run scripts/charon dependencies to check out foundation/)" : ""));
  }
  return result;
}

export interface BuildOptions { root?: string; images?: string | null }

/** Renders every page. `images` is where the pictures the pages use are copied (null: nothing is copied). */
export function build(options: BuildOptions = {}): Output {
  const root = options.root ?? ROOT;
  const imagesDir = options.images === undefined ? IMAGES : options.images;
  const groups = categories(root);
  const byPath = new Map<string, string>();
  for (const category of groups) for (const entry of category.pages) byPath.set(normalize(join(root, entry.path)), pageId(entry.path));
  const copied = new Map<string, string>();

  const out: Output = { categories: [] };
  for (const category of groups) {
    const pages: Page[] = [];
    for (const entry of category.pages) {
      const id = pageId(entry.path);
      const source = readFileSync(join(root, entry.path), "utf8").replace(/\r\n/g, "\n");
      const here = dirname(entry.path);
      const headings: Heading[] = [];
      const seen = new Map<string, number>();
      let firstTitle = "";

      const target = (href: string) => normalize(join(root, here, href.split("#")[0]));
      const renderer = {
        heading(this: Renderer, token: { tokens: never[]; depth: number; text: string }) {
          const base = slug(token.text) || "section";
          const count = seen.get(base) ?? 0;
          seen.set(base, count + 1);
          const anchor = count ? `${base}-${count}` : base;
          if (token.depth === 1 && !firstTitle) firstTitle = token.text;
          else if (token.depth <= 3) headings.push({ id: anchor, text: token.text.replace(/[`*_]/g, ""), level: token.depth });
          return `<h${token.depth} id="${anchor}">${this.parser.parseInline(token.tokens)}</h${token.depth}>\n`;
        },
        link(this: Renderer, token: { href: string; title?: string | null; tokens: never[] }) {
          const inner = this.parser.parseInline(token.tokens);
          const href = token.href;
          if (/^[a-z][a-z0-9+.-]*:/i.test(href)) return `<a href="${escapeHtml(href)}" target="_blank" rel="noreferrer noopener">${inner}</a>`;
          const anchor = href.includes("#") ? href.slice(href.indexOf("#") + 1) : "";
          if (href.startsWith("#")) return `<a href="#/${id}${anchor ? `:${escapeHtml(anchor)}` : ""}">${inner}</a>`;
          const page = byPath.get(target(href));
          // a link to anything that is not a page of the site (a source file, say) is shown as plain text, so nothing dangles
          if (!page) return `<span class="unlinked" title="${escapeHtml(href)} is not part of the site">${inner}</span>`;
          return `<a href="#/${page}${anchor ? `:${escapeHtml(anchor)}` : ""}">${inner}</a>`;
        },
        image(token: { href: string; text: string; title?: string | null }) {
          const file = target(token.href);
          if (!existsSync(file)) return escapeHtml(token.text);
          let name = copied.get(file);
          if (!name) {
            name = basename(file);
            copied.set(file, name);
            if (imagesDir) { mkdirSync(imagesDir, { recursive: true }); copyFileSync(file, join(imagesDir, name)); }
          }
          return `<img src="images/${escapeHtml(name)}" alt="${escapeHtml(token.text)}" loading="lazy">`;
        },
        code(token: { text: string; lang?: string }) {
          if (token.lang === "mermaid") return `<figure class="diagram"><div class="mermaid">${escapeHtml(token.text)}</div></figure>\n`;
          return `<pre tabindex="0"><code${token.lang ? ` class="language-${escapeHtml(token.lang)}"` : ""}>${escapeHtml(token.text)}</code></pre>\n`;
        },
        table(this: Renderer, token: never) {
          return `<div class="table-scroll">${Renderer.prototype.table.call(this, token)}</div>`;
        },
        // the documents hold no HTML of their own: whatever looks like it is shown, not run
        html(token: { text: string }) { return escapeHtml(token.text); },
      };
      const html = new Marked({ gfm: true, renderer: renderer as never }).parse(source) as string;
      const summary = source.replace(/```[\s\S]*?```/g, " ").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/[`*#|>_-]/g, " ").replace(/\s+/g, " ").trim().slice(0, 400);
      pages.push({ id, title: entry.label ?? (firstTitle.replace(/[`*_]/g, "") || id), category: category.title, headings, summary, html });
    }
    out.categories.push({ title: category.title, section: category.section ?? "Reference", blurb: category.blurb, pages });
  }
  return out;
}

if (import.meta.main) {
  // the device pages under docs/ports are generated from the device manifests
  const ports = Bun.spawnSync(["scripts/charon", "wiki"], { cwd: ROOT, stdout: "pipe", stderr: "pipe" });
  if (ports.exitCode !== 0) console.warn(`note: scripts/charon wiki failed, so docs/ports may be out of date:\n${new TextDecoder().decode(ports.stderr).trim()}`);
  rmSync(IMAGES, { recursive: true, force: true });
  const output = build();
  mkdirSync(OUT, { recursive: true });
  writeFileSync(join(OUT, "docs.json"), JSON.stringify(output) + "\n");
  const count = output.categories.reduce((sum, category) => sum + category.pages.length, 0);
  console.log(`Generated ${count} pages in ${output.categories.length} categories`);
}
