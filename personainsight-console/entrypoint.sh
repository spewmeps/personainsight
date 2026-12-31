#!/bin/sh
set -eu

# Validate runtime settings without modifying the read-only Next.js bundle.
node <<'JS'
for (const key of ["API_INTERNAL_URL", "DASHBOARD_URL"]) {
  const value = process.env[key];
  if (!value && key === "DASHBOARD_URL") continue;
  const url = URL.parse(value);
  if (!url || !["http:", "https:"].includes(url.protocol) ||
      url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
    console.error(key + " must be an HTTP(S) origin, e.g. http://api.internal:8000");
    process.exit(1);
  }
}
JS
exec "$@"
