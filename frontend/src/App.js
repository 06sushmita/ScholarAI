import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import MainLayout from "@/layouts/MainLayout";
import LandingPage from "@/pages/LandingPage";
import SystemStatusPage from "@/pages/SystemStatusPage";
import SourcePolicyPage from "@/pages/SourcePolicyPage";
import NotFoundPage from "@/pages/NotFoundPage";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<MainLayout />}>
          <Route index element={<LandingPage />} />
          <Route path="status" element={<SystemStatusPage />} />
          <Route path="policy" element={<SourcePolicyPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
      <Toaster position="top-right" />
    </BrowserRouter>
  );
}

export default App;
