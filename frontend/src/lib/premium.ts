/** Days of free Premium that linking the Telegram bot starts (backend settings.TRIAL_DAYS, growth/trial.py). */
export const TRIAL_DAYS = 7

/** The words on every Get Premium button. */
export function premiumLabel(price: number | undefined): string {
  return price ? `Get Premium: ${price} Birr a year` : "Get Premium"
}
