import { describe, expect, it } from 'vitest';

import { safeRedirectPath } from './safe-redirect';

/**
 * The login page took `?redirect=` straight to the router, so a link to our own
 * /login could finish on somebody else's site, or run a `javascript:` URL in
 * our origin, right after the visitor typed a real password.
 */

describe('a destination on this site', () => {
  it.each([
    '/dashboard',
    '/dashboard/viewer',
    '/dashboard/projects?tab=recent#top',
    '/demo?next=https://elsewhere.example',
  ])('is kept: %s', (path) => {
    expect(safeRedirectPath(path)).toBe(path);
  });
});

describe('anything that leaves this site', () => {
  it.each([
    'https://evil.example',
    'http://evil.example/dashboard',
    '//evil.example',
    '///evil.example',
    '/\\evil.example',
    '\\\\evil.example',
    // The URL parser drops tabs and newlines, which turns these into //evil.example.
    '/\t/evil.example',
    '/\n/evil.example',
    // These resolve on this origin, but to the *path* //evil.example, which is
    // another site again the moment it is navigated to.
    '/.//evil.example',
    '/x/..//evil.example',
    'javascript:alert(1)',
    'JaVaScRiPt:alert(1)',
    ' javascript:alert(1)',
    'data:text/html,hello',
    // Glued onto an origin these become treeq.example@evil.example.
    '@evil.example',
    '.evil.example',
  ])('falls back to the dashboard: %j', (value) => {
    expect(safeRedirectPath(value)).toBe('/dashboard');
  });
});

describe('a missing destination', () => {
  it.each([null, undefined, '', 'dashboard'])('falls back to the dashboard: %j', (value) => {
    expect(safeRedirectPath(value)).toBe('/dashboard');
  });
});
