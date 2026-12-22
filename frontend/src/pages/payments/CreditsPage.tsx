import { Check, Crown } from "lucide-react"
import { Card } from "../../components/ui/Card"
import { ErrorBanner, FullPageSpinner, ProgressBar } from "../../components/ui/Primitives"
import { ConnectTelegramBotButton, GetPremiumButton, JoinTelegramButton } from "../../components/promo/PromoButtons"
import { TRIAL_DAYS } from "../../lib/premium"
import { useAuth } from "../../lib/auth"
import { useEntitlement } from "../../lib/entitlement"
import { formatDate } from "../../lib/studyPlanTasks"
import { TelegramLogo } from "../../components/ui/icons/TelegramLogos"

// telegram: the line is about Telegram, so it shows the Telegram logo instead of the tick
const BENEFITS = [
  { text: "Unlimited answers from your textbooks" },
  { text: "Unlimited study notes for every topic" },
  { text: "Unlimited \"Explain more\" and questions about any exam question" },
  { text: "Join the evening practice group on Telegram", telegram: true },
]

export function CreditsPage() {
  const { fullProfile } = useAuth()
  const data = useEntitlement()

  if (data === null) return <ErrorBanner message="Couldn't load your plan. Check your internet and open this page again." />
  if (!data) return <FullPageSpinner />

  return (
    <div className="flex flex-col gap-4">
      <Card className="flex flex-col gap-4 p-5">
        <div className="flex items-center gap-3">
          <div className="flex size-12 shrink-0 items-center justify-center rounded-full bg-accent-400/20">
            <Crown className="size-6 text-accent-600" aria-hidden />
          </div>
          <div>
            <p className="text-lg font-semibold text-zinc-900">Premium</p>
            <p className="text-sm text-zinc-600">
              {data.has_active_subscription
                ? data.subscription_expires_at
                  ? `You have Premium until ${formatDate(data.subscription_expires_at.slice(0, 10))}.`
                  : "You have Premium."
                : "Pay once for one full year."}
            </p>
          </div>
        </div>
        <ul className="flex flex-col gap-2">
          {BENEFITS.map((b) => (
            <li key={b.text} className="flex items-start gap-2 text-[15px] text-zinc-800">
              {b.telegram ? (
                <TelegramLogo className="mt-0.5 size-5 shrink-0" />
              ) : (
                <Check className="mt-0.5 size-5 shrink-0 text-emerald-600" aria-hidden />
              )}{" "}
              {b.text}
            </li>
          ))}
        </ul>
      </Card>

      {data.has_active_subscription ? (
        <>
          <p className="text-[15px] text-zinc-700">Thank you for getting Premium. Everything above is open to you.</p>
          <JoinTelegramButton />
        </>
      ) : (
        <>
          <Card className="flex flex-col gap-2 p-4">
            <p className="text-[15px] text-zinc-800">
              Free plan: you have used {data.free_actions_used} of {data.free_actions_quota} free uses.
            </p>
            <ProgressBar value={(data.free_actions_used / data.free_actions_quota) * 100} />
            <p className="text-sm text-zinc-600">
              Asking a question, making notes for a new topic, "Explain more" and asking about an exam question each use
              one. Practising questions is always free.
            </p>
          </Card>

          <GetPremiumButton to="/subscribe" look="button" />

          {fullProfile && !fullProfile.telegram_linked && (
            <div className="flex flex-col gap-2">
              <p className="text-center text-sm text-zinc-600">{`Or try Premium free for ${TRIAL_DAYS} days: connect our Telegram bot.`}</p>
              <ConnectTelegramBotButton hint="New students get the free days once." />
            </div>
          )}
        </>
      )}
    </div>
  )
}
