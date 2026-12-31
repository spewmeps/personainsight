import { NextRequest, NextResponse } from "next/server";
import { AUTH_ENDPOINTS } from "@/utils/api-endpoints";
import { getServerApiUrl, proxyTarget } from "@/lib/server-api-url.mjs";

const PUBLIC_PATHS = [
  "/_next",
  "/api/auth",
  "/api/health",
  "/fonts",
  "/favicon",
];

export async function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  const target = proxyTarget(pathname, request.nextUrl.search);
  if (target) return NextResponse.rewrite(target);

  if (PUBLIC_PATHS.some((p) => pathname.startsWith(p))) {
    return NextResponse.next();
  }

  const hasRefreshToken = request.cookies.has("mem0_refresh_token");

  if (pathname === "/" || pathname === "/login" || pathname === "/setup") {
    try {
      const res = await fetch(
        `${getServerApiUrl()}${AUTH_ENDPOINTS.SETUP_STATUS}`,
      );
      if (res.ok) {
        const { needsSetup } = await res.json();

        if (needsSetup && pathname !== "/setup") {
          return NextResponse.redirect(new URL("/setup", request.url));
        }
        if (!needsSetup && pathname === "/setup") {
          return NextResponse.redirect(new URL("/login", request.url));
        }
      }
    } catch {
      // API unreachable — fall through to default behavior
    }
  }

  if (pathname === "/login" || pathname === "/setup") {
    return NextResponse.next();
  }

  if (pathname === "/") {
    return NextResponse.redirect(
      new URL(hasRefreshToken ? "/dashboard/overview" : "/login", request.url),
    );
  }

  if (pathname === "/dashboard" || pathname === "/dashboard/") {
    return NextResponse.redirect(new URL("/dashboard/overview", request.url));
  }

  if (!hasRefreshToken) {
    const loginUrl = new URL("/login", request.url);
    const query = request.nextUrl.searchParams;
    const allowed = new URLSearchParams();
    if (
      [
        "/dashboard/archive",
        "/dashboard/insights",
        "/dashboard/notes",
      ].includes(pathname)
    ) {
      for (const key of ["uid", "user", "analysis", "section"]) {
        const value = query.get(key);
        if (value) allowed.set(key, value);
      }
    }
    const target = pathname + (allowed.size ? "?" + allowed : "");
    loginUrl.searchParams.set("next", target);
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|fonts|images|icons).*)"],
};
