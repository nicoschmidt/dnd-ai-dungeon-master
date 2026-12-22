// Sends a request with an optional JSON body. Null when the backend was not
// reached; what an answer means is the caller's to say.
export function sendJson(method: string, url: string, body?: unknown): Promise<Response | null> {
  const json = body !== undefined && {
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  }
  return fetch(url, { method, ...json }).catch(() => null)
}
