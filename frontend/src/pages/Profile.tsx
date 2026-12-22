import { type ReactNode } from "react"
import { Link } from "react-router-dom"
import {
  BarChart3,
  Calendar,
  Check,
  ChevronRight,
  Clock,
  Heart,
  LogOut,
  Pencil,
  Wallet,
} from "lucide-react"
import { Button } from "../components/ui/Button"
import { Card } from "../components/ui/Card"
import { InstallAppCard } from "../components/ui/InstallAppCard"
import { BotLogo, TelegramLogo } from "../components/ui/icons/TelegramLogos"
import { OfficialSources } from "../components/ui/OfficialSources"
import { ReferralCard } from "../components/profile/ReferralCard"
import { BotTipsSwitch, SchoolPicker } from "../components/profile/SettingsRows"
import { ConnectTelegramBotButton, GetPremiumButton } from "../components/promo/PromoButtons"
import { useAuth } from "../lib/auth"
import { useEntitlement } from "../lib/entitlement"

function daysUntil(dateStr: string): number {
  const ms = new Date(dateStr + "T00:00:00").getTime() - new Date().setHours(0, 0, 0, 0)
  return Math.round(ms / 86_400_000)
}

const GOAL_LABELS: Record<number, string> = { 30: "30 minutes", 60: "1 hour", 120: "2 hours", 180: "3+ hours" }
const STREAM_LABELS = { natural_science: "Natural Science", social_science: "Social Science" } as const

export function ProfilePage() {
  const { logout, gradeLevel, fullProfile } = useAuth()
  const entitlement = useEntitlement()
  const subscribed = entitlement ? entitlement.has_active_subscription : null

  const p = fullProfile
  const initial = (p?.full_name || p?.email || p?.phone_number || "S").trim().charAt(0).toUpperCase()
  const setupChips = [
    p?.exam_date && {
      icon: Calendar,
      text: daysUntil(p.exam_date) >= 0 ? `${daysUntil(p.exam_date)} days to go` : "Exam date has passed",
    },
    p?.daily_goal_minutes && { icon: Clock, text: (GOAL_LABELS[p.daily_goal_minutes] ?? `${p.daily_goal_minutes} minutes`) + " / day" },
    p?.subjects_selected?.length && { icon: Check, text: `${p.subjects_selected.length} subjects` },
  ].filter(Boolean) as { icon: typeof Calendar; text: string }[]

  return (
    <div className="flex flex-col gap-5">
      <Card className="flex flex-col gap-4 p-4">
        <div className="flex items-center gap-3.5">
          <div className="flex size-14 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-400 to-brand-700 text-xl font-semibold text-white">
            {initial}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate font-semibold text-zinc-900">{p?.full_name || "Student"}</p>
            <p className="truncate text-sm text-zinc-600">
              {`Grade ${gradeLevel}`}
              {p?.stream && ` · ${STREAM_LABELS[p.stream]}`}
            </p>
          </div>
        </div>
        {setupChips.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {setupChips.map((c) => (
              <span key={c.text} className="flex items-center gap-1.5 rounded-full bg-zinc-50 px-3 py-1.5 text-sm text-zinc-700 ring-1 ring-zinc-200">
                <c.icon className="size-3.5 text-brand-600" aria-hidden /> {c.text}
              </span>
            ))}
          </div>
        )}
        <Link
          to="/onboarding?edit=1"
          className="flex h-11 items-center justify-center gap-1.5 rounded-lg border border-zinc-300 text-[15px] font-medium text-zinc-800 hover:bg-zinc-50"
        >
          <Pencil className="size-4" aria-hidden /> Edit my details
        </Link>
      </Card>

      <Section title="Your account">
        <Row
          to="/subscription"
          icon={Wallet}
          label="Premium"
          value={subscribed === null ? undefined : subscribed ? "Active" : "Free"}
          valueTone={subscribed ? "good" : undefined}
        />
        {subscribed === false && (
          <div className="px-3 py-3">
            <GetPremiumButton />
          </div>
        )}
        <Row to="/progress" icon={BarChart3} label="Progress" />
        {p?.telegram_bot_url &&
          (p.telegram_linked ? (
            <Row icon={BotLogo} label="Telegram bot" value="Connected" valueTone="good" />
          ) : (
            <div className="px-3 py-3">
              <ConnectTelegramBotButton />
            </div>
          ))}
        {p?.telegram_channel_url && (
          <Row href={p.telegram_channel_url} icon={TelegramLogo} label="Get help" hint="Message us on our Telegram channel." />
        )}
      </Section>

      {p?.referral_code && <ReferralCard code={p.referral_code} inviteLink={p.invite_link} />}

      {p && (p.telegram_channel_url || p.telegram_bot_url) && (
        <Section title="Community">
          {p.telegram_channel_url && (
            <Row href={p.telegram_channel_url} icon={TelegramLogo} label="Our Telegram channel" hint="News, exam tips and announcements." />
          )}
          {/* The server sends the group link only to Premium students. The group lets in only accounts with the bot
              linked, so a Premium student without the bot is told to connect it first. */}
          {p.private_group_url ? (
            p.telegram_linked ? (
              <Row href={p.private_group_url} icon={TelegramLogo} label="Evening practice group" hint="Answer the same questions as other students every evening." />
            ) : (
              <Row icon={TelegramLogo} label="Evening practice group" hint="Connect the Telegram bot above first, so we can let you in." />
            )
          ) : (
            subscribed === false && (
              <Row to="/subscription" icon={TelegramLogo} label="Evening practice group (Premium)" hint="Premium students practise together every evening." />
            )
          )}
        </Section>
      )}

      <Section title="Settings">
        <SchoolPicker />
        <BotTipsSwitch />
      </Section>

      <InstallAppCard />

      <OfficialSources />

      <Button variant="secondary" onClick={logout}>
        <LogOut className="size-4" aria-hidden /> Log out
      </Button>

      <Link to="/delete-account" className="flex h-11 items-center justify-center text-sm font-medium text-red-700 hover:text-red-800">
        Delete account
      </Link>

      <p className="flex items-center justify-center gap-1.5 pb-2 text-xs text-zinc-500">
        Ethiopian Student Helper · Made with <Heart className="size-3 fill-current text-rose-400" aria-hidden />{" "}
        by Dawit and Betsinat
      </p>
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="px-1 text-sm font-semibold text-zinc-700">{title}</h2>
      <Card className="flex flex-col divide-y divide-zinc-100 overflow-hidden">{children}</Card>
    </section>
  )
}

