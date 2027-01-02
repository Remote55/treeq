import { NextRequest } from 'next/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/**
 * A request can both renew the session and be redirected: someone with an
 * expired access token opens /login, or a refresh fails and the dead cookie has
 * to be cleared on the way out. Supabase spends the old refresh token when it
 * issues a new one, so a redirect that leaves the new cookie behind signs the
 * person out on the next click.
 */

type Cookie = { name: string; value: string; options: Record<string, unknown> };

const supabase = vi.hoisted(() => ({
  cookies: [] as Cookie[],
  user: null as { id: string } | null,
}));

vi.mock('@supabase/ssr', () => ({
  createServerClient: (
    _url: string,
    _key: string,
    { cookies }: { cookies: { setAll(list: Cookie[]): void } },
  ) => ({
    auth: {
      async getUser() {
        if (supabase.cookies.length > 0) cookies.setAll(supabase.cookies);
        return { data: { user: supabase.user } };
      },
    },
  }),
}));

import { middleware } from './middleware';

function open(pathname: string) {
  return middleware(new NextRequest(new URL(pathname, 'https://treeq.example')));
}

beforeEach(() => {
  vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', 'https://project.supabase.test');
  vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', 'test-anon-key');
  supabase.cookies = [];
  supabase.user = null;
});

afterEach(() => {
  vi.unstubAllEnvs();
});

describe('a redirect in the same request as a session refresh', () => {
  it('keeps the renewed session when a signed-in visitor is sent off /login', async () => {
    supabase.user = { id: 'u1' };
    supabase.cookies = [
      { name: 'sb-auth', value: 'renewed', options: { path: '/', httpOnly: true, maxAge: 60 } },
    ];

    const response = await open('/login');

    expect(new URL(response.headers.get('location')!).pathname).toBe('/dashboard');
    expect(response.cookies.get('sb-auth')).toMatchObject({
      value: 'renewed',
      path: '/',
      httpOnly: true,
      maxAge: 60,
    });
  });

  it('clears the dead session when a signed-out visitor is sent to /login', async () => {
    supabase.cookies = [{ name: 'sb-auth', value: '', options: { path: '/', maxAge: 0 } }];

    const response = await open('/dashboard/projects');

    const location = new URL(response.headers.get('location')!);
    expect(location.pathname).toBe('/login');
    expect(location.searchParams.get('redirect')).toBe('/dashboard/projects');
    expect(response.cookies.get('sb-auth')).toMatchObject({ value: '', maxAge: 0 });
  });

  it('sets nothing when the session did not change', async () => {
    const response = await open('/dashboard/projects');

    expect(response.headers.get('set-cookie')).toBeNull();
  });
});
