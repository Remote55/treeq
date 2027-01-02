/** Stands in for our own origin while parsing. `.invalid` can never be a real site. */
const SELF = 'https://self.invalid';

const DEFAULT_PATH = '/dashboard';

/**
 * Where to send someone after signing in, given a destination read from the URL.
 *
 * Anyone can write that URL, so only a path on this site is accepted and
 * everything else becomes the dashboard. The value is resolved the way a browser
 * would resolve it rather than matched against a pattern, because browsers read
 * `/\evil.example` and `/<tab>/evil.example` as another site too.
 */
export function safeRedirectPath(value: string | null | undefined): string {
  if (!value?.startsWith('/')) return DEFAULT_PATH;

  let url: URL;
  try {
    url = new URL(value, SELF);
  } catch {
    return DEFAULT_PATH;
  }
  if (url.origin !== SELF) return DEFAULT_PATH;

  // `/.//evil.example` stays on this origin but resolves to the path
  // `//evil.example`, which is another site the next time it is resolved.
  if (url.pathname.startsWith('//')) return DEFAULT_PATH;

  return `${url.pathname}${url.search}${url.hash}`;
}
