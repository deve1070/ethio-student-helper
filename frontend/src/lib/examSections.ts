import { useParams } from "react-router-dom"
import type { ExamKind } from "./api"

// National exams (ESSLCE), model exams and pilot exams each have their own section of the app, and every request a
// section makes names its kind, so the three are never mixed (docs/dev_plans/exam_kind_sections.md).
export const EXAM_SECTION_ORDER: ExamKind[] = ["national", "model", "pilot"]

export const EXAM_SECTIONS: Record<ExamKind, { label: string; description: string }> = {
  national: {
    label: "National exams",
    description: "Real Grade 12 national exams from past years.",
  },
  model: {
    label: "Model exams",
    description: "Practice exams made by schools and education offices, in the same style as the national exam.",
  },
  pilot: {
    label: "Pilot exams",
    description: "Practice exams the exam agency gave before the real national exam.",
  },
}

export function isExamKind(value: string | undefined | null): value is ExamKind {
  return value === "national" || value === "model" || value === "pilot"
}

/** The path of a section page: the section's subject list, or a page of one subject in it. */
export function examPath(kind: ExamKind, subject?: string, rest = ""): string {
  return `/exams/${kind}` + (subject ? `/${encodeURIComponent(subject)}` : "") + rest
}

/** The section of the current page. Only valid inside <ExamSectionRoute>, which has already checked the kind. */
export function useExamKind(): ExamKind {
  const { kind } = useParams()
  return kind as ExamKind
}

/** "scholastic_aptitude_test" -> "scholastic aptitude test"; shown with the CSS capitalize class. */
export function subjectName(subject: string): string {
  return subject.replace(/_/g, " ")
}
