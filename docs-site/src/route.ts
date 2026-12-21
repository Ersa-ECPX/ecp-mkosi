// Pages are addressed in the URL fragment, #/<page id>[:<heading>], so the site works from a file:// URL and on any static host.
export interface Route { id: string; anchor: string }

export function parseRoute(hash: string, fallback: string): Route {
  const text = decodeURIComponent(hash.replace(/^#\/?/, ""));
  const [id, anchor = ""] = text.split(":");
  return { id: id || fallback, anchor };
}

export const routeHref = (id: string, anchor = "") => `#/${id}${anchor ? `:${anchor}` : ""}`;
