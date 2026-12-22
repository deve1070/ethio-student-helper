import { useEffect, useRef, useState, type ReactNode } from "react"
import { useNavigate } from "react-router-dom"
import clsx from "clsx"
import { ArrowRight, CheckCircle2, ChevronDown, RefreshCw } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { EmptyState, ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { SourceSwitch } from "../../components/ui/SourceSwitch"
import { OptionList } from "../../components/question/OptionList"
import { WhyWrongNote } from "../../components/question/WhyWrongNote"
import { PrintedIssueNote } from "../../components/question/PrintedIssueNote"
import { ReadingPassage } from "../../components/esslce/ReadingPassage"
import { MathText } from "../../components/ui/MathText"
import { useAuth } from "../../lib/auth"
import { errorMessage, esslce, practice, type EsslceMistake, type PracticeMistake } from "../../lib/api"
import { examPath, subjectName } from "../../lib/examSections"
import { firstSubject, type Source } from "../../lib/sources"

const LETTERS = "ABCD"

export function MistakesPage() {
  const { gradeLevel, fullProfile } = useAuth()
  const navigate = useNavigate()

  // null until we know where to start: the exam section and subject with questions due for review, if any
  const [source, setSource] = useState<Source | null>(null)
  const preferredSubject = useRef<string | null>(null)
  const [subjects, setSubjects] = useState<string[] | null>(null)
  const [subject, setSubject] = useState<string | null>(null)
  const [subjectsError, setSubjectsError] = useState<string | null>(null)

  const [practiceMistakes, setPracticeMistakes] = useState<PracticeMistake[] | null>(null)
  const [esslceMistakes, setEsslceMistakes] = useState<EsslceMistake[] | null>(null)
  const [dataError, setDataError] = useState<string | null>(null)

  useEffect(() => {
    esslce
      .reviewCount()
      .then((r) => {
        preferredSubject.current = r.subjects[0]?.subject ?? null
        setSource(r.subjects[0]?.kind ?? "practice")
      })
      .catch(() => setSource("practice"))
  }, [])

  useEffect(() => {
    if (!source) return
    setSubjects(null)
    setSubject(null)
    setSubjectsError(null)
    setPracticeMistakes(null)
    setEsslceMistakes(null)
    const request = source === "practice" ? practice.subjects(gradeLevel) : esslce.subjects(source)
    request
      .then((r) => {
        const names = r.subjects.map((s) => s.subject)
        setSubjects(names)
        const preferred = preferredSubject.current
        preferredSubject.current = null
        setSubject(preferred && names.includes(preferred) ? preferred : firstSubject(names, fullProfile?.subjects_selected))
      })
      .catch((e) => setSubjectsError(errorMessage(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the profile's subject order only picks the first one shown
  }, [source, gradeLevel])

  useEffect(() => {
    if (!subject || !source) return
    setDataError(null)
    setPracticeMistakes(null)
    setEsslceMistakes(null)
    const request =
      source === "practice" ? practice.mistakes(gradeLevel, subject) : esslce.mistakes(source, subject)
    request
      .then((r) => {
        if (source === "practice") setPracticeMistakes(r as PracticeMistake[])
        else setEsslceMistakes(r as EsslceMistake[])
      })
      .catch((e) => setDataError(errorMessage(e)))
  }, [source, subject, gradeLevel])

  function practicePath(unit: string | null, skill?: string | null): string {
    if (!subject || !source) return "/"
    if (source === "practice") {
      return unit
        ? `/practice/${encodeURIComponent(subject)}/session?units=${encodeURIComponent(unit)}`
        : `/practice/${encodeURIComponent(subject)}/session`
    }
    const params = new URLSearchParams({ mode: "practice" })
    if (unit) params.set("unit", unit)
    else if (skill) params.set("skill", skill)
    else params.set("incorrectOnly", "1")
    return `${examPath(source, subject)}/session?${params.toString()}`
  }

  function startPractising() {
    if (!subject || !source) return
    navigate(source === "practice" ? `/practice/${encodeURIComponent(subject)}/session` : `${examPath(source, subject)}/session?mode=practice`)
  }

  const items = source === "practice" ? practiceMistakes : esslceMistakes

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[15px] text-zinc-700">Questions you got wrong. Look at them again, then try similar ones.</p>
      {source && <SourceSwitch value={source} onChange={setSource} />}

      {subjectsError && <ErrorBanner message={subjectsError} />}
      {(!source || (!subjects && !subjectsError)) && <FullPageSpinner />}

      {subjects && subjects.length === 0 && (
        <EmptyState icon={CheckCircle2} title="Nothing here yet" description="There are no questions in this part yet." />
      )}

      {subjects && subjects.length > 0 && (
        <>
          <label className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-zinc-700">Subject</span>
            <select
              value={subject ?? ""}
              onChange={(e) => setSubject(e.target.value)}
              className="h-12 w-full rounded-lg border border-zinc-300 bg-white px-3 text-base capitalize text-zinc-900 focus:border-brand-500 focus:outline-2 focus:outline-brand-500/30"
            >
              {subjects.map((s) => (
                <option key={s} value={s}>
                  {subjectName(s)}
                </option>
              ))}
            </select>
          </label>

          {dataError && <ErrorBanner message={dataError} />}
          {!dataError && items === null && <FullPageSpinner />}

          {items && items.length === 0 && (
            <EmptyState
              icon={CheckCircle2}
              title="No mistakes here yet"
              description="When you get a question wrong, it comes here so you can practise it again."
              action={<Button onClick={startPractising}>Start practising</Button>}
            />
          )}

          {items && items.length > 0 && (
            <div className="flex flex-col gap-3">
              {source === "practice" &&
                (practiceMistakes ?? []).map((m) => (
                  <MistakeCard
                    key={m.question_id}
                    preview={m.question}
                    chosen={m.chosen_index}
                    correct={[m.correct_index]}
                    onTryAgain={() => navigate(practicePath(m.unit))}
                  >
                    <div className="text-[15px] leading-relaxed text-zinc-900">
                      <MathText text={m.question} />
                    </div>
                    <OptionList options={m.options} selected={m.chosen_index} correctIndices={[m.correct_index]} onSelect={() => {}} disabled />
                    {m.explanation && (
                      <p className="text-[15px] leading-relaxed text-zinc-700">
                        <MathText text={m.explanation} />
                      </p>
                    )}
                    <WhyWrongNote
                      key={`${m.question_id}-${m.chosen_index}`}
                      chosenIndex={m.chosen_index}
                      initial={m.why_wrong}
                      load={() => practice.whyWrong(m.question_id, m.chosen_index)}
                      autoLoad={false}
                    />
                  </MistakeCard>
                ))}
              {source !== "practice" &&
                (esslceMistakes ?? []).map((m) => (
                  <MistakeCard
                    key={m.question_id}
                    preview={m.stem}
                    chosen={m.chosen_index}
                    correct={m.correct_indices}
                    onTryAgain={() => navigate(practicePath(m.unit, m.skill))}
                  >
                    {m.section && (
                      <p className="rounded-lg bg-amber-50 p-3 text-sm leading-relaxed text-amber-900">
                        <MathText text={m.section} />
                      </p>
                    )}
                    {m.passage_text && <ReadingPassage title={m.passage_title} text={m.passage_text} />}
                    <p className="text-sm text-zinc-600">
                      {m.paper_title}
                      {m.booklet_code ? ` · Booklet ${m.booklet_code}` : ""}
                    </p>
                    <div className="whitespace-pre-line text-[15px] leading-relaxed text-zinc-900">
                      <span className="mr-1.5 text-zinc-500">{m.item_no}.</span>
                      <MathText text={m.stem} />
                    </div>
                    <OptionList options={m.options} selected={m.chosen_index} correctIndices={m.correct_indices} onSelect={() => {}} disabled />
                    {m.answer_note && <PrintedIssueNote note={m.answer_note} />}
                    {m.explanation && (
                      <p className="text-[15px] leading-relaxed text-zinc-700">
                        <MathText text={m.explanation} />
                      </p>
                    )}
                    {!m.answer_note && (
                      <WhyWrongNote
                        key={`${m.question_id}-${m.chosen_index}`}
                        chosenIndex={m.chosen_index}
                        initial={m.why_wrong}
                        load={() => esslce.whyWrong(m.question_id, m.chosen_index)}
                        autoLoad={false}
                      />
                    )}
                  </MistakeCard>
                ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}

/** One mistake, closed to two lines ("Your answer: B · Right answer: C") so a list of them fits a phone screen;
 * tapping it opens the whole question. */
function MistakeCard({
  preview,
  chosen,
  correct,
  onTryAgain,
  children,
}: {
  preview: string
  chosen: number
  correct: number[]
  onTryAgain: () => void
  children: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const right = correct.length > 0 ? correct.map((i) => LETTERS[i] ?? "?").join(" or ") : "none of the options"
  return (
    <Card className="overflow-hidden">
      <button onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex w-full items-start gap-3 p-4 text-left">
        <span className="min-w-0 flex-1">
          {!open && (
            <span className="line-clamp-2 block text-[15px] leading-snug text-zinc-900">
              <MathText text={preview} />
            </span>
          )}
          <span className={clsx("block text-sm", open ? "font-medium text-zinc-800" : "mt-1 text-zinc-600")}>
            Your answer: <span className="font-semibold text-red-700">{LETTERS[chosen] ?? "?"}</span> · Right answer:{" "}
            <span className="font-semibold text-emerald-700">{right}</span>
          </span>
        </span>
        <ChevronDown className={clsx("mt-0.5 size-5 shrink-0 text-zinc-400 transition-transform", open && "rotate-180")} aria-hidden />
      </button>
      {open && (
        <div className="flex flex-col gap-3 border-t border-zinc-100 p-4">
          {children}
          <Button size="sm" variant="secondary" onClick={onTryAgain}>
            <RefreshCw className="size-4" aria-hidden /> Try a similar question <ArrowRight className="size-4" aria-hidden />
          </Button>
        </div>
      )}
    </Card>
  )
}
