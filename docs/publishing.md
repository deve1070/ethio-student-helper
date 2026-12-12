# Publishing the Android app and the web app

## Web app (Vercel)

`frontend/` deploys to Vercel from `dev`. `vercel.json` sends every path to `index.html`, so public pages such as
`/privacy` open directly. The build (`npx vite build`) also produces the installable web app (service worker and
manifest from `vite-plugin-pwa`), so students on any phone can add it to their home screen without the Play Store.

The backend's `WEB_APP_URL` must be the deployed address: password-reset messages and shared links use it.

## Email (password-reset codes and support address)

Password-reset codes are emailed through Resend (free plan: 100 emails a day, 3,000 a month, no card) and also
sent to the student's Telegram when it is linked. Without the two settings below, codes go only to Telegram.

1. Create a Resend account, add the domain (for example `fidelhub.com`) under Domains, and copy the DNS
   records it shows (SPF, DKIM and the MX record for bounces) into Cloudflare DNS. Wait until Resend shows the
   domain as verified.
2. Create an API key with "sending access" only.
3. In Railway, set `RESEND_API_KEY` to that key and `EMAIL_FROM` to
   `Ethiopian Student Helper <no-reply@fidelhub.com>`, then redeploy.
4. Add a DMARC record in Cloudflare DNS: TXT `_dmarc` = `v=DMARC1; p=none; rua=mailto:support@fidelhub.com`.
5. For a support address, turn on Cloudflare Email Routing and forward `support@fidelhub.com` to your own
   inbox. It only receives; replies go out from your own address.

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

The API address is compiled into the app. `API_BASE_URL` is the production backend, and `WEB_BASE_URL` is the web
app, which the app links to for the privacy policy.

```
cd mobile
flutter build appbundle --release \
  --dart-define=API_BASE_URL=https://<production backend> \
  --dart-define=WEB_BASE_URL=https://ethio-student-helper.vercel.app
```

The file to upload is `build/app/outputs/bundle/release/app-release.aab`. Raise `version:` in `pubspec.yaml`
(`1.0.1+2`: the number after `+` must grow with every upload) before each new release.

To test on a phone first: `flutter build apk --release --dart-define=...` and install
`build/app/outputs/flutter-apk/app-release.apk`.

### Play Console

- Package name: `et.esh.student` (cannot change after the first upload).
- App name: Ethiopian Student Helper
- Category: Education. Contains ads: no. In-app purchases: no (subscriptions are paid outside the app by
  Telebirr or bank transfer and checked by receipt).
- Privacy policy URL: `https://ethio-student-helper.vercel.app/privacy`
- Target audience: 13–17 and 18+ (secondary school students). Choosing under-13 brings in the Families policy; leave
  it out unless that is intended.

**Short description (80 characters at most):**

> ESSLCE past papers, model and pilot exams, practice and textbook help.

**Full description:**

> Prepare for the ESSLCE (Grade 12 national exam) with real past national exams, pilot exams and model exams from
> regional education bureaus and schools.
>
> • Practise question by question, with an explanation after every answer and a note on why the option you picked
>   looked right.
> • Sit a timed mock exam with the same number of questions and the same time as the real paper.
> • Practise unit by unit for Grades 9–12, following the Ethiopian curriculum.
> • Ask about any question and get an explanation based on your textbooks.
> • See your progress, your weak units and the mistakes to review, and follow a weekly study plan.
> • Compete on the leaderboard with students across Ethiopia.

### Data safety form

Answer from what the backend stores (see the privacy policy at `frontend/src/pages/legal/PrivacyPage.tsx`):

| Data type | Collected | Shared | Purpose | Optional |
|---|---|---|---|---|
| Name | yes | no | Account management | no |
| Phone number or email address | yes | no | Account management | no |
| Photos (payment receipt) | yes | no | Purchase verification | yes |
| Purchase history (transaction IDs) | yes | no | Purchase verification | yes |
| App interactions (answers, progress) | yes | no | App functionality | no |

- Data is encrypted in transit: yes (HTTPS).
- Users can request deletion: yes, in the app (Profile → Delete my account) and on the web.
- Question text sent to the AI model providers to write explanations goes to a service provider acting for us, which
  the form does not count as sharing.
