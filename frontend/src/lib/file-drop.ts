import { useEffect, useState } from "react";

/** What happens to dropped files. Null: they are ignored, and the browser does not even report them. */
let take: ((files: File[]) => void) | null = null;
let onOver: ((isOver: boolean) => void) | null = null;

function hasFiles(event: DragEvent): event is DragEvent & {
  dataTransfer: DataTransfer;
} {
  // A text that is dragged into a field is not our concern.
  return event.dataTransfer?.types.includes("Files") ?? false;
}

function onDragOver(event: DragEvent) {
  if (!hasFiles(event)) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = take ? "copy" : "none";
  onOver?.(take !== null);
}

function onDragLeave(event: DragEvent) {
  // It also comes from every element that the mouse passes. Null: it left the window.
  if (event.relatedTarget === null) onOver?.(false);
}

function onDrop(event: DragEvent) {
  if (!hasFiles(event)) return;
  event.preventDefault();
  onOver?.(false);
  const files = Array.from(event.dataTransfer.files);
  if (files.length > 0) take?.(files);
}

/**
 * Keeps the browser from leaving the program to show a file that is dropped on it. Without a page
 * that takes files, nothing else happens.
 */
export function useNoFileInstead() {
  useEffect(() => {
    window.addEventListener("dragover", onDragOver);
    window.addEventListener("dragleave", onDragLeave);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("dragover", onDragOver);
      window.removeEventListener("dragleave", onDragLeave);
      window.removeEventListener("drop", onDrop);
    };
  }, []);
}

/**
 * Takes files that are dropped anywhere on the page, as long as it is shown. Returns whether files
 * are held over it.
 */
export function useDroppedFiles(onFiles: (files: File[]) => void) {
  const [isOver, setIsOver] = useState(false);
  useEffect(() => {
    take = onFiles;
    return () => {
      take = null;
    };
  }, [onFiles]);
  useEffect(() => {
    onOver = setIsOver;
    return () => {
      onOver = null;
    };
  }, []);
  return isOver;
}
