import { NextRequest } from 'next/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { exchangeCodeForSession } = vi.hoisted(() => ({ exchangeCodeForSession: vi.fn() }));

vi.mock('@/lib/supabase-server', () => ({
  createClient: async () => ({ auth: { exchangeCodeForSession } }),
}));

import { GET } from './route';

async function destination(query: string): Promise<string | null> {
  const response = await GET(new NextRequest(`https://treeq.example/auth/callback${query}`));
  return response.headers.get('location');
}

describe('auth callback', () => {
  beforeEach(() => {
    exchangeCodeForSession.mockReset();
    exchangeCodeForSession.mockResolvedValue({ error: null });
  });

  it('goes to the dashboard when no destination is given', async () => {
    expect(await destination('?code=abc')).toBe('https://treeq.example/dashboard');
  });

  it('keeps a destination on this site', async () => {
    expect(await destination('?code=abc&next=/dashboard/viewer')).toBe(
      'https://treeq.example/dashboard/viewer',
    );
  });

  // The destination used to be glued onto the origin as text, so these produced
  // https://treeq.example@evil.example and https://treeq.example.evil.example.
  it.each(['@evil.example', '.evil.example', '//evil.example', 'https://evil.example'])(
    'does not leave this site for %s',
    async (next) => {
      expect(await destination(`?code=abc&next=${encodeURIComponent(next)}`)).toBe(
        'https://treeq.example/dashboard',
      );
    },
  );

  it('sends a failed exchange back to login', async () => {
    exchangeCodeForSession.mockResolvedValue({ error: new Error('expired') });

    expect(await destination('?code=abc')).toBe(
      'https://treeq.example/login?error=auth_callback_failed',
    );
  });
});
