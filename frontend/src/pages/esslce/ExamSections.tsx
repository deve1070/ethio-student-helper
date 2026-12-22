import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { ChevronRight, ClipboardList, FlaskConical, GraduationCap } from "lucide-react"
import { CardButton } from "../../components/ui/Card"
import { OfficialSources } from "../../components/ui/OfficialSources"
import { EmptyState, ErrorBanner, FullPageSpinner } from "../../components/ui/Primitives"
import { errorMessage, esslce } from "../../lib/api"
import { EXAM_SECTIONS, examPath, subjectName } from "../../lib/examSections"

/** The Exams tab. Most students want the real national exams, so their subjects are listed straight away; model
 * and pilot exams are two smaller cards under them. */
export function ExamSectionsPage() {
  const navigate = useNavigate()
  const [subjects, setSubjects] = useState<{ subject: string; questions: number }[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    esslce
      .subjects("national")
      .then((r) => setSubjects(r.subjects))
      .catch((e) => setError(errorMessage(e)))
  }, [])

  return (
    <div className="flex flex-col gap-2.5">
      <h2 className="text-xl font-semibold text-zinc-900">{EXAM_SECTIONS.national.label}</h2>
      <p className="mb-1 text-[15px] text-zinc-700">{EXAM_SECTIONS.national.description} Choose a subject.</p>

      {error && <ErrorBanner message={error} />}
      {!subjects && !error && <FullPageSpinner />}
      {subjects && subjects.length === 0 && (
        <EmptyState icon={GraduationCap} title="No national exams ready yet" description="Try the model exams below." />
      )}
      {subjects?.map((s) => (
        <CardButton
          key={s.subject}
          onClick={() => navigate(examPath("national", s.subject))}
          className="flex items-center justify-between p-4"
        >
          <div>
            <p className="font-medium capitalize text-zinc-900">{subjectName(s.subject)}</p>
            <p className="text-sm text-zinc-600">{s.questions} questions</p>
          </div>
          <ChevronRight className="size-5 text-zinc-400" aria-hidden />
        </CardButton>
      ))}

      <h3 className="mt-4 text-[15px] font-semibold text-zinc-900">More practice exams</h3>
      <div className="grid grid-cols-2 gap-2.5">
        {(["model", "pilot"] as const).map((kind) => {
          const Icon = kind === "model" ? ClipboardList : FlaskConical
          return (
            <CardButton key={kind} onClick={() => navigate(examPath(kind))} className="flex flex-col items-start gap-2 p-3.5">
              <span className="grid size-9 place-items-center rounded-xl bg-brand-50 text-brand-700">
                <Icon className="size-5" aria-hidden />
              </span>
              <span className="font-medium text-zinc-900">{EXAM_SECTIONS[kind].label}</span>
              <span className="text-sm text-zinc-600">{EXAM_SECTIONS[kind].description}</span>
            </CardButton>
          )
        })}
      </div>

      <OfficialSources />
    </div>
  )
}
