import { useEffect, useRef, useState } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { BookMarked, Download, Lightbulb } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Card } from "../../components/ui/Card"
import { MathText } from "../../components/ui/MathText"
import { SubscribeCta } from "../../components/payments/SubscribeCta"
import { ErrorBanner, Spinner } from "../../components/ui/Primitives"
import { downloadElementAsPdf } from "../../lib/pdf"
import { errorMessage, isPaywallError, notes, type StudyNote, type StudyNoteSection } from "../../lib/api"
import { useEntitlement } from "../../lib/entitlement"
import { useStudyGrade } from "../../lib/studyGrade"

// Notes a student opened before cost nothing again (the server remembers them per grade, subject and topic).
// This device remembers them too, so the "uses 1 free use" question is asked only for a topic that is new here.
const OPENED_KEY = "esh_notes_opened"
function openedBefore(key: string): boolean {
  try {
    return (JSON.parse(localStorage.getItem(OPENED_KEY) ?? "[]") as string[]).includes(key)
  } catch {
    return false
  }
}
function rememberOpened(key: string) {
  try {
    const list = JSON.parse(localStorage.getItem(OPENED_KEY) ?? "[]") as string[]
    if (!list.includes(key)) localStorage.setItem(OPENED_KEY, JSON.stringify([...list, key].slice(-500)))
  } catch {
    // storage blocked: the question is just asked again next time
  }
}

function citationLine(citation: StudyNoteSection["citation"]): string | null {
  if (!citation) return null
  const parts = [citation.section, citation.page_start ? `page ${citation.page_start}` : null]
  const detail = parts.filter(Boolean).join(", ")
  return detail ? `${citation.textbook} - ${detail}` : citation.textbook
}

function SectionBlock({ section }: { section: StudyNoteSection }) {
  // "3.1" -> depth 1 (top-level), "3.1.2" -> depth 2 (sub-topic of the 3.1 above it)
  const depth = section.number.split(".").length - 1
  const isSub = depth >= 2
  return (
    <div className={isSub ? "ml-4 border-l-2 border-zinc-100 pl-4" : ""}>
      <p className={isSub ? "text-sm font-semibold text-zinc-800" : "text-base font-semibold text-zinc-900"}>
        <span className="mr-1.5 text-zinc-400">{section.number}</span>
        <MathText text={section.heading} />
      </p>
      {/* whitespace-pre-line: the notes put list items and solution steps on lines of their own */}
      <div className="mt-1 text-[15px] leading-relaxed whitespace-pre-line text-zinc-700">
        <MathText text={section.summary} />
      </div>
      {section.examples.map((example, i) => (
        <div key={i} className="mt-2 rounded-lg bg-emerald-50 p-3 text-[14px] leading-relaxed text-zinc-700">
          <p className="mb-1 text-sm font-semibold text-emerald-800">Example</p>
          <div className="whitespace-pre-line">
            <MathText text={example} />
          </div>
        </div>
      ))}
      {citationLine(section.citation) && (
        <p className="mt-1 flex items-start gap-1.5 text-sm text-zinc-600">
          <BookMarked className="mt-0.5 size-4 shrink-0" aria-hidden />
          From your textbook: {citationLine(section.citation)}
        </p>
      )}
    </div>
  )
}

function NoteContent({ note }: { note: StudyNote }) {
  return (
    <>
      <p className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
        <Lightbulb className="size-4 text-brand-600" aria-hidden /> Overview
      </p>
      <div className="text-[15px] leading-relaxed whitespace-pre-line text-zinc-700">
        <MathText text={note.overview} />
      </div>
      <div className="mt-4 flex flex-col gap-4">
        {note.sections.map((s) => (
          <SectionBlock key={s.number} section={s} />
        ))}
      </div>
    </>
  )
}

