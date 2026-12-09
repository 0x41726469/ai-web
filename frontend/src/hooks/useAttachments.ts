import { useCallback, useEffect, useRef, useState, type DragEvent } from 'react';
import type { Attachment } from '../types/chat';
import {
  MAX_FILE_SIZE_BYTES,
  MAX_FILES_PER_REQUEST,
  MIN_FILE_SIZE_BYTES,
  processSingleFileWithProgress,
} from '../utils/fileAttachments';
import { makeId } from '../utils/id';

export function useAttachments() {
  const [pendingAttachments, setPendingAttachments] = useState<Attachment[]>([]);
  const [fileError, setFileError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const dragCounterRef = useRef(0);
  const pendingCountRef = useRef(0);

  useEffect(() => {
    pendingCountRef.current = pendingAttachments.length;
  }, [pendingAttachments.length]);

  const handleAddFiles = useCallback(async (files: File[]) => {
    if (files.length === 0) return;

    const rejected: string[] = [];
    const validFiles: File[] = [];
    let remainingSlots = Math.max(
      0,
      MAX_FILES_PER_REQUEST - pendingCountRef.current
    );

    for (const file of files) {
      const lowerName = file.name.toLowerCase();
      if (
        lowerName === '.env' ||
        lowerName.startsWith('.env.') ||
        lowerName.endsWith('.env')
      ) {
        rejected.push(
          `${file.name}: File environment (.env) tidak diizinkan untuk diunggah`
        );
      } else if (file.size < MIN_FILE_SIZE_BYTES) {
        rejected.push(`${file.name}: File kosong (0 byte, minimal 1 byte)`);
      } else if (file.size > MAX_FILE_SIZE_BYTES) {
        rejected.push(`${file.name}: Ukuran melebihi batas maksimal 5 MB`);
      } else if (remainingSlots <= 0) {
        rejected.push(
          `${file.name}: Maksimal ${MAX_FILES_PER_REQUEST} file per permintaan`
        );
      } else {
        remainingSlots -= 1;
        validFiles.push(file);
      }
    }

    setFileError(rejected.length > 0 ? rejected.join(' · ') : null);

    if (validFiles.length === 0) return;
    pendingCountRef.current += validFiles.length;

    const placeholders: Attachment[] = validFiles.map((file) => ({
      id: makeId(),
      name: file.name,
      type: file.type || 'application/octet-stream',
      size: file.size,
      uploadStatus: 'uploading',
      uploadProgress: 0,
      etaText: 'Menghitung...',
    }));

    setPendingAttachments((prev) => [...prev, ...placeholders]);

    await Promise.all(
      validFiles.map(async (file, idx) => {
        const id = placeholders[idx].id;
        try {
          const completed = await processSingleFileWithProgress(
            file,
            id,
            (patch) => {
              setPendingAttachments((prev) =>
                prev.map((att) =>
                  att.id === id ? { ...att, ...patch } : att
                )
              );
            }
          );
          setPendingAttachments((prev) =>
            prev.map((att) => (att.id === id ? completed : att))
          );
        } catch (err) {
          setPendingAttachments((prev) => prev.filter((att) => att.id !== id));
          setFileError(
            err instanceof Error
              ? `${file.name}: ${err.message}`
              : `${file.name}: Gagal membaca file`
          );
        }
      })
    );
  }, []);

  const handleRemoveAttachment = useCallback((id: string) => {
    setPendingAttachments((prev) => prev.filter((a) => a.id !== id));
  }, []);

  const handleDragEnter = useCallback((e: DragEvent<HTMLDivElement>) => {
    if (!e.dataTransfer?.types?.includes('Files')) return;
    e.preventDefault();
    e.stopPropagation();
    dragCounterRef.current += 1;
    setIsDragging(true);
  }, []);

  const handleDragOver = useCallback((e: DragEvent<HTMLDivElement>) => {
    if (!e.dataTransfer?.types?.includes('Files')) return;
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const handleDragLeave = useCallback((e: DragEvent<HTMLDivElement>) => {
    if (!e.dataTransfer?.types?.includes('Files')) return;
    e.preventDefault();
    e.stopPropagation();
    dragCounterRef.current = Math.max(0, dragCounterRef.current - 1);
    if (dragCounterRef.current === 0) {
      setIsDragging(false);
    }
  }, []);

  const handleDrop = useCallback(
    async (e: DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      e.stopPropagation();
      dragCounterRef.current = 0;
      setIsDragging(false);
      const files = Array.from(e.dataTransfer?.files ?? []);
      if (files.length > 0) {
        await handleAddFiles(files);
      }
    },
    [handleAddFiles]
  );

  return {
    pendingAttachments,
    setPendingAttachments,
    fileError,
    setFileError,
    isDragging,
    handleAddFiles,
    handleRemoveAttachment,
    handleDragEnter,
    handleDragOver,
    handleDragLeave,
    handleDrop,
  };
}
