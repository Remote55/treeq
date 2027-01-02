/**
 * Supabase clients for Next.js App Router server contexts.
 *
 * Use these in:
 * - Server Components
 * - Server Actions
 * - Route Handlers (API routes)
 * - Middleware
 *
 * For browser/Client Components, use `./supabase.ts` instead.
 */

import { createServerClient, type CookieOptions } from '@supabase/ssr';
import { cookies } from 'next/headers';

type CookieSetItem = { name: string; value: string; options: CookieOptions };

/**
 * Server client that reads/writes auth cookies via Next.js cookies() API.
 * Use in Server Components + Route Handlers.
 *
 * Async because cookies() is a promise from Next 15 on. Callers must await it:
 * without that, `.auth` is read off the promise and is undefined.
 */
export async function createClient() {
  const cookieStore = await cookies();

  return createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return cookieStore.getAll();
        },
        setAll(cookiesToSet: CookieSetItem[]) {
          try {
            cookiesToSet.forEach(({ name, value, options }: CookieSetItem) =>
              cookieStore.set(name, value, options),
            );
          } catch {
            // Cookies are read-only while a Server Component renders, and set()
            // throws there. Safe to swallow: the middleware has already written
            // the refreshed session. Route Handlers can write and do not throw.
          }
        },
      },
    },
  );
}
