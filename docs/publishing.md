# Publishing the Android app and the web app

## Web app (Vercel)

`frontend/` deploys to Vercel from `dev`. `vercel.json` sends every path to `index.html`, so public pages such as
`/privacy` open directly. The build (`npx vite build`) also produces the installable web app (service worker and
manifest from `vite-plugin-pwa`), so students on any phone can add it to their home screen without the Play Store.

The backend's `WEB_APP_URL` must be the deployed address: password-reset messages and shared links use it.

## Domain (fidelhub.com, DNS at Porkbun)

| Name | Serves | DNS record in Porkbun |
|---|---|---|
| `esh.fidelhub.com` | web app (Vercel) | CNAME `esh` → `cname.vercel-dns.com` |
| `api.esh.fidelhub.com` | backend (Railway) | CNAME `api.esh` → the target Railway shows under Settings → Networking → Custom Domain |
| `phonics.fidelhub.com` | reserved for the phonics app | none yet |

1. In Vercel, add `esh.fidelhub.com` under Project → Settings → Domains, and set the environment variable
   `VITE_API_BASE_URL=https://api.esh.fidelhub.com`, then redeploy (the API address is built into the bundle).
2. In Railway, add the custom domain `api.esh.fidelhub.com` to the backend service.
3. In Porkbun, delete the parking records (the ALIAS/CNAME entries pointing at Porkbun's parking page) and add
   the two CNAMEs above.
4. In Railway, set `WEB_APP_URL=https://esh.fidelhub.com` and
   `ALLOWED_ORIGINS=https://esh.fidelhub.com,https://ethio-student-helper.vercel.app` (the old address keeps
   working for installed copies until they reload), then redeploy.
5. Nothing changes in BotFather. If the bot runs as its own Railway service, its `BACKEND_BASE_URL` can stay on
   Railway's internal address; change it to `https://api.esh.fidelhub.com` only if it currently uses the old
   public Railway URL.

## Email (password-reset codes and support address)

Password-reset codes are emailed through Resend (free plan: 100 emails a day, 3,000 a month, no card) and also
sent to the student's Telegram when it is linked. Without the two settings below, codes go only to Telegram.

1. Create a Resend account, add the sending subdomain `email.fidelhub.com` under Domains (a subdomain keeps
   Resend's records apart from the forwarding records on `fidelhub.com`), and copy the DNS
   records it shows (SPF, DKIM and the MX record for bounces) into Porkbun DNS. Wait until Resend shows the
   domain as verified.
2. Create an API key with "sending access" only.
3. In Railway, set `RESEND_API_KEY` to that key and `EMAIL_FROM` to
   `Ethiopian Student Helper <support@email.fidelhub.com>`, then redeploy. Replies go to `EMAIL_REPLY_TO`
   (default `support@fidelhub.com`), because the sending subdomain receives no mail.
4. Add a DMARC record in Porkbun DNS: TXT `_dmarc` = `v=DMARC1; p=none; rua=mailto:support@fidelhub.com`.
5. For a support address, open Porkbun → Domain → Email Forwarding and forward `support@fidelhub.com` to your
   own inbox. Porkbun adds its MX records itself. It only receives; replies go out from your own address.

Check: request a reset for an account with your email and confirm the code arrives in the inbox, not spam.

## Android app (`mobile/`)

### One-time setup on the build machine

1. Accept the Android SDK licences: `flutter doctor --android-licenses`.
2. Create the upload key. Keep the file and both passwords outside the repository and backed up: a lost upload key
   needs a Play Console reset that takes days.

   ```
   keytool -genkey -v -keystore ~/esh-upload.jks -keyalg RSA -keysize 2048 -validity 10000 -alias esh-upload
   ```

3. Write `mobile/android/key.properties` (ignored by git):

   ```
   storeFile=/home/<you>/esh-upload.jks
   storePassword=...
   keyAlias=esh-upload
   keyPassword=...
   ```

   Without this file a release build is signed with the debug key, which the Play Store rejects.

### Building a release

The API and web addresses are compiled into the app and default to production (`https://api.esh.fidelhub.com`
and `https://esh.fidelhub.com`, the latter for the privacy policy link). To run against a local backend in the
Android emulator, add `--dart-define=API_BASE_URL=http://10.0.2.2:8000`.

```
cd mobile
flutter build appbundle --release
```

The file to upload is `build/app/outputs/bundle/release/app-release.aab`. Raise `version:` in `pubspec.yaml`
(`1.0.1+2`: the number after `+` must grow with every upload) before each new release.

To test on a phone first: `flutter build apk --release` and install
`build/app/outputs/flutter-apk/app-release.apk`.

### Play Console

- Package name: `com.fidelhub.esh` (cannot change after the first upload).
- App name: Ethiopian Student Helper
- Category: Education. Contains ads: no. In-app purchases: no (subscriptions are paid outside the app by
  Telebirr or bank transfer and checked by receipt).
- Privacy policy URL: `https://esh.fidelhub.com/privacy`
- Target audience: 13–17 and 18+ (secondary school students). Choosing under-13 brings in the Families policy; leave
  it out unless that is intended.

**Short description (80 characters at most):**

> ESSLCE past papers, model and pilot exams, practice and textbook help.

**Full description:**

Google Play rejected the first listing under the Misleading Claims policy (government information without a link
to the official source). The disclaimer and the official source links must stay at the top. The app shows the same
notice and links on its Exams and Profile pages (`mobile/lib/ui/official_sources.dart`,
`frontend/src/components/ui/OfficialSources.tsx`).

```
IMPORTANT: Ethiopian Student Helper is an independent study app. It is not a government app. It does not represent, and is not affiliated with, the Ministry of Education of Ethiopia or the Educational Assessment and Examinations Service (EAES).

OFFICIAL SOURCES
The past national exam papers in this app are the ESSLCE papers set by the EAES. For official exam information, timetables and results, always use the official government websites:
• Educational Assessment and Examinations Service (EAES): https://eaes.et
• Grade 12 exam results (EAES): https://result.eaes.et
• Ministry of Education of Ethiopia: https://moe.gov.et
The app also links to these websites on its Exams and Profile pages.

Prepare for the ESSLCE, the Ethiopian Grade 12 national exam, with past papers and practice built on the Ethiopian curriculum.

PAST NATIONAL EXAMS
Practise the national exam papers from past years, question by question or as a full timed mock exam with the same number of questions and the same time as the real paper. Model exams from regional education bureaus and schools give you even more practice.

LEARN FROM EVERY ANSWER
Every question comes with an explanation. When you pick a wrong option, the app also explains why that option looked right, so you stop making the same mistake in the real exam.

PRACTISE BY UNIT
Choose a subject and a unit from Grade 9 to 12 and practise exactly what you are studying now.

ASK ABOUT ANY QUESTION
Stuck on a question or a topic? Ask, and get an explanation based on the Ethiopian textbooks, with the page it comes from.

KNOW WHERE YOU STAND
See your accuracy by subject and find your weakest units. Review your mistakes. Questions you missed come back a few days later so they stick. Follow a study plan built around your exam date and the time you have each day. Read study notes for your subjects. Compare yourself with other students on the leaderboard.

ALL YOUR SUBJECTS
Biology, Chemistry, Physics, Mathematics, English, Scholastic Aptitude Test (SAT), Economics, Geography and History.

FREE TO TRY
Start for free. A subscription unlocks everything.
```

### Data safety form

Answer from what the backend stores (see the privacy policy at `frontend/src/pages/legal/PrivacyPage.tsx`):

| Data type | Collected | Shared | Purpose | Optional |
|---|---|---|---|---|
| Name | yes | no | Account management | no |
| Email address (phone number on older accounts) | yes | no | Account management | no |
| Photos (payment receipt) | yes | no | Purchase verification | yes |
| Purchase history (transaction IDs) | yes | no | Purchase verification | yes |
| App interactions (answers, progress) | yes | no | App functionality | no |
| Other info (grade, stream, exam date, school) | yes | no | App functionality, personalisation | school is optional |
| Other financial info (Telebirr or CBE account number for referral payouts) | yes | no | App functionality | yes |

- Data is encrypted in transit: yes (HTTPS).
- Users can request deletion: yes, in the app (Profile → Delete my account) and on the web.
- Account deletion URL (asked separately in App content): `https://esh.fidelhub.com/delete-account` (log in, then
  delete). Deletion removes the profile, progress, answers and Telegram link. Payment and payout records are kept as
  the business's money records, with the link to the person removed, and receipt photos are deleted. In the form,
  answer that some data is kept for legal or accounting reasons and name these records.
- Question text sent to the AI model providers to write explanations goes to a service provider acting for us, which
  the form does not count as sharing.
