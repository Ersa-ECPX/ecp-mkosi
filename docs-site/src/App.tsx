import { BrandSymbol, CommandPalette, CommandTrigger, IconButton, type CommandGroup } from "@ersa/web-ui";
import { useEffect, useMemo, useRef, useState } from "react";
import docs from "./generated/docs.json";
import { Glyph, categoryIcon } from "./icons";
import { drawDiagrams } from "./Mermaid";
import { parseRoute, routeHref } from "./route";
import { useTheme } from "./theme";

type Heading = { id: string; text: string; level: number };
type Page = { id: string; title: string; category: string; headings: Heading[]; summary: string; html: string };
type Category = { title: string; section: string; blurb: string; pages: Page[] };
const categories = (docs.categories as Category[]).filter((entry) => entry.pages.length);
const pages = categories.flatMap((category) => category.pages);
const home = pages.find((page) => page.id === "README") ?? pages[0];
const sections = [...new Set(categories.map((category) => category.section))];
const firstPageOf = (section: string) => (section === categories[0].section ? home : categories.find((category) => category.section === section)!.pages[0]);
const REPOSITORY = "https://github.com/Ersa-ECPX/ecp-mkosi";

/** The id of the heading nearest above the top of the viewport, so the "On this page" list can mark where the reader is. */
function useScrollSpy(ids: string[], key: string) {
  const [active, setActive] = useState("");
  useEffect(() => {
    setActive(ids[0] ?? "");
    const elements = ids.map((id) => document.getElementById(id)).filter((element): element is HTMLElement => !!element);
    if (!elements.length) return;
    const update = () => {
      let current = elements[0].id;
      for (const element of elements) if (element.getBoundingClientRect().top <= 96) current = element.id;
      setActive(current);
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, [key]);
  return active;
}

export function App() {
  const [theme, setTheme] = useTheme();
  const [hash, setHash] = useState(window.location.hash);
  const [navOpen, setNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [closed, setClosed] = useState<Record<string, boolean>>({});     // category groups the reader collapsed (by title)
  const body = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const route = parseRoute(hash, home.id);
  const page = pages.find((item) => item.id === route.id);
  const category = categories.find((item) => item.pages.some((entry) => entry.id === page?.id));
  const section = category?.section ?? sections[0];
  const isHome = page?.id === home.id;
  const position = page && category ? category.pages.indexOf(page) : -1;
  const outline = (page?.headings ?? []).filter((heading) => heading.level >= 2 && heading.level <= 3);
  const active = useScrollSpy(outline.map((heading) => heading.id), route.id);

  // a new page starts at its top (or at the heading a link names); diagrams are drawn after the HTML is in place
  useEffect(() => {
    setNavOpen(false);
    document.title = page ? `${page.title} · Ersa Compute Platform documentation` : "Not found · Ersa Compute Platform documentation";
    const target = route.anchor ? document.getElementById(route.anchor) : null;
    if (target) target.scrollIntoView({ block: "start" });
    else window.scrollTo({ top: 0 });
  }, [route.id, route.anchor]);
  useEffect(() => { if (body.current) void drawDiagrams(body.current, theme); }, [route.id, theme]);

  const groups = useMemo<CommandGroup[]>(() => categories.map((entry) => ({
    heading: entry.title,
    items: entry.pages.map((item) => ({
      id: item.id, label: item.title, icon: <Glyph name={categoryIcon(entry.title)} />, hint: entry.title,
      // the headings of a page and the start of its text are searched too
      keywords: `${item.headings.map((heading) => heading.text).join(" ")} ${item.summary}`,
      onSelect: () => { window.location.hash = routeHref(item.id); },
    })),
  })), []);

  const sectionCategories = categories.filter((entry) => entry.section === section);

  return (
    <div className="app">
      <header className="site-header">
        <IconButton label="Open navigation" className="menu-button" onClick={() => setNavOpen(true)}><Glyph name="menu" /></IconButton>
        <a className="brand" href={routeHref(home.id)}>
          <BrandSymbol className="brand-symbol" />
          <span className="brand-name">Ersa Compute Platform</span>
          <span className="brand-product">Documentation</span>
        </a>
        <nav className="tabs" aria-label="Sections">
          {sections.map((name) => <a key={name} href={routeHref(firstPageOf(name).id)} aria-current={name === section ? "page" : undefined}>{name}</a>)}
        </nav>
        <span className="spacer" />
        <CommandTrigger onClick={() => setPaletteOpen(true)} label="Search" />
        <a className="header-link" href={REPOSITORY} aria-label="Source on GitHub"><Glyph name="github" /></a>
        <IconButton label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"} onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
          <Glyph name={theme === "dark" ? "sun" : "moon"} />
        </IconButton>
      </header>

      <div className={`layout${isHome ? " layout-home" : ""}`}>
        {!isHome && <>
          {navOpen && <button type="button" className="scrim" aria-label="Close navigation" tabIndex={-1} onClick={() => setNavOpen(false)} />}
          <aside className="side" data-open={navOpen || undefined}>
            <div className="side-head"><strong>{section}</strong><IconButton label="Close navigation" variant="ghost" className="menu-button" onClick={() => setNavOpen(false)}><Glyph name="close" /></IconButton></div>
            <nav className="side-tabs" aria-label="Sections">
              {sections.map((name) => <a key={name} href={routeHref(firstPageOf(name).id)} aria-current={name === section ? "page" : undefined}>{name}</a>)}
            </nav>
            <nav aria-label={section}>
              {sectionCategories.map((entry) => {
                const holdsPage = entry.pages.some((item) => item.id === page?.id);
                const open = holdsPage || !closed[entry.title];
                return (
                  <div key={entry.title} className="group">
                    <button type="button" className="group-head" aria-expanded={open} onClick={() => setClosed({ ...closed, [entry.title]: open })}>
                      <Glyph name={categoryIcon(entry.title)} size={17} />
                      <span>{entry.title}</span>
                      <Glyph name="right" size={15} className="chevron" />
                    </button>
                    {open && <ul>{entry.pages.map((item) => (
                      <li key={item.id}><a href={routeHref(item.id)} aria-current={item.id === page?.id ? "page" : undefined}>{item.title}</a></li>
                    ))}</ul>}
                  </div>
                );
              })}
            </nav>
          </aside>
        </>}

        <main className="page" aria-label={page?.title ?? "Not found"}>
          {page ? (
            <article className="doc">
              {isHome ? (
                <section className="hero">
                  <p className="eyebrow">Ersa Compute Platform</p>
                  <h2>Build, sign, ship and update the operating system.</h2>
                  <p className="lead">An immutable, A/B-updated Linux platform on openSUSE Tumbleweed, with one tool to build it and one service to manage it.</p>
                  <div className="cards">
                    {sections.filter((name) => name !== sections[0]).map((name) => (
                      <a key={name} className="card" href={routeHref(firstPageOf(name).id)}>
                        <Glyph name={categoryIcon(categories.find((entry) => entry.section === name)!.title)} size={22} />
                        <h3>{name}</h3>
                        <p>{categories.filter((entry) => entry.section === name).map((entry) => entry.title).join(" · ")}</p>
                        <Glyph name="arrow" size={16} className="card-go" />
                      </a>
                    ))}
                  </div>
                </section>
              ) : <p className="crumb"><a href={routeHref(firstPageOf(section).id)}>{section}</a><Glyph name="right" size={13} />{category?.title}</p>}
              <div ref={body} className="markdown" dangerouslySetInnerHTML={{ __html: page.html }} />
              {!isHome && <nav className="pager" aria-label="Neighbouring pages">
                {position > 0 && category ? <a href={routeHref(category.pages[position - 1].id)}><small>Previous</small>{category.pages[position - 1].title}</a> : <span />}
                {category && position < category.pages.length - 1 ? <a className="next" href={routeHref(category.pages[position + 1].id)}><small>Next</small>{category.pages[position + 1].title}</a> : <span />}
              </nav>}
              <p className="foot">Generated from the Markdown under <code>docs/</code>. Edit that and build again; this page does not change on its own. <a href={`${REPOSITORY}/tree/main/docs`}>Source on GitHub</a>.</p>
            </article>
          ) : (
            <article className="doc">
              <h1>That page does not exist</h1>
              <p><a href={routeHref(home.id)}>Back to the overview</a> or search with <kbd>Ctrl K</kbd>.</p>
            </article>
          )}
        </main>

        {!isHome && outline.length > 1 && (
          <aside className="toc" aria-label="On this page">
            <p>On this page</p>
            <ul>{outline.map((heading) => (
              <li key={heading.id} className={heading.level === 3 ? "sub" : undefined}>
                <a href={routeHref(route.id, heading.id)} aria-current={heading.id === active ? "location" : undefined}>{heading.text}</a>
              </li>
            ))}</ul>
          </aside>
        )}
      </div>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} groups={groups} placeholder="Jump to a page or heading…" />
    </div>
  );
}
