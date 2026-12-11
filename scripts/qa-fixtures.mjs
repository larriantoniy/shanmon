export const FORM_ENDPOINT = 'https://formspree.io/f/xppzpzqj';
export const ERROR_MODES = ['server-error', 'client-error', 'http-error-ok-json', 'network-error',
  'malformed', 'unacknowledged', 'ok-false', 'html', 'timeout'];

export function responseFor(mode, postIndex = 1) {
  if (mode === 'retry') mode = postIndex === 1 ? 'server-error' : 'success';
  const status = mode === 'server-error' || mode === 'http-error-ok-json' ? 500 : mode === 'client-error' ? 422 : 200;
  const contentType = mode === 'html' ? 'text/html' : 'application/json';
  const body = mode === 'malformed' ? '{broken' : mode === 'html' ? '<h1>QA HTML — not acknowledgement</h1>' :
    JSON.stringify(mode === 'unacknowledged' ? {} : { ok: !['server-error','client-error','ok-false'].includes(mode) });
  return { status, contentType, body };
}

export function requestPolicy(urlString, method, origin, mode) {
  if (urlString === FORM_ENDPOINT && method === 'POST' && mode !== 'blocked') return 'fixture';
  const url = new URL(urlString);
  return url.origin === origin && ['GET', 'HEAD'].includes(method) ? 'local' : 'deny';
}

// Controlled promise, not latency sleeps. Test code decides when acknowledgement arrives.
export function gate() {
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  return { pending, release };
}
