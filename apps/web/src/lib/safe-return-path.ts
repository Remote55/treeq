const PARSE_ORIGIN = 'https://treeq.invalid';
const DEFAULT_RETURN_PATH = '/dashboard';

/** Return a normalized local path suitable for both router.replace and redirects. */
export function safeReturnPath(value: string | null | undefined): string {
  if (
    !value?.startsWith('/') ||
    value.startsWith('//') ||
    /[\\\u0000-\u001f\u007f]/.test(value)
  ) {
    return DEFAULT_RETURN_PATH;
  }

  try {
    const url = new URL(value, PARSE_ORIGIN);
    // Dot-segment normalization can expose a leading // even for /..//host.
    if (url.origin !== PARSE_ORIGIN || url.pathname.startsWith('//')) {
      return DEFAULT_RETURN_PATH;
    }
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return DEFAULT_RETURN_PATH;
  }
}
