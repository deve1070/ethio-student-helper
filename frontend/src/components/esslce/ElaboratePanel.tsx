import { useState } from "react"
import { BookMarked, Lightbulb } from "lucide-react"
import { Button } from "../ui/Button"
import { Card } from "../ui/Card"
import { MathText } from "../ui/MathText"
import { SubscribeCta } from "../payments/SubscribeCta"
import { Spinner } from "../ui/Primitives"
import { errorMessage, esslce, isPaywallError, type EsslceElaboration } from "../../lib/api"
import { useDelayedStatus } from "../../lib/useDelayedStatus"

export function ElaboratePanel({ questionId }: { questionId: number }) {
  const [state, setState] = useState<"idle" | "loading" | "error" | "paywall" | "done">("idle")
  const [data, setData] = useState<EsslceElaboration | null>(null)
  const [error, setError] = useState("")
  const loadingLabel = useDelayedStatus(state === "loading", "Working it out...", "Still working on it...")

  async function load() {
    setState("loading")
    try {
      const res = await esslce.elaborate(questionId)
      setData(res)
      setState("done")
    } catch (e) {
      if (isPaywallError(e)) {
        setError(errorMessage(e))
        setState("paywall")
      } else {
        setError(errorMessage(e))
        setState("error")
      }
    }
  }

  if (state === "idle") {
    return (
      <Button variant="secondary" size="sm" onClick={load}>
        <Lightbulb className="size-4" aria-hidden /> Explain more
      </Button>
    )
  }

  return (
    <Card className="flex flex-col gap-3 p-4">
      <p className="flex items-center gap-1.5 text-[15px] font-semibold text-zinc-900">
        <Lightbulb className="size-4 text-accent-600" aria-hidden /> More explanation
      </p>
      {state === "loading" && (
        <div className="flex items-center gap-2 text-sm text-zinc-600">
          <Spinner /> {loadingLabel}
        </div>
      )}
      {state === "error" && <p className="text-sm text-red-600">{error}</p>}
      {state === "paywall" && <SubscribeCta message={error} />}
      {state === "done" && data && (
        <>
          <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-zinc-700">
            <MathText text={data.content} />
          </p>
          {data.citation && (
            <p className="flex items-start gap-1.5 text-sm text-zinc-600">
              <BookMarked className="mt-0.5 size-4 shrink-0" aria-hidden />
              From your textbook: {data.citation.textbook}, Grade {data.citation.grade}
              {data.citation.unit_or_chapter ? ` - ${data.citation.unit_or_chapter}` : ""}
              {data.citation.section ? ` - ${data.citation.section}` : ""}
              {data.citation.page_start ? `, page ${data.citation.page_start}` : ""}
            </p>
          )}
        </>
      )}
    </Card>
  )
}
