// What a visit's link says about a future signup, kept on this device until the student signs up:
// - src: where they came from (https://…/?src=channel), for counting which links bring signups (/channel_stats);
// - ref: the referral code of the friend whose invite link they opened, so the friend is credited even when the
//   student looks around first and signs up later from another page.
// The first value seen is kept, so a later link does not take over a friend's referral. Storage can be
// unavailable (private windows, blocked site data): then only the signup page's own ?ref= is used.

const SOURCE_KEY = "esh_signup_source"
const REFERRAL_KEY = "esh_referral_code"
const VALID_SOURCE = /^[a-z0-9_-]{1,32}$/
const VALID_REFERRAL = /^[A-Z0-9]{4,16}$/

function keepFirst(key: string, value: string | undefined, valid: RegExp): void {
  if (!value || !valid.test(value)) return
  try {
    if (!localStorage.getItem(key)) localStorage.setItem(key, value)
  } catch {
    // storage blocked: nothing is remembered
  }
}

function stored(key: string): string | undefined {
  try {
    return localStorage.getItem(key) ?? undefined
  } catch {
    return undefined
  }
}

export function rememberSignupTags(search: string = window.location.search): void {
  const params = new URLSearchParams(search)
  keepFirst(SOURCE_KEY, params.get("src")?.trim().toLowerCase(), VALID_SOURCE)
  keepFirst(REFERRAL_KEY, params.get("ref")?.trim().toUpperCase(), VALID_REFERRAL)
}

export function signupSource(): string | undefined {
  return stored(SOURCE_KEY)
}

export function rememberedReferralCode(): string | undefined {
  return stored(REFERRAL_KEY)
}
