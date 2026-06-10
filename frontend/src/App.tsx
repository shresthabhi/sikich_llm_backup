import { Routes, Route, Navigate } from "react-router-dom";
import Header from "@/components/layout/Header";
import ChatPage from "@/components/chat/ChatPage";
import FilesPage from "@/components/files/FilesPage";
import DocumentsPage from "@/components/documents/DocumentsPage";
import ExplorerPage from "@/components/graph/ExplorerPage";
import AnonymizationPage from "@/components/anonymization/AnonymizationPage";
import PresentationPage from "@/components/presentations/PresentationPage";
import TemplatesPage from "@/components/templates/TemplatesPage";
import TemplateGeneratePage from "@/components/templates/TemplateGeneratePage";
import IngestionPage from "@/components/ingestion/IngestionPage";
import { ToastProvider } from "@/components/ui/Toast";

export default function App() {
  return (
    <ToastProvider>
      <div className="flex min-h-screen flex-col bg-gray-50">
        <Header />
        <main className="flex-1">
          <Routes>
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/files" element={<FilesPage />} />
            <Route path="/ingestion" element={<IngestionPage />} />
            <Route path="/explorer" element={<ExplorerPage />} />
            <Route path="/documents" element={<DocumentsPage />} />
            <Route path="/anonymization" element={<AnonymizationPage />} />
            <Route path="/presentations" element={<PresentationPage />} />
            <Route path="/templates" element={<TemplatesPage />} />
            <Route path="/templates/:templateId/generate" element={<TemplateGeneratePage />} />
            <Route path="*" element={<Navigate to="/chat" replace />} />
          </Routes>
        </main>
      </div>
    </ToastProvider>
  );
}
