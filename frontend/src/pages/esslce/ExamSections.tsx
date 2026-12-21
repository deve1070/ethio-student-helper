import { useNavigate } from "react-router-dom"
import { ChevronRight, ClipboardList, FlaskConical, GraduationCap, type LucideIcon } from "lucide-react"
import { CardButton } from "../../components/ui/Card"
import type { ExamKind } from "../../lib/api"
import { EXAM_SECTION_ORDER, EXAM_SECTIONS, examPath } from "../../lib/examSections"

const ICONS: Record<ExamKind, LucideIcon> = { national: GraduationCap, model: ClipboardList, pilot: FlaskConical }

/** The phone's "Exams" tab: one card per section. */
export function ExamSectionsPage() {
  const navigate = useNavigate()
  return (
    <div className="flex flex-col gap-2.5">
      {EXAM_SECTION_ORDER.map((kind) => {
        const Icon = ICONS[kind]
        return (
          <CardButton
            key={kind}
            onClick={() => navigate(examPath(kind))}
            className="flex items-center gap-3 p-4"
          >
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-700">
              <Icon className="size-5" aria-hidden />
            </span>
            <div className="flex-1">
              <p className="font-medium text-zinc-900">{EXAM_SECTIONS[kind].label}</p>
              <p className="text-sm text-zinc-500">{EXAM_SECTIONS[kind].description}</p>
            </div>
            <ChevronRight className="size-5 text-zinc-300" aria-hidden />
          </CardButton>
        )
      })}
    </div>
  )
}
