import type { ExamKind } from "./api"

// Textbook questions, or one exam section: exam kinds are never mixed (docs/dev_plans/exam_kind_sections.md).
// Used by the switch at the top of My mistakes and Progress.
export type Source = "practice" | ExamKind
export const SOURCES: Source[] = ["practice", "national", "model", "pilot"]
export const SOURCE_LABELS: Record<Source, string> = { practice: "Textbook", national: "National", model: "Model", pilot: "Pilot" }

/** The subject to show first: the student's first chosen subject when the list has it, otherwise the first one. */
export function firstSubject(names: string[], chosen: string[] | null | undefined): string | null {
  return chosen?.find((s) => names.includes(s)) ?? names[0] ?? null
}
