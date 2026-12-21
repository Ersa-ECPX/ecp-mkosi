import { BrandSymbol, Breadcrumb, Card, CardGrid, CommandPalette, CommandTrigger, DocsHeader, DocsLayout, DocsNav, DocsOutline, Hero, Icon, IconButton, Pager, Prose, sectionNames, type CommandGroup, type DocsGroup, type DocsHeading, type DocsSection, type IconName } from "@ersa/web-ui";
import { useEffect, useMemo, useRef, useState } from "react";
import docs from "./generated/docs.json";
import { drawDiagrams } from "./Mermaid";
import { parseRoute, routeHref } from "./route";
import { useTheme } from "./theme";

type Page = { id: string; title: string; category: string; headings: DocsHeading[]; summary: string; html: string };
type Category = { title: string; section: string; blurb: string; pages: Page[] };
const categories = (docs.categories as Category[]).filter((entry) => entry.pages.length);
const pages = categories.flatMap((category) => category.pages);
const home = pages.find((page) => page.id === "README") ?? pages[0];
const sections = sectionNames(categories);
const firstPageOf = (section: string) => (section === categories[0].section ? home : categories.find((category) => category.section === section)!.pages[0]);
const tabs: DocsSection[] = sections.map((name) => ({ name, href: routeHref(firstPageOf(name).id) }));
const REPOSITORY = "https://github.com/Ersa-ECPX/ecp-mkosi";

const ICONS: Record<string, IconName> = {
  "Start": "home", "Platform guide": "book", "Device ports": "phone", "Reference": "file", "Architecture": "layers", "Foundation": "terminal",
  "App support": "box", "Installer": "download", "Desktop and branding": "palette", "Build and test": "wrench", "Developer guide": "code",
};
const iconFor = (title: string): IconName => ICONS[title] ?? "file";

export function App() {
  const [theme, setTheme] = useTheme();
  const [hash, setHash] = useState(window.location.hash);
  const [navOpen, setNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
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

  // a new page starts at its top (or at the heading a link names); diagrams are drawn after the HTML is in place
  useEffect(() => {
    setNavOpen(false);
    document.title = page ? `${page.title} · Ersa Compute Platform documentation` : "Not found · Ersa Compute Platform documentation";
    const target = route.anchor ? document.getElementById(route.anchor) : null;
    if (target) target.scrollIntoView({ block: "start" });
    else window.scrollTo({ top: 0 });
  }, [route.id, route.anchor]);
  useEffect(() => { if (body.current) void drawDiagrams(body.current, theme); }, [route.id, theme]);

  const palette = useMemo<CommandGroup[]>(() => categories.map((entry) => ({
    heading: entry.title,
    items: entry.pages.map((item) => ({
      id: item.id, label: item.title, icon: <Icon name={iconFor(entry.title)} />, hint: entry.title,
      // the headings of a page and the start of its text are searched too
      keywords: `${item.headings.map((heading) => heading.text).join(" ")} ${item.summary}`,
      onSelect: () => { window.location.hash = routeHref(item.id); },
    })),
  })), []);

  const groups: DocsGroup[] = categories.filter((entry) => entry.section === section).map((entry) => ({
    id: entry.title, title: entry.title, icon: <Icon name={iconFor(entry.title)} />,
    items: entry.pages.map((item) => ({ id: item.id, label: item.title, href: routeHref(item.id) })),
  }));
  const link = (target?: Page) => (target ? { title: target.title, href: routeHref(target.id) } : undefined);

  const header = (
    <DocsHeader brand={<><BrandSymbol />Ersa Compute Platform</>} brandHref={routeHref(home.id)} product="Documentation" sections={tabs} activeSection={section}
      onMenu={() => setNavOpen(true)}
      search={<CommandTrigger onClick={() => setPaletteOpen(true)} label="Search" />}
      actions={<>
        <IconButton label="Source on GitHub" variant="ghost" onClick={() => window.open(REPOSITORY, "_blank", "noopener")}><Icon name="github" size={18} /></IconButton>
        <IconButton label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"} onClick={() => setTheme(theme === "dark" ? "light" : "dark")}><Icon name={theme === "dark" ? "sun" : "moon"} size={18} /></IconButton>
      </>} />
  );

  return (
    <>
      <DocsLayout header={header}
        nav={isHome ? undefined : <DocsNav title={section} groups={groups} activeId={page?.id} sections={tabs} activeSection={section} onClose={() => setNavOpen(false)} />}
        navOpen={navOpen} onNavClose={() => setNavOpen(false)}
        outline={!isHome && page ? <DocsOutline headings={page.headings} hrefFor={(id) => routeHref(page.id, id)} pageKey={page.id} /> : undefined}>
        {page ? (
          <article>
            {isHome ? (
              <Hero eyebrow="Ersa Compute Platform" title="Build, sign, ship and update the operating system."
                lead="An immutable, A/B-updated Linux platform on openSUSE Tumbleweed, with one tool to build it and one service to manage it.">
                <CardGrid>
                  {sections.filter((name) => name !== sections[0]).map((name) => (
                    <Card key={name} href={routeHref(firstPageOf(name).id)} icon={<Icon name={iconFor(categories.find((entry) => entry.section === name)!.title)} />} title={name}>
                      {categories.filter((entry) => entry.section === name).map((entry) => entry.title).join(" · ")}
                    </Card>
                  ))}
                </CardGrid>
              </Hero>
            ) : <Breadcrumb items={[{ label: section, href: routeHref(firstPageOf(section).id) }, { label: category?.title ?? "" }]} />}
            <Prose html={page.html} innerRef={body} />
            {!isHome && <Pager previous={link(category?.pages[position - 1])} next={link(category?.pages[position + 1])} />}
            <p className="foot">Generated from the Markdown under <code>docs/</code>. Edit that and build again; this page does not change on its own. <a href={`${REPOSITORY}/tree/main/docs`}>Source on GitHub</a>.</p>
          </article>
        ) : (
          <article>
            <h1>That page does not exist</h1>
            <p><a href={routeHref(home.id)}>Back to the overview</a> or search with <kbd>Ctrl K</kbd>.</p>
          </article>
        )}
      </DocsLayout>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} groups={palette} placeholder="Jump to a page or heading…" />
    </>
  );
}
