import type { Theme } from "./theme";

let loading: Promise<typeof import("mermaid").default> | null = null;

/** Draws the diagrams of a page. Mermaid is loaded the first time a page has one; if it cannot be, the source stays readable. */
export async function drawDiagrams(root: HTMLElement, theme: Theme) {
  const nodes = [...root.querySelectorAll<HTMLElement>(".mermaid")];
  if (!nodes.length) return;
  for (const node of nodes) {
    if (node.dataset.source === undefined) node.dataset.source = node.textContent ?? "";
    node.removeAttribute("data-processed");
    node.textContent = node.dataset.source;
  }
  try {
    loading ??= import("mermaid").then((module) => module.default);
    const mermaid = await loading;
    mermaid.initialize({ startOnLoad: false, theme: theme === "dark" ? "dark" : "neutral", securityLevel: "strict", flowchart: { htmlLabels: true } });
    await mermaid.run({ nodes });
  } catch { /* the diagram source stays as text */ }
}
