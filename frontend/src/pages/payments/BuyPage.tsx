import { useEffect, useRef, useState } from "react"
import { useNavigate } from "react-router-dom"
import { Camera, CheckCircle2, Clock, ImageIcon, X } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { ErrorBanner, Field, TextInput } from "../../components/ui/Primitives"
import { errorMessage, payments } from "../../lib/api"
import { usePublicConfig } from "../../lib/publicConfig"
import { PaymentAccounts } from "../../components/payments/PaymentAccounts"
import { ConnectTelegramBotButton, JoinTelegramButton } from "../../components/promo/PromoButtons"
import { useAuth } from "../../lib/auth"
import { TelegramLogo } from "../../components/ui/icons/TelegramLogos"

/** One numbered step of paying, in its own card. */
function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <Card className="flex flex-col gap-3 p-4">
      <p className="flex items-center gap-2.5 text-base font-semibold text-zinc-900">
        <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-brand-600 text-[15px] font-bold text-white">{n}</span>
        {title}
      </p>
      {children}
    </Card>
  )
}

export function BuyPage() {
  const navigate = useNavigate()
  const config = usePublicConfig()
  const { fullProfile } = useAuth()
  const [transactionId, setTransactionId] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<{ status: "completed" | "pending"; message: string } | null>(null)
  // Two inputs: the camera one carries capture="environment", which opens the camera directly; the
  // other has no capture, so the phone offers its gallery and files (where a receipt screenshot is).
  const cameraInput = useRef<HTMLInputElement>(null)
  const galleryInput = useRef<HTMLInputElement>(null)
  const [preview, setPreview] = useState<string | null>(null)

  useEffect(() => {
    if (!file) {
      setPreview(null)
      return
    }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  function pick(e: React.ChangeEvent<HTMLInputElement>) {
    setFile(e.target.files?.[0] ?? null)
    e.target.value = "" // picking the same photo again still fires onChange
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!file) return
    setError(null)
    setLoading(true)
    try {
      const res = await payments.submitReceipt(transactionId, file)
      setResult({ status: res.status, message: res.message })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  if (result) {
    const linked = !!fullProfile?.telegram_linked
    return (
      <div className="flex flex-col items-center gap-4 py-8 text-center">
        <div
          className={
            "flex size-14 items-center justify-center rounded-full " +
            (result.status === "completed" ? "bg-emerald-100" : "bg-amber-100")
          }
        >
          {result.status === "completed" ? (
            <CheckCircle2 className="size-7 text-emerald-700" aria-hidden />
          ) : (
            <Clock className="size-7 text-amber-700" aria-hidden />
          )}
        </div>
        {result.status === "completed" ? (
          <p className="max-w-sm text-[15px] text-zinc-700">{result.message}</p>
        ) : (
          <p className="max-w-sm text-[15px] leading-relaxed text-zinc-700">
            We got your receipt. We usually check it within a few hours.{" "}
            {linked
              ? <>We will send you a message on <TelegramLogo className="inline size-5 align-text-bottom" /> Telegram when Premium is on.</>
              : "When Premium is on, you will see it on the Premium page."}
          </p>
        )}
        {result.status === "pending" && !linked && (
          <div className="w-full text-left">
            <ConnectTelegramBotButton hint="Connect Telegram to get a message when Premium is on." />
          </div>
        )}
        <Button onClick={() => navigate("/")}>Back to studying</Button>
      </div>
    )
  }

  const price = config ? `${config.subscription_price_etb} Birr` : null

  return (
    <div className="flex flex-col gap-4">
      <Step n={1} title={price ? `Send ${price}` : "Send the money"}>
        {config ? (
          <>
            <p className="text-[15px] text-zinc-700">
              Send {price} with Telebirr or CBE to one of these. Check that the name is the same before you confirm.
              One payment gives you Premium for one full year.
            </p>
            <PaymentAccounts config={config} />
          </>
        ) : (
          <p className="text-sm text-zinc-600">Loading payment details...</p>
        )}
      </Step>

      <Step n={2} title="Find the transaction ID">
        <ul className="flex list-disc flex-col gap-1.5 pl-5 text-[15px] leading-relaxed text-zinc-700">
          <li>
            <span className="font-medium text-zinc-900">Telebirr:</span> after paying, you get an SMS. The transaction
            number is a code of letters and numbers, like <span className="font-mono font-semibold">CK12AB34CD</span>.
          </li>
          <li>
            <span className="font-medium text-zinc-900">CBE:</span> the SMS or the receipt has a reference number. It
            usually starts with <span className="font-mono font-semibold">FT</span>.
          </li>
        </ul>
        <p className="text-sm text-zinc-600">Take a screenshot of the SMS or the receipt. You need it in step 3.</p>
      </Step>

      <Step n={3} title="Send us your receipt">
        <form onSubmit={submit} className="flex flex-col gap-4">
          {error && <ErrorBanner message={error} />}
          <Field label="Transaction ID (from the SMS or receipt)" htmlFor="txId">
            <TextInput
              id="txId"
              autoCapitalize="characters"
              autoComplete="off"
              value={transactionId}
              onChange={(e) => setTransactionId(e.target.value)}
              required
            />
          </Field>

          <Field label="Photo or screenshot of the receipt" htmlFor="receiptGallery">
            {preview ? (
              <div className="relative overflow-hidden rounded-lg border border-zinc-200 bg-zinc-50">
                <img src={preview} alt="Selected receipt" className="max-h-72 w-full object-contain" />
                <button
                  type="button"
                  onClick={() => setFile(null)}
                  aria-label="Remove photo"
                  className="absolute top-1 right-1 flex size-11 items-center justify-center rounded-full bg-black/60 text-white"
                >
                  <X className="size-5" aria-hidden />
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => galleryInput.current?.click()}
                  className="flex h-28 flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-zinc-400 text-[15px] text-zinc-700 hover:border-brand-400 hover:text-brand-700"
                >
                  <ImageIcon className="size-6" aria-hidden />
                  Choose a screenshot
                </button>
                <button
                  type="button"
                  onClick={() => cameraInput.current?.click()}
                  className="flex h-28 flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-zinc-400 text-[15px] text-zinc-700 hover:border-brand-400 hover:text-brand-700"
                >
                  <Camera className="size-6" aria-hidden />
                  Take a photo
                </button>
              </div>
            )}
            <input ref={galleryInput} id="receiptGallery" type="file" accept="image/*" className="hidden" onChange={pick} />
            <input ref={cameraInput} type="file" accept="image/*" capture="environment" className="hidden" onChange={pick} />
          </Field>

          <Button type="submit" size="lg" fullWidth loading={loading} disabled={!file || !transactionId}>
            Send receipt
          </Button>
        </form>
      </Step>

      <JoinTelegramButton purpose="help" hint="Problem paying? Message us on Telegram." />
    </div>
  )
}
