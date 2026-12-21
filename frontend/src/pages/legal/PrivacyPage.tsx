// The privacy policy, public (no login), linked from the Play Store listing and the apps. It describes what the
// backend actually stores: db/models.py, accounts/deletion.py, api/routes_payments.py, api/routes_explain.py.
// Keep it in step with those files when what is stored changes.
import { usePublicConfig } from "../../lib/publicConfig"

const UPDATED = "22 December 2026"

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold text-zinc-900">{title}</h2>
      <div className="flex flex-col gap-2 text-[15px] leading-relaxed text-zinc-700">{children}</div>
    </section>
  )
}

export function PrivacyPage() {
  const config = usePublicConfig()
  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-6 px-5 py-10">
      <header>
        <h1 className="text-2xl font-bold text-zinc-900">Privacy policy</h1>
        <p className="text-sm text-zinc-500">Ethiopian Student Helper (web app, Android app and Telegram bot) · updated {UPDATED}</p>
      </header>

      <Section title="What we collect">
        <p>
          <strong>Your account:</strong> your name, your email address (or the phone
          number, on accounts made with one before December 2026), a password (stored only as a
          secure hash), your grade, stream, chosen subjects, exam date, daily study goal and, if you choose one, your
          school.
        </p>
        <p>
          <strong>Your study activity:</strong> the answers you choose in practice questions and exams, your scores and
          progress, your weekly study plan and which tasks you completed. This is what lets the app show your progress,
          your mistakes and what to review.
        </p>
        <p>
          <strong>Payments:</strong> when you subscribe, the transaction ID and the receipt photo you send, so the
          payment can be checked. Referral payouts keep the account number and name you give for the payout.
        </p>
        <p>
          <strong>Telegram:</strong> if you link the Telegram bot, your Telegram account ID, so the bot can send you
          study reminders and password-reset codes. You can turn study tips off in your profile.
        </p>
      </Section>

      <Section title="What we do not keep">
        <p>
          Questions you type into "Ask a question" and into the chat about an exam question are used to write the
          answer and are not saved. We keep only counts that contain no question text and no account (for example,
          how long an answer took), to keep answers fast and correct.
        </p>
        <p>
          An exam question sent to the Telegram bot's /exam command is kept together with its answer, without your
          name or account, so the same question is answered at once the next time anyone asks it.
        </p>
        <p>We do not sell your data and we do not show advertising.</p>
      </Section>

      <Section title="Who processes it">
        <p>
          Your data is stored in our database and file storage (Supabase). To write explanations, the text of the
          question being explained is sent to AI model providers (Google Gemini and Groq); your name and contact
          details are not sent. When you ask for a password-reset code, it is emailed to the address on your
          account through our email provider (Resend); we send no other email.
        </p>
      </Section>

      <Section title="Deleting your account">
        <p>
          You can delete your account at any time from Profile → Delete my account (in the app or on the web). This
          permanently deletes your profile, progress, answers, plans and Telegram link. Records of payments we received
          and referral payouts we sent are kept for accounting, with your name removed, and receipt photos are deleted.
          If referral money is still owed to you, deletion waits until it has been paid.
        </p>
      </Section>

      <Section title="Children">
        <p>
          The service is for secondary school students preparing for national exams. If you are under 13, ask a parent
          or guardian before creating an account.
        </p>
      </Section>

      <Section title="Contact">
        <p>
          Questions about your data:{" "}
          {config?.telegram_channel_url ? (
            <a className="text-brand-600 underline" href={config.telegram_channel_url}>
              our Telegram channel
            </a>
          ) : (
            "our Telegram channel"
          )}
          .
        </p>
      </Section>
    </main>
  )
}
