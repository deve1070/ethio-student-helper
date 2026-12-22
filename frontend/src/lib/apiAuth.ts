// The bearer-token/error-shape primitives shared by lib/api.ts (plain request/response calls)
// and lib/sse.ts (streamed calls) - split out so sse.ts can use them without importing api.ts,
// which imports sse.ts back (explain.ask/notes.note stream) and would otherwise be a circular
// module dependency between the two.

// Paths are joined as `${BASE}/v1/...`, so a trailing slash on the configured URL would produce
// `//v1/...`, which the backend answers with 404.
export const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "")

export class ApiError extends Error {
  status: number
  detail: unknown
  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : JSON.stringify(detail))
    this.status = status
    this.detail = detail
  }
}

// FastAPI names a field in a 422 by its path, for example ["body", "email"]; these are the words a student sees.
const FIELD_NAMES: Record<string, string> = {
  email: "Email",
  identifier: "Email or phone number",
  password: "Password",
  new_password: "New password",
  full_name: "Full name",
  code: "Code",
  transaction_id: "Transaction ID",
  receipt: "Receipt photo",
  account_number: "Account number",
  account_name: "Name on the account",
  question: "Question",
  subject: "Subject",
}

// One validation error from a FastAPI 422 body, as "Field: what is wrong."
function validationMessage(item: unknown): string | null {
  if (!item || typeof item !== "object") return null
  const { loc, msg } = item as { loc?: unknown; msg?: unknown }
  if (typeof msg !== "string" || !msg) return null
  const field = Array.isArray(loc) ? String(loc[loc.length - 1] ?? "") : ""
  const text = /email/i.test(msg) ? "please enter a valid email address" : msg.replace(/^Value error, /, "")
  const sentence = text.charAt(0).toUpperCase() + text.slice(1) + (/[.!?]$/.test(text) ? "" : ".")
  const name = FIELD_NAMES[field]
  return name ? `${name}: ${sentence.charAt(0).toLowerCase()}${sentence.slice(1)}` : sentence
}

// The message a student sees for a failed request. The server's own words come first when it sent any; when it sent
// none (a proxy error page, a rate limit body without "detail", an empty body over HTTP/2 where statusText is always
// empty), the HTTP status decides, so the red banner is never blank.
function friendlyDetail(status: number, detail: unknown): string {
  if (typeof detail === "string" && detail.trim()) return detail
  if (detail && typeof detail === "object" && "message" in detail) {
    const message = String((detail as { message: unknown }).message)
    if (message.trim()) return message
  }
  if (Array.isArray(detail)) {
    const first = validationMessage(detail[0])
    if (first) return first
  }
  if (status === 429) return "Too many tries. Please wait one minute and try again."
  if (status >= 500) return "Our server is having a problem. Please try again in a few minutes."
  return "Something went wrong. Please try again."
}

/** The ApiError for a response that is not ok. Shared by lib/api.ts and lib/sse.ts so both read error bodies the
 * same way: FastAPI puts its reason in "detail", the rate limiter (slowapi) in "error". */
export async function apiErrorFromResponse(res: Response): Promise<ApiError> {
  let detail: unknown = null
  try {
    const body = await res.json()
    detail = body?.detail ?? body?.error ?? null
  } catch {
    /* no JSON body: friendlyDetail falls back to the status */
  }
  return new ApiError(res.status, detail)
}

// A stream (explain/notes) that already committed to an HTTP 200 reports a mid-pipeline failure
// as its final SSE event's "error" field, not an HTTP error status (lib/sse.ts's readSseStream)
// - that's a specific, real reason from the backend, not a network problem, so it's kept distinct
// from a genuine fetch failure (which throws a plain, generic Error) rather than being swallowed
// into the same "couldn't reach the server" fallback below.
export class StreamError extends Error {}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return friendlyDetail(e.status, e.detail)
  if (e instanceof StreamError) return e.message
  return "Couldn't reach the server. Check your connection and try again."
}

// A gated AI feature (explain/notes/elaborate/ask/exam-solve) answers "out of free actions,
// not subscribed" with HTTP 402 - callers use this to show a Subscribe CTA instead of a plain
// error banner. friendlyDetail() above still extracts a sensible message either way.
export function isPaywallError(e: unknown): boolean {
  return e instanceof ApiError && e.status === 402
}

let token: string | null = localStorage.getItem("esh_token")
let onUnauthorized: (() => void) | null = null

export function setToken(t: string | null) {
  token = t
  if (t) localStorage.setItem("esh_token", t)
  else localStorage.removeItem("esh_token")
}
export function getToken() {
  return token
}
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn
}
export function notifyUnauthorized() {
  onUnauthorized?.()
}
