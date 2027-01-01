const DEFAULT_APP_HOST = "costco-cat.apps.grok.bot";

export function appDomain(request: Request): string {
  const configured = process.env.APP_DOMAIN?.trim();
  if (configured) return configured.toLowerCase();

  const origin = request.headers.get("origin");
  if (origin) {
    try {
      const url = new URL(origin);
      if (url.protocol === "https:" && url.hostname === DEFAULT_APP_HOST) return url.hostname;
      if (process.env.NODE_ENV !== "production" && (url.hostname === "localhost" || url.hostname === "127.0.0.1")) {
        return url.host;
      }
    } catch {
      // Fall through to the known app host.
    }
  }

  if (process.env.NODE_ENV !== "production") return "localhost";
  return DEFAULT_APP_HOST;
}
