// The real Telegram logo and the bot picture (public/brand/). Every place that talks about Telegram shows the logo
// and every place that talks about the bot shows the bot picture, so a student who does not read the text still
// sees where a button goes. They take className like a lucide icon, so they can be passed wherever an icon is.
type LogoProps = { className?: string; "aria-hidden"?: boolean | "true" | "false" }

export function TelegramLogo({ className }: LogoProps) {
  return <img src="/brand/telegram.svg" alt="" aria-hidden className={className} />
}

export function BotLogo({ className }: LogoProps) {
  return <img src="/brand/telegram-bot.png" alt="" aria-hidden className={className} />
}
