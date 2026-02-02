import { Routes, Route, Navigate } from "react-router-dom";
import Header from "@/components/layout/Header";
import ChatPage from "@/components/chat/ChatPage";
import FilesPage from "@/components/files/FilesPage";
import DocumentsPage from "@/components/documents/DocumentsPage";

export default function App() {
  return (
    <div className="flex min-h-screen flex-col bg-gray-50">
      <Header />
      <main className="flex-1">
        <Routes>
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/files" element={<FilesPage />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="*" element={<Navigate to="/chat" replace />} />
        </Routes>
      </main>
    </div>
  );
}
