// REST helpers for the engine's local server.
//
// SECURITY: every request that changes something must carry this run's
// secret token (X-Grid-Token). The GUI reads it from GET /api/session, which
// only pages served by the app itself can read. The token changes every time
// the app restarts, so a 403 triggers one refetch and retry.

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: unknown,
  ) {
    super(
      (body as { error?: string })?.error ??
        (body as { errors?: { message: string }[] })?.errors?.[0]?.message ??
        `request failed (${status})`,
    );
  }
}

let token: string | null = null;

export async function getToken(refresh = false): Promise<string> {
  if (token === null || refresh) {
    const r = await fetch("/api/session");
    if (!r.ok) throw new ApiError(r.status, null);
    token = ((await r.json()) as { token: string }).token;
  }
  return token;
}

export function forgetToken() {
  token = null;
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = init.method ?? "GET";
  const send = async (tok: string | null) =>
    fetch(path, {
      method,
      headers: {
        ...(tok ? { "X-Grid-Token": tok } : {}),
        ...(init.body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
    });
  const changes = method !== "GET" && method !== "HEAD";
  let r = await send(changes ? await getToken() : null);
  if (r.status === 403 && changes) r = await send(await getToken(true)); // the app restarted
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, data);
  return data as T;
}
