# Flutter mobile app (Android first) — plan

Date: 2026-12-12. Supersedes the order in `ESH_IMPLEMENTATION_ROADMAP.md` Phase 5 for one reason: the user asked
to publish to students early, so the app is built now against the current `/v1` API instead of after the tracks
phase. The React web app stays the web client (roadmap §9.2, option B).

## Goal

An Android app (Play Store) with the web app's student features: sign up / log in / password reset, onboarding,
dashboard, Ask (explain), unit practice, ESSLCE exams (past national, pilot and model lists; practice, full exam,
diagnostic, units, review due, summary, ask-about-this-question, explain more, why my choice looked right),
mistakes, progress and readiness, study notes, weekly study plan, leaderboard, subscription by receipt, referrals,
profile and account deletion.

## Decisions and alternatives

| Question | Chosen | Alternatives considered |
|---|---|---|
| API client | Hand-written typed Dart models mirroring `frontend/src/lib/api.ts`, one file per area | Generated client from OpenAPI (`openapi-generator`): the roadmap's choice, but several routes still return untyped `dict`, so the generated types would be `Object`/`Map` for exactly the payloads that matter; revisit once §9.3 typed responses land. |
| State and navigation | `provider` (one `Session` ChangeNotifier for the token and profile) + `go_router` | Riverpod or Bloc: more structure than ~25 screens need; plain `Navigator`: no redirect-on-logout and no deep links. |
| Token storage | `flutter_secure_storage` (Android Keystore) | `shared_preferences`: plain text on disk. |
| Maths | `flutter_math_fork` for `\( \)`, `\[ \]`, `$ $`, `$$ $$`, `aligned`; unparseable LaTeX shown as text (the same fallback rule as the web's `MathText`) | WebView + KaTeX per text block: heavy on low-end phones; server PNG: needs a new endpoint per text. |
| Streaming (Ask, notes) | Read the Server-Sent Events body with `http`'s streamed response, same event contract as `frontend/src/lib/sse.ts` | Polling: the backend has no job endpoint. |
| Receipt upload | `image_picker` (camera or gallery) + multipart POST, as the web `BuyPage` | File picker: students photograph receipts. |
| Charts | Small `CustomPainter` trend line | `fl_chart`: one more dependency for one chart. |

## Structure

`mobile/` (package `com.fidelhub.esh`):
- `lib/api/` — `client.dart` (base URL from `--dart-define=API_BASE_URL`, bearer token, `ApiError` with the
  backend's `detail`, 401 → logout), `sse.dart`, and one file per area (`auth`, `esslce`, `practice`, `progress`,
  `notes`, `study_plan`, `payments`, `leaderboard`).
- `lib/state/session.dart` — token + profile; drives router redirects (logged out → login; onboarding not done →
  onboarding).
- `lib/ui/` — theme (the web's brand teal `#209b7d`), `math_text.dart`, `option_list.dart`, shared widgets.
- `lib/screens/<area>/` — one file per screen, named after the web page it mirrors.

## Rules carried over from the web app

- Never label an answer as AI-made, "official" or "verified"; show the explanation as the web app does.
- Questions a student types into Ask are not stored on the device beyond the open screen.
- A diagram question shows the real page photo (`diagram_image_base64`), never a redrawn figure.

## Order of work

1. Scaffold, theme, API client, session, router, auth screens, onboarding.
2. Dashboard, ESSLCE (subjects → mode → papers by kind → cover → session → summary; units; diagnostic; review).
3. Practice, mistakes, progress, Ask, notes, study plan, leaderboard.
4. Subscription and referrals, profile, account deletion.
5. Widget tests per screen with a fake API; `flutter analyze` clean; release build (needs the user's signing key
   and the production API URL); Play Store listing text.

## Status (12 December 2026)

Done: every screen; widget tests against a fake backend (`mobile/test/app_test.dart`: login, the three exam lists,
a wrong practice answer, LaTeX); `flutter analyze` clean; debug APK builds; app id `com.fidelhub.esh`; launcher icon from
the web app's brand icon; release signing read from `android/key.properties` when present; privacy policy at the web
app's `/privacy`, linked from signup and Profile. Release steps and the store listing: `docs/publishing.md`.

## Open points for the user

- Production API URL for the release build (`--dart-define=API_BASE_URL=...`).
- Release signing key (created on the user's machine; never committed).
- `flutter doctor --android-licenses` must be accepted once on the build machine.
