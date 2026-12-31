export function getServerApiUrl() {
  return (process.env.API_INTERNAL_URL || "http://127.0.0.1:28888").replace(
    /\/$/,
    "",
  );
}

// Use pathname assignment so even a double slash cannot change the API host.
export function proxyTarget(pathname, search) {
  const prefix = "/mem0-api";
  if (pathname !== prefix && !pathname.startsWith(prefix + "/")) return null;
  const target = new URL(getServerApiUrl());
  target.pathname = pathname.slice(prefix.length) || "/";
  target.search = search;
  return target;
}
