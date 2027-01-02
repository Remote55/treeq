import { NextRequest } from 'next/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { GET } from './route';

const { exchangeCodeForSession } = vi.hoisted(() => ({ exchangeCodeForSession: vi.fn() }));
vi.mock('@/lib/supabase-server', () => ({
  createClient: () => ({ auth: { exchangeCodeForSession } }),
}));

describe('auth callback return destination', () => {
  const appOrigin = 'https://treeq.example';

  beforeEach(() => {
    exchangeCodeForSession.mockReset().mockResolvedValue({ error: null });
  });

  function request(next?: string, code = 'fake-code') {
    const url = new URL('/auth/callback', appOrigin);
    if (code) url.searchParams.set('code', code);
    if (next !== undefined) url.searchParams.set('next', next);
    return new NextRequest(url);
  }

  it.each([
    '@example.invalid',
    '//example.invalid',
    '/\\example.invalid',
    '\\example.invalid',
    'https://example.invalid',
    'javascript:alert(1)',
    '/..//example.invalid',
    '/\n/example.invalid',
  ])('keeps malformed return value %s on the app origin', async (next) => {
    const response = await GET(request(next));
    const location = new URL(response.headers.get('location')!);

    expect(location.origin).toBe(appOrigin);
    expect(location.pathname).toBe('/dashboard');
  });

  it('preserves a dashboard return path with its query and fragment', async () => {
    const response = await GET(request('/dashboard/viewer?species=teak#result'));

    expect(response.headers.get('location')).toBe(
      'https://treeq.example/dashboard/viewer?species=teak#result',
    );
    expect(exchangeCodeForSession).toHaveBeenCalledWith('fake-code');
  });

  it('defaults to dashboard when no return path is provided', async () => {
    const response = await GET(request());
    expect(response.headers.get('location')).toBe('https://treeq.example/dashboard');
  });

  it('returns to the local login error page when code exchange fails', async () => {
    exchangeCodeForSession.mockResolvedValue({ error: { message: 'invalid fake code' } });
    const response = await GET(request('@example.invalid'));
    expect(response.headers.get('location')).toBe(
      'https://treeq.example/login?error=auth_callback_failed',
    );
  });

  it('does not exchange a missing code', async () => {
    const response = await GET(request('@example.invalid', ''));
    expect(response.headers.get('location')).toBe(
      'https://treeq.example/login?error=auth_callback_failed',
    );
    expect(exchangeCodeForSession).not.toHaveBeenCalled();
  });
});
