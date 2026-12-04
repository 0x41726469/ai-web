import type { Attachment, AttachmentCategory } from '../types/chat';

export const MIN_FILE_SIZE_BYTES = 1; // Minimal 1 byte (tolak file kosong 0 B)
export const MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024; // Maksimal 5 MB per file
export const MAX_FILES_PER_REQUEST = 5; // Maksimal 5 file per permintaan

const IMAGE_EXTENSIONS = new Set(['png', 'jpg', 'jpeg', 'webp']);
const IMAGE_MIME_TYPES = new Set([
  'image/png',
  'image/jpeg',
  'image/jpg',
  'image/webp',
]);

const CODE_EXTENSIONS = new Set([
  'py',
  'ts',
  'tsx',
  'js',
  'jsx',
  'mjs',
  'cjs',
  'html',
  'css',
  'scss',
  'sql',
  'sh',
  'bash',
  'ps1',
  'bat',
  'cmd',
  'rsc',
  'conf',
  'cfg',
  'ini',
  'yaml',
  'yml',
  'toml',
  'json',
  'xml',
  'go',
  'rs',
  'c',
  'cpp',
  'h',
  'hpp',
  'java',
  'kt',
  'php',
  'rb',
]);

const DOCUMENT_EXTENSIONS = new Set([
  'log',
  'txt',
  'md',
  'markdown',
  'csv',
  'tsv',
  'pdf',
  'doc',
  'docx',
  'xlsx',
  'rtf',
  '0',
  '1',
  '2',
  '3',
  '4',
  '5',
  '6',
  '7',
  '8',
  '9',
]);

export function detectCategory(file: File): AttachmentCategory {
  const ext = file.name.split('.').pop()?.toLowerCase() ?? '';
  if (
    IMAGE_EXTENSIONS.has(ext) ||
    IMAGE_MIME_TYPES.has(file.type.toLowerCase())
  ) {
    return 'image';
  }
  if (CODE_EXTENSIONS.has(ext)) {
    return 'code';
  }
  if (
    DOCUMENT_EXTENSIONS.has(ext) ||
    file.name.toLowerCase().includes('messages') ||
    file.name.toLowerCase().includes('syslog')
  ) {
    return 'document';
  }
  return 'general';
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatEta(
  loaded: number,
  total: number,
  startedAtMs: number
): string {
  if (loaded <= 0 || total <= loaded) return '< 1 dtk';
  const elapsedSec = Math.max(0.05, (performance.now() - startedAtMs) / 1000);
  const speed = loaded / elapsedSec;
  if (speed <= 0) return 'Menghitung...';
  const remainingSec = Math.ceil((total - loaded) / speed);
  if (remainingSec <= 1) return '< 1 dtk';
  return `~${remainingSec} dtk`;
}

/**
 * Seluruh file lampiran dibaca seragam menggunakan FileReader.readAsDataURL() (Base64)
 * tanpa readAsText()/file.text() di browser; ekstraksi PDF/DOCX/XLSX dilakukan di backend.
 */
export async function processSingleFileWithProgress(
  file: File,
  id: string,
  onProgress: (patch: Partial<Attachment>) => void
): Promise<Attachment> {
  const category = detectCategory(file);
  const startedAt = performance.now();

  return new Promise<Attachment>((resolve, reject) => {
    const reader = new FileReader();
    reader.onprogress = (e) => {
      if (!e.lengthComputable) return;
      const safeTotal = e.total > 0 ? e.total : file.size;
      const pct = Math.min(99, Math.round((e.loaded / safeTotal) * 100));
      onProgress({
        uploadStatus: 'uploading',
        uploadProgress: pct,
        etaText: formatEta(e.loaded, safeTotal, startedAt),
      });
    };
    reader.onload = () => {
      const dataUrl = String(reader.result ?? '');
      const base64Data = dataUrl.includes(',') ? dataUrl.split(',')[1] : dataUrl;
      resolve({
        id,
        name: file.name,
        type: file.type || 'application/octet-stream',
        size: file.size,
        category,
        ...(category === 'image' ? { previewUrl: dataUrl } : {}),
        base64Data,
        uploadStatus: 'ready',
        uploadProgress: 100,
      });
    };
    reader.onerror = () => reject(new Error('Gagal membaca file'));
    reader.readAsDataURL(file);
  });
}
