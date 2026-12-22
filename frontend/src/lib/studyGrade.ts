import { useSearchParams } from "react-router-dom"
import { useAuth } from "./auth"

export const GRADES = [9, 10, 11, 12]

/** The grade a textbook page shows. It is the student's own grade from their profile, unless they picked another
 * one on this page: that choice is kept in the address (?grade=11) and carried to the pages opened from it, so it
 * never changes the grade that Home, the study plan or the profile use. The real grade changes only from Profile. */
export function useStudyGrade() {
  const { gradeLevel } = useAuth()
  const [params, setParams] = useSearchParams()
  const asked = Number(params.get("grade"))
  const grade = GRADES.includes(asked) ? asked : gradeLevel

  function setGrade(g: number) {
    setParams(
      (cur) => {
        const next = new URLSearchParams(cur)
        if (g === gradeLevel) next.delete("grade")
        else next.set("grade", String(g))
        return next
      },
      { replace: true },
    )
  }

  /** `path` with `extra` as its query, plus the picked grade when it is not the student's own. */
  function link(path: string, extra: Record<string, string> = {}): string {
    const query = new URLSearchParams(extra)
    if (grade !== gradeLevel) query.set("grade", String(grade))
    const qs = query.toString()
    return qs ? `${path}?${qs}` : path
  }

  return { grade, setGrade, link, isOwnGrade: grade === gradeLevel }
}
