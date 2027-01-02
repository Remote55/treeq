import type { FormEvent, ReactElement } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';

// The Node test environment has no DOM. Supply only hook state and framework
// navigation, then invoke the real form's submit handler and inspect its route.
// Authentication is mocked at the network boundary with a fake successful login.
async function submitWithReturnPath(returnPath: string) {
  vi.resetModules();
  const replace = vi.fn();
  vi.doMock('react', async (importOriginal) => ({
    ...(await importOriginal<typeof import('react')>()),
    useState: (initial: unknown) => [initial, vi.fn()],
  }));
  vi.doMock('next/navigation', () => ({
    useRouter: () => ({ replace, refresh: vi.fn() }),
    useSearchParams: () => new URLSearchParams({ redirect: returnPath }),
  }));
  vi.doMock('@/lib/auth', () => ({
    signIn: vi.fn().mockResolvedValue({ error: null }),
    resendConfirmation: vi.fn(),
  }));
  const { LoginForm } = await import('./login-form');
  const rendered = LoginForm();
  const children = rendered.props.children as ReactElement<{
    onSubmit: (event: FormEvent) => Promise<void>;
  }>[];
  const form = children.find((child) => child.type === 'form')!;
  await form.props.onSubmit({ preventDefault() {} } as FormEvent);
  return replace;
}

afterEach(() => {
  vi.doUnmock('react');
  vi.doUnmock('next/navigation');
  vi.doUnmock('@/lib/auth');
  vi.resetModules();
});

describe('login return destination', () => {
  it.each([
    '@example.invalid',
    '//example.invalid',
    '/\\example.invalid',
    '\\example.invalid',
    'javascript:alert(1)',
    '/..//example.invalid',
  ])('uses dashboard for unsafe return path %s', async (returnPath) => {
    const replace = await submitWithReturnPath(returnPath);
    expect(replace).toHaveBeenCalledWith('/dashboard');
  });

  it('preserves a normal local return path', async () => {
    const replace = await submitWithReturnPath('/dashboard/viewer?species=teak#result');
    expect(replace).toHaveBeenCalledWith('/dashboard/viewer?species=teak#result');
  });
});
