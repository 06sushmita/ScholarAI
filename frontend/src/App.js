import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { I18nProvider } from "@/i18n/I18nContext";
import ClerkAuthProvider from "@/components/auth/ClerkAuthProvider";
import { AuthBridge } from "@/hooks/useMe";
import { RequireAuth } from "@/components/auth/RequireAuth";
import MainLayout from "@/layouts/MainLayout";
import LandingPage from "@/pages/LandingPage";
import SystemStatusPage from "@/pages/SystemStatusPage";
import SourcePolicyPage from "@/pages/SourcePolicyPage";
import NotFoundPage from "@/pages/NotFoundPage";
import { SignInPage, SignUpPage } from "@/pages/AuthPages";
import ProfilePage from "@/pages/ProfilePage";
import SuggestionsPage from "@/pages/SuggestionsPage";
import DocumentsChecklistPage from "@/pages/DocumentsChecklistPage";
import SchemesPage from "@/pages/SchemesPage";
import SchemeDetailPage from "@/pages/SchemeDetailPage";
import AdminOverviewPage from "@/pages/admin/AdminOverviewPage";
import AdminDiscoveryPage from "@/pages/admin/AdminDiscoveryPage";
import AdminSchemesPage from "@/pages/admin/AdminSchemesPage";
import AdminExtractionPage from "@/pages/admin/AdminExtractionPage";
import AdminUsersPage from "@/pages/admin/AdminUsersPage";
import AdminProcessingPage from "@/pages/admin/AdminProcessingPage";
import AdminSchemeReviewPage from "@/pages/admin/AdminSchemeReviewPage";
import AdminRulesPage from "@/pages/admin/AdminRulesPage";
import AdminRuleDetailPage from "@/pages/admin/AdminRuleDetailPage";
import AdminVersionsPage from "@/pages/admin/AdminVersionsPage";
import AdminEligibilityPage from "@/pages/admin/AdminEligibilityPage";

function App() {
  return (
    <BrowserRouter>
      <I18nProvider>
        <ClerkAuthProvider>
          <AuthBridge />
          <Routes>
            <Route element={<MainLayout />}>
              <Route index element={<LandingPage />} />
              <Route path="status" element={<SystemStatusPage />} />
              <Route path="policy" element={<SourcePolicyPage />} />
              <Route path="login" element={<Navigate to="/sign-in" replace />} />
              <Route path="register" element={<Navigate to="/sign-up" replace />} />
              <Route path="sign-in/*" element={<SignInPage />} />
              <Route path="sign-up/*" element={<SignUpPage />} />
              <Route path="schemes" element={<SchemesPage />} />
              <Route path="schemes/:schemeId" element={<SchemeDetailPage />} />
              <Route path="profile" element={<RequireAuth role="student"><ProfilePage /></RequireAuth>} />
              <Route path="suggestions" element={<RequireAuth role="student"><SuggestionsPage /></RequireAuth>} />
              <Route path="documents-checklist" element={<RequireAuth role="student"><DocumentsChecklistPage /></RequireAuth>} />
              <Route path="admin" element={<RequireAuth role="admin"><AdminOverviewPage /></RequireAuth>} />
              <Route path="admin/discovery" element={<RequireAuth role="admin"><AdminDiscoveryPage /></RequireAuth>} />
              <Route path="admin/schemes" element={<RequireAuth role="admin"><AdminSchemesPage /></RequireAuth>} />
              <Route path="admin/extraction" element={<RequireAuth role="admin"><AdminExtractionPage /></RequireAuth>} />
              <Route path="admin/processing" element={<RequireAuth role="admin"><AdminProcessingPage /></RequireAuth>} />
              <Route path="admin/processing/:schemeId" element={<RequireAuth role="admin"><AdminSchemeReviewPage /></RequireAuth>} />
              <Route path="admin/rules" element={<RequireAuth role="admin"><AdminRulesPage /></RequireAuth>} />
              <Route path="admin/rules/:ruleId" element={<RequireAuth role="admin"><AdminRuleDetailPage /></RequireAuth>} />
              <Route path="admin/versions/:schemeId" element={<RequireAuth role="admin"><AdminVersionsPage /></RequireAuth>} />
              <Route path="admin/eligibility" element={<RequireAuth role="admin"><AdminEligibilityPage /></RequireAuth>} />
              <Route path="admin/users" element={<RequireAuth role="admin"><AdminUsersPage /></RequireAuth>} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </ClerkAuthProvider>
      </I18nProvider>
      <Toaster position="top-right" />
    </BrowserRouter>
  );
}

export default App;