export function NotesDetailPage() {
  const { subject = "", unit = "" } = useParams()
  const { grade, link } = useStudyGrade()
  const navigate = useNavigate()
  const entitlement = useEntitlement()
  const noteKey = `${grade}:${subject}:${unit}`
  const freeLeft = entitlement ? entitlement.free_actions_quota - entitlement.free_actions_used : 0
  // a free student with free uses left is asked first for a topic not opened before; everyone else just loads
  const mustAsk = !!entitlement && !entitlement.has_active_subscription && freeLeft > 0 && !openedBefore(noteKey)
  const [agreed, setAgreed] = useState(false)
  const ready = entitlement !== undefined && (!mustAsk || agreed)
  const [note, setNote] = useState<StudyNote | null>(null)
  const [stage, setStage] = useState("Getting your notes ready...")
  const [error, setError] = useState<string | null>(null)
  const [paywallMessage, setPaywallMessage] = useState<string | null>(null)
  const [downloading, setDownloading] = useState(false)
  const printRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!ready) return
    setNote(null)
    setError(null)
    setPaywallMessage(null)
    setStage("Getting your notes ready...")
    notes
      .note(grade, subject, unit, setStage)
      .then((n) => {
        rememberOpened(`${grade}:${subject}:${unit}`)
        setNote(n)
      })
      .catch((e) => {
        if (isPaywallError(e)) setPaywallMessage(errorMessage(e))
        else setError(errorMessage(e))
      })
  }, [ready, grade, subject, unit])

  async function downloadPdf() {
    if (!printRef.current) return
    setDownloading(true)
    setError(null)
    try {
      await downloadElementAsPdf(printRef.current, `${subject}-${unit}.pdf`.replace(/\s+/g, "_"))
    } catch (e) {
      // Not a network call - errorMessage's ApiError handling doesn't apply, and its fallback
      // ("Couldn't reach the server") would be actively misleading for a client-side PDF failure.
      setError(e instanceof Error ? e.message : "Couldn't generate the PDF. Please try again.")
    } finally {
      setDownloading(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-xl font-semibold text-zinc-900">{unit}</h2>

      {entitlement !== undefined && mustAsk && !agreed && (
        <Card className="flex flex-col gap-3 p-4">
          <p className="text-[15px] leading-relaxed text-zinc-700">
            Making notes for a new topic uses 1 of your free uses. You have {freeLeft} left. Notes you opened before
            are free.
          </p>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => navigate(link(`/notes/${encodeURIComponent(subject)}`))}>
              Back
            </Button>
            <Button fullWidth onClick={() => setAgreed(true)}>
              Make notes
            </Button>
          </div>
        </Card>
      )}

      {error && <ErrorBanner message={error} />}
      {paywallMessage && <SubscribeCta message={paywallMessage} />}
      {ready && !note && !error && !paywallMessage && (
        <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3 text-sm text-zinc-600">
          <Spinner />
          {stage}
        </div>
      )}

      {note && (
        <>
          <Card className="flex flex-col gap-2 p-4">
            <NoteContent note={note} />
          </Card>

          <div className="flex flex-col gap-2">
            <Button
              fullWidth
              onClick={() => navigate(link(`/practice/${encodeURIComponent(subject)}/session`, { units: unit }))}
            >
              Practise this topic
            </Button>
            <Button variant="secondary" fullWidth onClick={downloadPdf} loading={downloading}>
              {!downloading && <Download className="size-4" aria-hidden />} {downloading ? "Preparing..." : "Save as PDF"}
            </Button>
            <p className="text-center text-sm text-zinc-600">Saving as PDF uses about 200 KB of data the first time.</p>
          </div>

          {/* Off-screen (not display:none - html2canvas needs a real layout to capture), fixed-width
              mirror of the same note content, used only as the source for downloadElementAsPdf - a
              dedicated print-friendly layout rather than capturing the interactive on-screen view
              itself (which has app chrome/nav this shouldn't include). */}
          <div className="pointer-events-none fixed top-0 left-[-9999px] w-[650px] bg-white p-6" ref={printRef}>
            <h1 className="mb-1 text-xl font-semibold text-zinc-900">{unit}</h1>
            <p className="mb-4 text-sm text-zinc-600">{subject.replace(/_/g, " ")}</p>
            <NoteContent note={note} />
          </div>
        </>
      )}
    </div>
  )
}
