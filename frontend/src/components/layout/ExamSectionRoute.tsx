import { Navigate, Outlet, useParams } from "react-router-dom"
import { isExamKind } from "../../lib/examSections"

/** Route wrapper for /exams/:kind/*: an unknown kind goes back to the list of sections. */
export function ExamSectionRoute() {
  const { kind } = useParams()
  return isExamKind(kind) ? <Outlet /> : <Navigate to="/exams" replace />
}
