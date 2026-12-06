import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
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
import SchemesPage from "@/pages/SchemesPage";
import SchemeDetailPage from "@/pages/SchemeDetailPage";
import AdminSchemesPage from "@/pages/admin/AdminSchemesPage";
import AdminExtractionPage from "@/pages/admin/AdminExtractionPage";
import AdminUsersPage from "@/pages/admin/AdminUsersPage";
import AdminProcessingPage from "@/pages/admin/AdminProcessingPage";
import AdminSchemeReviewPage from "@/pages/admin/AdminSchemeReviewPage";
import AdminRulesPage from "@/pages/admin/AdminRulesPage";
import AdminRuleDetailPage from "@/pages/admin/AdminRuleDetailPage";
import AdminEligibilityPage from "@/pages/admin/AdminEligibilityPage";

function App() {
  return (
    <BrowserRouter>
      <ClerkAuthProvider>
        <AuthBridge />
        <Routes>
          <Route element={<MainLayout />}>
            <Route index element={<LandingPage />} />
            <Route path="status" element={<SystemStatusPage />} />
            <Route path="policy" element={<SourcePolicyPage />} />
            <Route path="sign-in/*" element={<SignInPage />} />
            <Route path="sign-up/*" element={<SignUpPage />} />
            <Route path="schemes" element={<SchemesPage />} />
            <Route path="schemes/:schemeId" element={<SchemeDetailPage />} />
            <Route path="profile" element={<RequireAuth role="student"><ProfilePage /></RequireAuth>} />
            <Route path="admin/schemes" element={<RequireAuth role="admin"><AdminSchemesPage /></RequireAuth>} />
            <Route path="admin/extraction" element={<RequireAuth role="admin"><AdminExtractionPage /></RequireAuth>} />
            <Route path="admin/processing" element={<RequireAuth role="admin"><AdminProcessingPage /></RequireAuth>} />
            <Route path="admin/processing/:schemeId" element={<RequireAuth role="admin"><AdminSchemeReviewPage /></RequireAuth>} />
            <Route path="admin/rules" element={<RequireAuth role="admin"><AdminRulesPage /></RequireAuth>} />
            <Route path="admin/rules/:ruleId" element={<RequireAuth role="admin"><AdminRuleDetailPage /></RequireAuth>} />
            <Route path="admin/eligibility" element={<RequireAuth role="admin"><AdminEligibilityPage /></RequireAuth>} />
            <Route path="admin/users" element={<RequireAuth role="admin"><AdminUsersPage /></RequireAuth>} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </ClerkAuthProvider>
      <Toaster position="top-right" />
    </BrowserRouter>
  );
}

export default App;
