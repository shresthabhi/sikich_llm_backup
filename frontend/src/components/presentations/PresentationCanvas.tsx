import { useEffect, useCallback } from "react";
import { usePresentationStore } from "@/stores/presentationStore";
import { deckSlidePreviewUrl, deckDownloadUrl } from "@/api/presentations";

export default function PresentationCanvas() {
  const { deck, deckId, activeSlideIndex, setActiveSlideIndex, closeCanvas,
          affectedSlides, previewVersion } =
    usePresentationStore();

  if (!deck || !deckId) return null;

  const totalSlides = deck.slides.length;
  const currentSlide = deck.slides[activeSlideIndex];

  const goPrev = useCallback(() => {
    if (activeSlideIndex > 0) setActiveSlideIndex(activeSlideIndex - 1);
  }, [activeSlideIndex, setActiveSlideIndex]);
  const goNext = useCallback(() => {
    if (activeSlideIndex < totalSlides - 1)
      setActiveSlideIndex(activeSlideIndex + 1);
  }, [activeSlideIndex, totalSlides, setActiveSlideIndex]);

  // Arrow key navigation
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft") goPrev();
      if (e.key === "ArrowRight") goNext();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [goPrev, goNext]);

  return (
    <div className="flex h-full flex-col bg-gray-900">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-gray-700 px-4 py-2">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-white">
            {deck.template_name}
          </h2>
          <span className="rounded bg-gray-700 px-1.5 py-0.5 text-[10px] text-gray-300">
            {totalSlides} slides
          </span>
        </div>
        <div className="flex items-center gap-2">
          <a
            href={deckDownloadUrl(deckId)}
            download
            className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-blue-700"
          >
            <svg
              className="h-3.5 w-3.5"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
              />
            </svg>
            Download
          </a>
          <button
            onClick={closeCanvas}
            className="rounded p-1 text-gray-400 transition-colors hover:bg-gray-700 hover:text-white"
            title="Close canvas"
          >
            <svg
              className="h-4 w-4"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M6 18L18 6M6 6l12 12"
              />
            </svg>
          </button>
        </div>
      </div>

      {/* Slide strip */}
      <div className="flex gap-2 overflow-x-auto border-b border-gray-700 px-4 py-2 scrollbar-thin">
        {deck.slides.map((slide, i) => (
          <button
            key={i}
            onClick={() => setActiveSlideIndex(i)}
            className={`group relative flex-shrink-0 rounded border-2 transition-all ${
              i === activeSlideIndex
                ? "border-blue-500 ring-1 ring-blue-400"
                : affectedSlides.includes(i)
                  ? "border-green-400 ring-1 ring-green-400/50"
                  : "border-gray-600 hover:border-gray-400"
            }`}
            style={{ width: 96 }}
            title={slide.display_name}
          >
            <div className="aspect-[16/9] w-full overflow-hidden rounded-sm bg-gray-800">
              <img
                src={`${deckSlidePreviewUrl(deckId, i)}?v=${previewVersion}`}
                alt={`Slide ${i + 1}`}
                className="h-full w-full object-cover"
                loading="lazy"
                onError={(e) => {
                  (e.target as HTMLImageElement).style.display = "none";
                }}
              />
            </div>
            <span className="absolute bottom-0 left-0 rounded-tr bg-black/60 px-1 py-0.5 text-[9px] text-gray-300">
              {i + 1}
            </span>
            {affectedSlides.includes(i) && (
              <span className="absolute top-0 right-0 rounded-bl bg-green-500 px-1 py-0.5 text-[8px] font-bold text-white">
                Updated
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Main preview */}
      <div className="flex flex-1 items-center justify-center overflow-hidden p-4">
        <div className="relative w-full max-w-2xl">
          <div className="aspect-[16/9] w-full overflow-hidden rounded-lg bg-gray-800 shadow-2xl">
            <img
              src={`${deckSlidePreviewUrl(deckId, activeSlideIndex)}?v=${previewVersion}`}
              alt={`Slide ${activeSlideIndex + 1}`}
              className="h-full w-full object-contain"
              key={`${deckId}-${activeSlideIndex}-${previewVersion}`}
            />
          </div>
          {currentSlide && (
            <div className="mt-2 text-center">
              <p className="text-xs font-medium text-gray-300">
                {currentSlide.display_name}
              </p>
              {currentSlide.content_preview && (
                <p className="mt-0.5 text-[10px] text-gray-500 line-clamp-2">
                  {currentSlide.content_preview}
                </p>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Navigation */}
      <div className="flex items-center justify-center gap-4 border-t border-gray-700 px-4 py-3">
        <button
          onClick={goPrev}
          disabled={activeSlideIndex === 0}
          className="rounded-md p-1.5 text-gray-400 transition-colors hover:bg-gray-700 hover:text-white disabled:opacity-30 disabled:cursor-not-allowed"
        >
          <svg
            className="h-5 w-5"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M15 19l-7-7 7-7"
            />
          </svg>
        </button>
        <span className="text-xs text-gray-400">
          {activeSlideIndex + 1} / {totalSlides}
        </span>
        <button
          onClick={goNext}
          disabled={activeSlideIndex === totalSlides - 1}
          className="rounded-md p-1.5 text-gray-400 transition-colors hover:bg-gray-700 hover:text-white disabled:opacity-30 disabled:cursor-not-allowed"
        >
          <svg
            className="h-5 w-5"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M9 5l7 7-7 7"
            />
          </svg>
        </button>
      </div>
    </div>
  );
}
