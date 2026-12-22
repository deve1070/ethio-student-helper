import type { HTMLAttributes } from "react"
import clsx from "clsx"

// The colour of a card is chosen here by name, never by adding bg-/border- classes from outside: two Tailwind
// classes for the same property (bg-white and bg-amber-50) do not override each other by their order in className,
// so an outside colour could silently lose to the white default.
export type CardTone = "default" | "brand" | "accent" | "warning" | "danger" | "invite"

const TONES: Record<CardTone, string> = {
  default: "bg-white border-zinc-200/70",
  brand: "bg-brand-600 border-brand-600 text-white",
  accent: "bg-accent-400/10 border-accent-400/60",
  warning: "bg-amber-50 border-amber-200",
  danger: "bg-red-50/60 border-red-200",
  invite: "bg-gradient-to-br from-brand-50 to-white border-brand-200",
}

const HOVER: Record<CardTone, string> = {
  default: "hover:border-brand-300",
  brand: "hover:bg-brand-700",
  accent: "hover:border-accent-500",
  warning: "hover:border-amber-400",
  danger: "hover:border-red-300",
  invite: "hover:border-brand-300",
}

export function Card({ className, tone = "default", ...rest }: HTMLAttributes<HTMLDivElement> & { tone?: CardTone }) {
  return <div className={clsx("rounded-2xl border shadow-[var(--shadow-card)]", TONES[tone], className)} {...rest} />
}

export function CardButton({
  className,
  tone = "default",
  ...rest
}: HTMLAttributes<HTMLButtonElement> & { onClick?: () => void; tone?: CardTone }) {
  return (
    <button
      className={clsx(
        "w-full text-left rounded-2xl border shadow-[var(--shadow-card)]",
        TONES[tone],
        HOVER[tone],
        "transition-all hover:shadow-[var(--shadow-raised)] active:scale-[0.99]",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600",
        className,
      )}
      {...rest}
    />
  )
}
