import { BrandSymbol, CommandPalette, CommandTrigger, Icon, IconButton, LogoTile, Sidebar, SidebarItem, type CommandGroup } from "@ersa/web-ui";
import { useEffect, useMemo, useRef, useState } from "react";
import docs from "./generated/docs.json";
import { drawDiagrams } from "./Mermaid";
import { parseRoute, routeHref } from "./route";
import { useTheme } from "./theme";

type Page = { id: string; title: string; category: string; headings: Array<{ id: string; text: string; level: number }>; summary: string; html: string };
type Category = { title: string; blurb: string; pages: Page[] };
const categories = docs.categories as Category[];
const pages = categories.flatMap((category) => category.pages);
const home = pages.find((page) => page.id === "README") ?? pages[0];

const Dot = () => <span className="dot" />;

export function App() {
  const [theme, setTheme] = useTheme();
  const [hash, setHash] = useState(window.location.hash);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const main = useRef<HTMLElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const first = useRef(true);

  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const route = parseRoute(hash, home.id);
  const page = pages.find((item) => item.id === route.id);
  const category = categories.find((item) => item.pages.some((entry) => entry.id === page?.id));
  const position = page && category ? category.pages.indexOf(page) : -1;

  // a new page starts at its top (or at the heading a link names); diagrams are drawn after the HTML is in place
  useEffect(() => {
    setMobileOpen(false);
    document.title = page ? `${page.title} · Ersa Compute Platform documentation` : "Not found · Ersa Compute Platform documentation";
    const target = route.anchor ? document.getElementById(route.anchor) : null;
    if (target) target.scrollIntoView({ block: "start" });
    else main.current?.scrollTo({ top: 0 });
    if (!first.current) main.current?.focus({ preventScroll: true });
    first.current = false;
  }, [route.id, route.anchor]);
  useEffect(() => { if (body.current) void drawDiagrams(body.current, theme); }, [route.id, theme]);

  const groups = useMemo<CommandGroup[]>(() => categories.map((entry) => ({
    heading: entry.title,
    items: entry.pages.map((item) => ({
      id: item.id, label: item.title, icon: <Dot />, hint: item.id,
      // the headings of a page and the start of its text are searched too
      keywords: `${item.headings.map((heading) => heading.text).join(" ")} ${item.summary}`,
      onSelect: () => { window.location.hash = routeHref(item.id); },
    })),
  })), []);

  return (
    <div className="app">
      <Sidebar brand={<><LogoTile><BrandSymbol /></LogoTile><span>Ersa Compute Platform</span></>} mobileOpen={mobileOpen} onMobileClose={() => setMobileOpen(false)} label="Documentation">
        {categories.filter((entry) => entry.pages.length).map((entry) => (
          <div key={entry.title} className="nav-group">
            <p className="nav-heading">{entry.title}</p>
            {entry.pages.map((item) => <SidebarItem key={item.id} href={routeHref(item.id)} icon={<Dot />} label={item.title} active={item.id === page?.id} />)}
          </div>
        ))}
      </Sidebar>
      <div className="content">
        <div className="topbar">
          <IconButton label="Open navigation" className="menu-button" onClick={() => setMobileOpen(true)}><Icon name="grid" size={18} /></IconButton>
          <CommandTrigger onClick={() => setPaletteOpen(true)} label="Search the documentation…" />
          <span className="spacer" />
          <IconButton label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"} onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
            <Icon name={theme === "dark" ? "sun" : "moon"} size={18} />
          </IconButton>
        </div>
        <main ref={main} tabIndex={-1} className="page" aria-label={page?.title ?? "Not found"}>
          {page ? (
            <article className="doc">
              <p className="crumb muted">{category?.title}{category?.blurb ? ` · ${category.blurb}` : ""}</p>
              <div ref={body} className="markdown" dangerouslySetInnerHTML={{ __html: page.html }} />
              <nav className="pager" aria-label="Neighbouring pages">
                {position > 0 && category ? <a href={routeHref(category.pages[position - 1].id)}>← {category.pages[position - 1].title}</a> : <span />}
                {category && position < category.pages.length - 1 ? <a href={routeHref(category.pages[position + 1].id)}>{category.pages[position + 1].title} →</a> : <span />}
              </nav>
              <p className="foot muted small">Generated from the Markdown under <code>docs/</code>. Edit that and build again; this page does not change on its own.</p>
            </article>
          ) : (
            <article className="doc">
              <h1>That page does not exist</h1>
              <p><a href={routeHref(home.id)}>Back to the overview</a> or search with <kbd>Ctrl K</kbd>.</p>
            </article>
          )}
        </main>
      </div>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} groups={groups} placeholder="Jump to a page or heading…" />
    </div>
  );
}
