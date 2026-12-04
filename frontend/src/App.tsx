import { Navigate, Route, Routes } from 'react-router'
import { RedirectIfSignedIn, RequireAuth, RequireCapability } from './auth/guards'
import { AppShell } from './components/app/AppShell'
import { PublicLayout } from './components/public/PublicLayout'
import AcceptInvitePage from './pages/AcceptInvitePage'
import { AdminLayout } from './pages/admin/AdminLayout'
import SmeDirectoryPage from './pages/admin/SmeDirectoryPage'
import RedistributePage from './pages/admin/RedistributePage'
import { OverviewPage } from './pages/admin/OverviewPage'
import { ProgressPage } from './pages/admin/ProgressPage'
import AdminReportsPage from './pages/admin/ReportsPage'
import StudentsPage from './pages/admin/StudentsPage'
import UnitDetailPage from './pages/admin/UnitDetailPage'
import UnitsPage from './pages/admin/UnitsPage'
import EvaluatePage from './pages/EvaluatePage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import GovernorDashboardPage from './pages/governor/DashboardPage'
import SignOffPage from './pages/governor/SignOffPage'
import UnitReviewPage from './pages/governor/UnitReviewPage'
import GovernorProfilePage from './pages/governor/ProfilePage'
import AnalyticsPage from './pages/governor/AnalyticsPage'
import AuditPage from './pages/governor/AuditPage'
import ReportRequestsPage from './pages/governor/ReportRequestsPage'
import WorkloadPage from './pages/governor/WorkloadPage'
import LandingPage from './pages/LandingPage'
import RecoverPage from './pages/RecoverPage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import MyAssignmentsPage from './pages/sme/MyAssignmentsPage'
import PaperEditorPage from './pages/sme/PaperEditorPage'
import PapersPage from './pages/sme/PapersPage'
import ProfilePage from './pages/sme/ProfilePage'
import QuestionEditorPage from './pages/sme/QuestionEditorPage'
import QuestionListPage from './pages/sme/QuestionListPage'
import QuestionsPage from './pages/sme/QuestionsPage'
import ReportsPage from './pages/sme/ReportsPage'
import SchemaEditorPage from './pages/sme/SchemaEditorPage'
import SchemasPage from './pages/sme/SchemasPage'
import StudentListPage from './pages/sme/StudentListPage'
import VerifyEmailPage from './pages/VerifyEmailPage'

/**
 * Public pages (MainLogin.html look) and the signed-in app (project_idea.html look).
 * Links in emails: /verify-email, /reset-password, /accept-invite (all `?token=`).
 */
export default function App() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route element={<RedirectIfSignedIn />}>
          <Route index element={<LandingPage />} />
          <Route path="forgot-password" element={<ForgotPasswordPage />} />
          <Route path="recover" element={<RecoverPage />} />
        </Route>
        <Route path="reset-password" element={<ResetPasswordPage />} />
        <Route path="verify-email" element={<VerifyEmailPage />} />
        <Route path="accept-invite" element={<AcceptInvitePage />} />
      </Route>

      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          {/* Each persona sees what its capabilities open (D177); the server checks again. */}
          {/* The SME portal (P31, D215); the older screens below render in its frame. */}
          <Route element={<RequireCapability capability="view_own_work" />}>
            <Route path="sme">
              <Route index element={<MyAssignmentsPage />} />
              <Route path="units/:unitId" element={<StudentListPage />} />
              <Route path="units/:unitId/booklets/:bookletId" element={<QuestionListPage />} />
              <Route path="papers" element={<PapersPage />} />
              <Route path="papers/:blueprintId" element={<PaperEditorPage />} />
              <Route path="questions" element={<QuestionsPage />} />
              <Route path="questions/new" element={<QuestionEditorPage />} />
              <Route path="questions/:questionId" element={<QuestionEditorPage />} />
              <Route path="schemas" element={<SchemasPage />} />
              <Route path="schemas/:blueprintId" element={<SchemaEditorPage />} />
              <Route path="schema" element={<Navigate to="/sme/schemas" replace />} />
              <Route path="profile" element={<ProfilePage />} />
              <Route path="reports" element={<ReportsPage />} />
              <Route path="*" element={<Navigate to="/sme" replace />} />
            </Route>
          </Route>
          <Route element={<RequireCapability capability="author_content" />}>
            {/* The older Schema Designer went in P34 and the Q&A DB page in P35 (D215). */}
            <Route path="schema" element={<Navigate to="/sme/papers" replace />} />
            <Route path="qna" element={<Navigate to="/sme/questions" replace />} />
          </Route>
          <Route element={<RequireCapability capability="evaluate" />}>
            <Route path="evaluate" element={<EvaluatePage />} />
          </Route>
          <Route element={<RequireCapability capability="manage_smes" />}>
            <Route path="admin" element={<AdminLayout />}>
              <Route index element={<OverviewPage />} />
              <Route path="smes" element={<SmeDirectoryPage />} />
              <Route path="upload" element={<UnitsPage />} />
              <Route path="upload/units/:unitId" element={<UnitDetailPage />} />
              <Route path="upload/students" element={<StudentsPage />} />
              <Route path="progress" element={<ProgressPage />} />
              <Route path="redistribute" element={<RedistributePage />} />
              <Route path="reports" element={<AdminReportsPage />} />
              <Route path="*" element={<Navigate to="/admin" replace />} />
            </Route>
          </Route>
          {/* The Governor portal (Stage H, P39, D247); Sign-off and the unit review since P40;
              Analytics and SME Workload since P41; the audit log P42; report requests P43. */}
          <Route element={<RequireCapability capability="view_marks" />}>
            <Route path="governor">
              <Route index element={<GovernorDashboardPage />} />
              <Route path="units" element={<SignOffPage />} />
              <Route path="units/:unitId" element={<UnitReviewPage />} />
              <Route path="analytics" element={<AnalyticsPage />} />
              <Route path="workload" element={<WorkloadPage />} />
              <Route path="audit" element={<AuditPage />} />
              <Route path="reports" element={<ReportRequestsPage />} />
              <Route path="profile" element={<GovernorProfilePage />} />
              <Route path="*" element={<Navigate to="/governor" replace />} />
            </Route>
          </Route>
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
