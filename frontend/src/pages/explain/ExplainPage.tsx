import { useEffect, useState } from "react"
import clsx from "clsx"
import { BookMarked, Send } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { MathText } from "../../components/ui/MathText"
import { GradePicker } from "../../components/ui/GradePicker"
import { SubscribeCta } from "../../components/payments/SubscribeCta"
import { GetPremiumButton } from "../../components/promo/PromoButtons"
import { ErrorBanner, Field, Spinner } from "../../components/ui/Primitives"
import { useAuth } from "../../lib/auth"
import { errorMessage, explain, isPaywallError, practice, type Citation } from "../../lib/api"
import { useEntitlement } from "../../lib/entitlement"
import { subjectName } from "../../lib/examSections"
import { useStudyGrade } from "../../lib/studyGrade"

export function ExplainPage() {
  const { fullProfile } = useAuth()
  const { grade, setGrade } = useStudyGrade()
  const entitlement = useEntitlement()
  const [subject, setSubject] = useState("")
  const [subjectOptions, setSubjectOptions] = useState<string[] | null>(null)
  const [question, setQuestion] = useState("")
  const [loading, setLoading] = useState(false)
  const [stage, setStage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [paywallMessage, setPaywallMessage] = useState<string | null>(null)
  const [result, setResult] = useState<{ answer: string; citations: Citation[] } | null>(null)

  // Tappable subject buttons instead of a typed name: a typed "bio" or "Biology " searched the wrong book.
  // The student's first chosen subject is picked to start with.
  useEffect(() => {
    setSubjectOptions(null)
    practice
      .subjects(grade)
      .then((r) => {
        const names = r.subjects.map((s) => s.subject)
        setSubjectOptions(names)
        setSubject((cur) => (names.includes(cur) ? cur : fullProfile?.subjects_selected?.find((s) => names.includes(s)) ?? names[0] ?? ""))
      })
      .catch(() => setSubjectOptions([]))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the profile's subject order only picks the first one
  }, [grade])

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!subject) return
    setError(null)
    setPaywallMessage(null)
    setResult(null)
    setStage("Finding the answer in your textbooks...")
    setLoading(true)
    try {
      const res = await explain.ask(grade, subject, question, setStage)
      setResult(res)
    } catch (err) {
      if (isPaywallError(err)) setPaywallMessage(errorMessage(err))
      else setError(errorMessage(err))
    } finally {
      setLoading(false)
      setStage(null)
    }
  }

  const freeLeft = entitlement && !entitlement.has_active_subscription ? entitlement.free_actions_quota - entitlement.free_actions_used : null

  return (
    <div className="flex flex-col gap-5">
      {paywallMessage && <SubscribeCta message={paywallMessage} />}

      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        {error && <ErrorBanner message={error} />}

        <Field label="Your question" htmlFor="question">
          <textarea
            id="question"
            rows={4}
            className="w-full resize-none rounded-lg border border-zinc-300 bg-white p-3 text-base text-zinc-900 placeholder:text-zinc-500 focus:border-brand-500 focus:outline-2 focus:outline-brand-500/30"
            placeholder="For example: What is the difference between mitosis and meiosis?"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            required
          />
        </Field>

        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium text-zinc-700">Which subject?</p>
          {subjectOptions === null ? (
            <Spinner />
          ) : subjectOptions.length === 0 ? (
            <p className="text-sm text-zinc-600">{`No textbooks for Grade ${grade} yet. Try another grade.`}</p>
          ) : (
            <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Subject">
              {subjectOptions.map((s) => (
                <button
                  key={s}
                  type="button"
                  role="radio"
                  aria-checked={subject === s}
                  onClick={() => setSubject(s)}
                  className={clsx(
                    "h-11 rounded-full border px-4 text-sm font-medium capitalize transition-colors",
                    subject === s ? "border-brand-600 bg-brand-600 text-white" : "border-zinc-300 bg-white text-zinc-700 hover:bg-zinc-50",
                  )}
                >
                  {subjectName(s)}
                </button>
              ))}
            </div>
          )}
          <GradePicker grade={grade} onChange={setGrade} />
        </div>

        <Button type="submit" size="lg" loading={loading} disabled={!subject}>
          <Send className="size-4" aria-hidden />
          Ask
        </Button>
        {freeLeft !== null && freeLeft > 0 && (
          <GetPremiumButton hint={`You have ${freeLeft} of ${entitlement!.free_actions_quota} free uses left. Premium has no limit.`} />
        )}
      </form>

      {loading && (
        <Card className="flex items-center gap-3 p-4 text-sm text-zinc-600">
          <Spinner /> {stage}
        </Card>
      )}

      {result && (
        <Card className="flex flex-col gap-4 p-5">
          <div className="whitespace-pre-wrap text-[15px] leading-relaxed text-zinc-900">
            <MathText text={result.answer} />
          </div>
          {result.citations.length > 0 && (
            <div className="flex flex-col gap-2 border-t border-zinc-100 pt-4">
              <p className="flex items-center gap-1.5 text-sm font-semibold text-zinc-800">
                <BookMarked className="size-4" aria-hidden /> From your textbook
              </p>
              {result.citations.map((c, i) => (
                <p key={i} className="text-sm text-zinc-600">
                  {c.textbook} - {c.unit}
                  {c.page ? `, page ${c.page}` : ""}
                </p>
              ))}
            </div>
          )}
        </Card>
      )}
    </div>
  )
}
