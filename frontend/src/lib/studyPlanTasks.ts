import type { StudyPlanTask } from "./api"
import { examPath } from "./examSections"

/** Shared by Dashboard.tsx's compact "today" widget and studyplan/StudyPlanPage.tsx's full week view -
 * both render the same task shape, just at different day indices. */
export function taskHref(subject: string | null, t: StudyPlanTask): string {
  if (t.kind === "ask") return "/explain"
  if (t.kind === "notes" && subject) {
    return t.unit ? `/notes/${encodeURIComponent(subject)}/${encodeURIComponent(t.unit)}` : `/notes/${encodeURIComponent(subject)}`
  }
  if (t.kind === "practice" && subject) {
    return t.unit ? `/practice/${encodeURIComponent(subject)}/session?units=${encodeURIComponent(t.unit)}` : `/practice/${encodeURIComponent(subject)}`
  }
  if (t.kind === "esslce" && subject) {  // the plan prepares for the national exam, so it opens the national exams section
    const params = new URLSearchParams({ mode: "practice" })
    if (t.unit) params.set("unit", t.unit)
    else if (t.skill) params.set("skill", t.skill)
    return t.unit || t.skill ? `${examPath("national", subject)}/session?${params.toString()}` : examPath("national", subject)
  }
  return "/"
}

/** Today's date as YYYY-MM-DD on the phone's own calendar. toISOString() would give the UTC date, which in Ethiopia
 * (UTC+3) is still yesterday between midnight and 03:00. */
export function todayIso(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
}

/** "2027-06-15" -> "15 June 2027" */
export function formatDate(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })
}
