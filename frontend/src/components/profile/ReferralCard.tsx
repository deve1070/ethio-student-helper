import { useEffect, useState } from "react"
import { Check, Copy, Link2, Send, Users, Wallet } from "lucide-react"
import { Button } from "../ui/Button"
import { Card } from "../ui/Card"
import { TelegramLogo } from "../ui/icons/TelegramLogos"
import { Badge, ErrorBanner, Field, TextInput } from "../ui/Primitives"
import { errorMessage, referrals, type ReferralSummary } from "../../lib/api"

const STATUS_TONE = { pending: "warning", paid: "success", rejected: "danger" } as const
const STATUS_LABEL = { pending: "Waiting", paid: "Paid", rejected: "Rejected" } as const
const METHOD_LABEL = { telebirr: "Telebirr", cbe: "CBE" } as const

const etb = (n: number) => `${n.toLocaleString(undefined, { maximumFractionDigits: 2 })} Birr`

const INVITE_TEXT = "Join me on Ethiopian Student Helper to practise past national exams:"

// Referral code and invite link, earnings and payouts. A friend who signs up from the link (or types the code)
// counts once their first payment is approved. A student withdraws their whole available balance to a
// Telebirr number or CBE account; an admin sends it by hand and marks it paid from the bot.
export function ReferralCard({ code, inviteLink }: { code: string; inviteLink: string }) {
  const [summary, setSummary] = useState<ReferralSummary | null>(null)
  const [copied, setCopied] = useState<"code" | "link" | null>(null)
  const [formOpen, setFormOpen] = useState(false)
  const [method, setMethod] = useState<"telebirr" | "cbe">("telebirr")
  const [accountNumber, setAccountNumber] = useState("")
  const [accountName, setAccountName] = useState("")
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    referrals.summary().then(setSummary).catch(() => {})
  }, [])

  async function copy(what: "code" | "link") {
    try {
      await navigator.clipboard.writeText(what === "code" ? code : inviteLink)
      setCopied(what)
      setTimeout(() => setCopied(null), 2000)
    } catch {
      // clipboard access can fail (older browser, insecure context); the text stays on screen to copy by hand
    }
  }

  // the phone's own share sheet where the browser has one; otherwise Telegram's share page
  async function share() {
    if (navigator.share) {
      try {
        await navigator.share({ text: INVITE_TEXT, url: inviteLink })
        return
      } catch {
        return // the student closed the share sheet
      }
    }
    const url = `https://t.me/share/url?url=${encodeURIComponent(inviteLink)}&text=${encodeURIComponent(INVITE_TEXT)}`
    window.open(url, "_blank", "noopener")
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      setSummary(await referrals.requestPayout({ method, account_number: accountNumber, account_name: accountName }))
      setFormOpen(false)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  const reward = summary?.reward_per_referral_etb
  const hasPending = (summary?.pending_etb ?? 0) > 0

  return (
    <Card tone="invite" className="flex flex-col gap-3 p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Users className="size-4 text-brand-600" aria-hidden />
          <p className="text-[15px] font-semibold text-zinc-900">Invite friends, earn money</p>
        </div>
        {reward !== undefined && <Badge tone="brand">{reward} Birr a friend</Badge>}
      </div>
      <p className="text-sm text-zinc-600">
        Share your invite link or code. When a friend signs up with it and pays for Premium, you get{" "}
        {reward !== undefined ? `${reward} Birr` : "money"}.
      </p>
      <div className="flex flex-col gap-2">
        <button
          onClick={() => copy("link")}
          className="flex min-h-12 items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2.5 text-left"
          aria-label="Copy invite link"
        >
          <Link2 className="size-4 shrink-0 text-brand-600" aria-hidden />
          <span className="min-w-0 flex-1 truncate text-sm text-zinc-700">{inviteLink}</span>
          {copied === "link" ? <Check className="size-4 text-emerald-600" aria-hidden /> : <Copy className="size-4 text-zinc-400" aria-hidden />}
        </button>
        <Button onClick={share}>
          <Send className="size-4" aria-hidden /> Share invite link
        </Button>
        <button
          onClick={() => copy("code")}
          className="flex min-h-12 items-center justify-between rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2"
          aria-label="Copy referral code"
        >
          <span className="text-sm text-zinc-600">Or share your code</span>
          <span className="flex items-center gap-2">
            <span className="font-mono text-base font-semibold tracking-wider text-zinc-900">{code}</span>
            {copied === "code" ? <Check className="size-4 text-emerald-600" aria-hidden /> : <Copy className="size-4 text-zinc-400" aria-hidden />}
          </span>
        </button>
      </div>

      {summary && (
        <>
          <div className="grid grid-cols-3 gap-2 text-center">
            <Stat label="Earned" value={etb(summary.earned_etb)} />
            <Stat label="Withdrawn" value={etb(summary.paid_etb)} />
            <Stat label="Available" value={etb(summary.available_etb)} highlight />
          </div>
          <p className="text-sm text-zinc-600">
            {summary.paid_referrals === 0
              ? "No paid referrals yet."
              : `${summary.paid_referrals} paying student${summary.paid_referrals === 1 ? "" : "s"} referred`}
          </p>

          {hasPending && (
            <p className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
              <TelegramLogo className="mt-0.5 size-4 shrink-0" />
              {etb(summary.pending_etb)} is on its way. You'll get a Telegram message when it's sent.
            </p>
          )}

          {!hasPending && summary.available_etb > 0 && !formOpen && (
            <Button onClick={() => setFormOpen(true)}>
              <Wallet className="size-4" aria-hidden /> Withdraw {etb(summary.available_etb)}
            </Button>
          )}

          {formOpen && (
            <form onSubmit={submit} className="flex flex-col gap-3 rounded-xl bg-white p-3 ring-1 ring-brand-100">
              {error && <ErrorBanner message={error} />}
              <div className="grid grid-cols-2 gap-2">
                {(["telebirr", "cbe"] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setMethod(m)}
                    className={
                      "h-11 rounded-lg border text-sm font-medium transition-colors " +
                      (method === m ? "border-brand-600 bg-brand-50 text-brand-700" : "border-zinc-300 text-zinc-600 hover:bg-zinc-50")
                    }
                  >
                    {METHOD_LABEL[m]}
                  </button>
                ))}
              </div>
              <Field label={method === "telebirr" ? "Telebirr phone number" : "CBE account number"} htmlFor="payoutAccount">
                <TextInput
                  id="payoutAccount"
                  inputMode="numeric"
                  value={accountNumber}
                  onChange={(e) => setAccountNumber(e.target.value)}
                  placeholder={method === "telebirr" ? "09XXXXXXXX" : "1000XXXXXXXXX"}
                  required
                />
              </Field>
              <Field label="Full name on the account" htmlFor="payoutName">
                <TextInput id="payoutName" value={accountName} onChange={(e) => setAccountName(e.target.value)} required />
              </Field>
              <div className="flex gap-2">
                <Button type="button" variant="secondary" onClick={() => setFormOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" fullWidth loading={submitting}>
                  Request {etb(summary.available_etb)}
                </Button>
              </div>
            </form>
          )}

          {summary.requests.length > 0 && (
            <div className="flex flex-col divide-y divide-zinc-100 rounded-lg bg-white ring-1 ring-zinc-100">
              {summary.requests.map((r) => (
                <div key={r.payout_id} className="flex items-center justify-between gap-3 px-3 py-2.5 text-sm">
                  <div className="min-w-0">
                    <p className="font-medium text-zinc-900">{etb(r.amount_etb)}</p>
                    <p className="truncate text-sm text-zinc-600">
                      {METHOD_LABEL[r.method]} {r.account_number} · {new Date(r.created_at).toLocaleDateString()}
                    </p>
                    {r.admin_note && <p className="truncate text-sm text-zinc-600">{r.admin_note}</p>}
                  </div>
                  <Badge tone={STATUS_TONE[r.status]}>{STATUS_LABEL[r.status]}</Badge>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </Card>
  )
}

function Stat({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className={"rounded-lg px-2 py-2 " + (highlight ? "bg-brand-600 text-white" : "bg-white ring-1 ring-brand-100")}>
      <p className={"text-xs " + (highlight ? "text-brand-50" : "text-zinc-600")}>{label}</p>
      <p className={"text-sm font-bold " + (highlight ? "" : "text-zinc-900")}>{value}</p>
    </div>
  )
}
