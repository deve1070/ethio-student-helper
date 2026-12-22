import { useState } from "react"
import { Check, Copy } from "lucide-react"
import type { PublicConfig } from "../../lib/api"

/** Where to send the money: one card each for Telebirr and CBE, with the logo, the number to send to, a Copy button
 * and the name the account is registered to. The logos are public/payments/telebirr.png and cbe.png; until a logo
 * file is there, the method's name is shown in its place. */
export function PaymentAccounts({ config }: { config: PublicConfig }) {
  return (
    <div className="flex flex-col gap-3">
      <Account logo="/payments/telebirr.png" method="Telebirr" label="Phone number" number={config.payment_telebirr_number} name={config.payment_account_name} />
      <Account logo="/payments/cbe.png" method="CBE (Commercial Bank of Ethiopia)" label="Account number" number={config.payment_cbe_account} name={config.payment_account_name} />
    </div>
  )
}

function Account({ logo, method, label, number, name }: { logo: string; method: string; label: string; number: string; name: string }) {
  const [logoMissing, setLogoMissing] = useState(false)
  const [copied, setCopied] = useState(false)

  async function copy() {
    try {
      await navigator.clipboard.writeText(number)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      // an old browser without clipboard access: the number is still on screen to type
    }
  }

  // stacked rows, not one line: a 13-digit account number and a Copy button do not fit beside the logo on a
  // 360px-wide phone
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-zinc-200 bg-white p-3">
      <div className="flex items-center gap-3">
        {logoMissing ? (
          <div className="flex size-12 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-xs font-bold text-zinc-600">
            {method.split(" ")[0]}
          </div>
        ) : (
          <img src={logo} alt={method} onError={() => setLogoMissing(true)} className="size-12 shrink-0 rounded-lg object-contain" />
        )}
        <div className="min-w-0">
          <p className="text-[15px] font-semibold text-zinc-900">{method}</p>
          <p className="text-sm text-zinc-600">{label}</p>
        </div>
      </div>
      <div className="flex items-center justify-between gap-2">
        <p className="min-w-0 text-xl font-bold tracking-wide break-all text-zinc-900 tabular-nums">{number}</p>
        <button
          type="button"
          onClick={copy}
          className="flex h-11 shrink-0 items-center gap-1.5 rounded-lg border border-zinc-300 px-3 text-sm font-medium text-zinc-800 hover:bg-zinc-50"
        >
          {copied ? <Check className="size-4 text-emerald-600" aria-hidden /> : <Copy className="size-4" aria-hidden />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <p className="text-[15px] text-zinc-700">
        Name: <span className="font-semibold text-zinc-900">{name}</span>
      </p>
    </div>
  )
}
