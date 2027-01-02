/**
 * Next.js middleware — refreshes Supabase session cookies on each request.
 *
 * Without this, the session cookie expires on the server even when the user
 * is still active on the client. Supabase docs recommend this exact pattern:
 * https://supabase.com/docs/guides/auth/server-side/nextjs
 */

import { createServerClient, type CookieOptions } from '@supabase/ssr';
import { NextResponse, type NextRequest } from 'next/server';

type CookieSetItem = { name: string; value: string; options: CookieOptions };

/**
 * Dashboard routes anyone may open.
 *
 * The viewer and isolated-tree Run v2 are public demo surfaces. Sending a
 * visitor to sign-up first defeats the launcher handoff flow. Analysis remains
 * guarded by API demo-token/feature gates and its per-client rate limit; these
 * pages do not expose account data.
 *
 * Exact matches only. `startsWith` here would open nested routes too, including
 * pages that do not exist yet.
 */
export const PUBLIC_DASHBOARD_ROUTES: ReadonlySet<string> = new Set([
  '/dashboard/viewer',
  '/dashboard/run-v2',
]);

export function isPublicDashboardRoute(pathname: string): boolean {
  return PUBLIC_DASHBOARD_ROUTES.has(pathname.replace(/\/+$/, '') || '/');
}

/** A dashboard route that requires a session. One definition, two call sites. */
export function isProtectedDashboardRoute(pathname: string): boolean {
  return pathname.startsWith('/dashboard') && !isPublicDashboardRoute(pathname);
}

export async function middleware(request: NextRequest) {
  const pathname = request.nextUrl.pathname;
  if (pathname === '/demo' || pathname.startsWith('/demo/')) {
    return NextResponse.next({ request });
  }

  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  // No Supabase env means no way to tell who is asking.
  //
  // Locally that is normal — `npm run dev` renders public pages without
  // secrets — so keep serving. In production it is a misconfiguration, and
  // "degrade gracefully" used to mean every /dashboard/* route answered without
  // authentication, silently, to everyone. A dashboard that opens for anyone
  // because a variable is missing is not a graceful degradation; it is the
  // failure the middleware exists to prevent, arriving quietly.
  //
  // So: public pages still render, and protected ones behave exactly as they do
  // for a signed-out visitor. Nobody is locked out who was not already; nobody
  // gets in who should not.
  if (!supabaseUrl || !supabaseAnonKey) {
    if (process.env.NODE_ENV === 'production' && isProtectedDashboardRoute(pathname)) {
      const redirectUrl = request.nextUrl.clone();
      redirectUrl.pathname = '/login';
      redirectUrl.searchParams.set('redirect', pathname);
      return NextResponse.redirect(redirectUrl);
    }
    return NextResponse.next({ request });
  }

  let response = NextResponse.next({
    request,
  });

  const supabase = createServerClient(
    supabaseUrl,
    supabaseAnonKey,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet: CookieSetItem[]) {
          cookiesToSet.forEach(({ name, value }: CookieSetItem) =>
            request.cookies.set(name, value),
          );
          response = NextResponse.next({
            request,
          });
          cookiesToSet.forEach(({ name, value, options }: CookieSetItem) =>
            response.cookies.set(name, value, options),
          );
        },
      },
    },
  );

  // Refresh session — important: getUser() validates the JWT against Supabase,
  // unlike getSession() which trusts the cookie.
  const {
    data: { user },
  } = await supabase.auth.getUser();

  // Protect /dashboard/* routes — redirect unauthenticated users to /login
  const url = request.nextUrl;
  const isProtected = isProtectedDashboardRoute(pathname);
  const isAuthPage = pathname.startsWith('/login') || pathname.startsWith('/signup');

  // A redirect is a new response, so whatever the refresh above asked the
  // browser to store has to be copied onto it. Supabase has already spent the
  // old refresh token by now; drop the new one and the next click is signed out.
  const redirectTo = (target: URL) => {
    const redirect = NextResponse.redirect(target);
    response.cookies.getAll().forEach((cookie) => redirect.cookies.set(cookie));
    return redirect;
  };

  if (isProtected && !user) {
    const redirectUrl = url.clone();
    redirectUrl.pathname = '/login';
    redirectUrl.searchParams.set('redirect', url.pathname);
    return redirectTo(redirectUrl);
  }

  if (isAuthPage && user) {
    const redirectUrl = url.clone();
    redirectUrl.pathname = '/dashboard';
    return redirectTo(redirectUrl);
  }

  return response;
}

export const config = {
  matcher: [
    /*
     * Match all request paths except:
     * - _next/static (static files)
     * - _next/image (image optimization files)
     * - favicon.ico, logo.png (static assets)
     * - api routes (handled separately by Next API)
     */
    '/((?!_next/static|_next/image|favicon.ico|logo.png|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)',
  ],
};