const VALUE_TONES = { good: "text-emerald-700", action: "text-brand-700" } as const

function Row({
  icon: Icon,
  label,
  hint,
  value,
  valueTone,
  to,
  href,
  onClick,
}: {
  icon: typeof Wallet | typeof TelegramLogo
  label: string
  hint?: string
  value?: string
  valueTone?: keyof typeof VALUE_TONES
  to?: string
  href?: string
  onClick?: () => void
}) {
  const body = (
    <>
      <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-brand-50">
        <Icon className="size-4.5 text-brand-700" aria-hidden />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[15px] font-medium text-zinc-900">{label}</span>
        {hint && <span className="block text-sm text-zinc-600">{hint}</span>}
      </span>
      {value && <span className={`shrink-0 text-sm font-medium ${valueTone ? VALUE_TONES[valueTone] : "text-zinc-600"}`}>{value}</span>}
      {(to || href || onClick) && <ChevronRight className="size-5 shrink-0 text-zinc-400" aria-hidden />}
    </>
  )
  const cls = "flex min-h-14 w-full items-center gap-3 px-4 py-3 text-left transition-colors"
  if (to) return <Link to={to} className={`${cls} hover:bg-zinc-50`}>{body}</Link>
  if (href)
    return (
      <a href={href} target="_blank" rel="noreferrer" className={`${cls} hover:bg-zinc-50`}>
        {body}
      </a>
    )
  if (onClick)
    return (
      <button onClick={onClick} className={`${cls} hover:bg-zinc-50`}>
        {body}
      </button>
    )
  return <div className={cls}>{body}</div>
}
