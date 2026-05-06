import { useState } from "react";
import { usePresentationStore } from "@/stores/presentationStore";
import PresentationChat from "./PresentationChat";
import PresentationCanvas from "./PresentationCanvas";
import TemplateManager from "./TemplateManager";

export default function PresentationPage() {
  const canvasOpen = usePresentationStore((s) => s.canvasOpen);
  const [templateManagerOpen, setTemplateManagerOpen] = useState(false);

  return (
    <>
      {/* Template Manager slide-over */}
      <TemplateManager
        open={templateManagerOpen}
        onClose={() => setTemplateManagerOpen(false)}
      />

      <div className="flex h-[calc(100vh-3.5rem)] overflow-hidden">
        {/* Chat panel */}
        <div
          className={`flex-shrink-0 transition-all duration-300 ease-in-out ${
            canvasOpen ? "w-[45%]" : "w-full"
          }`}
        >
          <div
            className={`mx-auto h-full transition-all duration-300 ${
              canvasOpen ? "max-w-none" : "max-w-3xl"
            }`}
          >
            <PresentationChat
              onOpenTemplateManager={() => setTemplateManagerOpen(true)}
            />
          </div>
        </div>

        {/* Canvas panel */}
        <div
          className={`flex-shrink-0 border-l border-gray-200 transition-all duration-300 ease-in-out overflow-hidden ${
            canvasOpen ? "w-[55%]" : "w-0"
          }`}
        >
          {canvasOpen && <PresentationCanvas />}
        </div>
      </div>
    </>
  );
}
