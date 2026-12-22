import { useNavigate } from "react-router-dom"
import { Crown } from "lucide-react"
import { Button } from "../ui/Button"
import { Card } from "../ui/Card"
import { ConnectTelegramBotButton } from "../promo/PromoButtons"
import { premiumLabel, TRIAL_DAYS } from "../../lib/premium"
import { usePublicConfig } from "../../lib/publicConfig"

/** Shown instead of a plain ErrorBanner whenever a gated feature's call fails with the paywall's 402 (see
 * lib/apiAuth.ts's isPaywallError). Every call site passes that 402's own detail.message through, so the exact
 * "N of 8 used" wording always matches the backend. The button is always shown here, not hidden while the plan
 * loads like GetPremiumButton: a student who reaches the paywall has no Premium. */
export function SubscribeCta({ message }: { message: string }) {
  const navigate = useNavigate()
  const price = usePublicConfig()?.subscription_price_etb
  return (
    <Card className="flex flex-col items-center gap-3 p-5 text-center">
      <div className="flex size-12 items-center justify-center rounded-full bg-accent-400/20">
        <Crown className="size-6 text-accent-600" aria-hidden />
      </div>
      <p className="text-[15px] leading-relaxed text-zinc-700">{message}</p>
      <Button size="lg" fullWidth onClick={() => navigate("/subscribe")}>
        <Crown className="size-5" aria-hidden /> {premiumLabel(price)}
      </Button>
      <p className="text-sm text-zinc-600">Pay once with Telebirr or CBE. No automatic charges.</p>
      <div className="w-full text-left">
        <ConnectTelegramBotButton hint={`Or try free for ${TRIAL_DAYS} days with our Telegram bot. New students get this once.`} />
      </div>
    </Card>
  )
}
