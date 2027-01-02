import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

/**
 * A confirmation link that fails sends the visitor to /login with
 * ?error=auth_callback_failed. Nothing on the page read it, so they arrived at
 * an ordinary-looking login form with no message, no way to request another
 * link, and an account that could never be confirmed.
 */

function renderWith(search: string) {
  vi.resetModules();
  vi.doMock('next/navigation', () => ({
    useRouter: () => ({ replace: vi.fn(), refresh: vi.fn() }),
    useSearchParams: () => new URLSearchParams(search),
  }));
  vi.doMock('@/lib/auth', () => ({
    signIn: vi.fn(),
    resendConfirmation: vi.fn(),
  }));
  return import('./login-form').then(({ LoginForm }) =>
    renderToStaticMarkup(<LoginForm />),
  );
}

describe('a failed confirmation link', () => {
  it('is explained instead of arriving silently', async () => {
    const markup = await renderWith('error=auth_callback_failed');

    expect(markup).toContain('ลิงก์ยืนยันอีเมลใช้ไม่ได้');
  });

  it('offers a way out', async () => {
    const markup = await renderWith('error=auth_callback_failed');

    expect(markup).toContain('ส่งลิงก์ยืนยันใหม่');
  });

  it('says nothing when the visitor simply came to sign in', async () => {
    const markup = await renderWith('');

    expect(markup).not.toContain('ลิงก์ยืนยันอีเมลใช้ไม่ได้');
  });

  it('is not triggered by some other error value', async () => {
    const markup = await renderWith('error=something_else');

    expect(markup).not.toContain('ลิงก์ยืนยันอีเมลใช้ไม่ได้');
  });
});

/**
 * Signing in used to send the visitor wherever `?redirect=` said, including to
 * another site or a `javascript:` URL. Checking the helper alone would not
 * notice the form going back to reading the parameter itself, so these submit
 * the form and look at where the router was sent.
 */
async function submitWith(search: string) {
  const replace = vi.fn();
  vi.resetModules();
  vi.doMock('react', async (importOriginal) => ({
    ...(await importOriginal<typeof import('react')>()),
    useState: (initial: unknown) => [initial, vi.fn()],
  }));
  vi.doMock('next/navigation', () => ({
    useRouter: () => ({ replace, refresh: vi.fn() }),
    useSearchParams: () => new URLSearchParams(search),
  }));
  vi.doMock('@/lib/auth', () => ({
    signIn: vi.fn().mockResolvedValue({ error: null }),
    resendConfirmation: vi.fn(),
  }));

  try {
    const { LoginForm } = await import('./login-form');
    const form = findForm(LoginForm());
    if (!form) throw new Error('the login page has no form');
    await form.props.onSubmit({ preventDefault: vi.fn() });
  } finally {
    vi.doUnmock('react');
  }
  return replace;
}

type FormElement = {
  type: 'form';
  props: { onSubmit: (event: { preventDefault: () => void }) => Promise<void> };
};

function findForm(node: unknown): FormElement | null {
  if (Array.isArray(node)) {
    for (const child of node) {
      const found = findForm(child);
      if (found) return found;
    }
    return null;
  }
  if (!node || typeof node !== 'object' || !('props' in node)) return null;
  const element = node as { type: unknown; props: { children?: unknown } };
  if (element.type === 'form') return element as unknown as FormElement;
  return findForm(element.props.children);
}

describe('where signing in goes', () => {
  it('returns to the page that asked for the login', async () => {
    const replace = await submitWith('redirect=%2Fdashboard%2Fviewer');

    expect(replace).toHaveBeenCalledWith('/dashboard/viewer');
  });

  it('goes to the dashboard when nothing asked', async () => {
    const replace = await submitWith('');

    expect(replace).toHaveBeenCalledWith('/dashboard');
  });

  it.each(['https://evil.example', '//evil.example', 'javascript:alert(1)'])(
    'does not follow %s',
    async (target) => {
      const replace = await submitWith(`redirect=${encodeURIComponent(target)}`);

      expect(replace).toHaveBeenCalledTimes(1);
      expect(replace).toHaveBeenCalledWith('/dashboard');
    },
  );
});
