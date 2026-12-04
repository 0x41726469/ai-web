import {
  ArrowUp,
  Brain,
  CheckCircle2,
  FileText,
  Globe,
  Paperclip,
  Square,
  X,
} from 'lucide-react';
import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type ClipboardEvent,
  type KeyboardEvent,
} from 'react';
import { getTranslations } from '../i18n/translations';
import type { Attachment, LanguageOption } from '../types/chat';
import { formatFileSize } from '../utils/fileAttachments';

interface ComposerProps {
  language: LanguageOption;
  attachments: Attachment[];
  fileError?: string | null;
  onDismissFileError?: () => void;
  onAddFiles: (files: File[]) => void;
  onRemoveAttachment: (id: string) => void;
  onSend: (text: string, attachments: Attachment[]) => void;
  onStop: () => void;
  isGenerating: boolean;
  deepThink: boolean;
  onToggleDeepThink: () => void;
  webSearch: boolean;
  onToggleWebSearch: () => void;
}

export function Composer({
  language,
  attachments,
  fileError,
  onDismissFileError,
  onAddFiles,
  onRemoveAttachment,
  onSend,
  onStop,
  isGenerating,
  deepThink,
  onToggleDeepThink,
  webSearch,
  onToggleWebSearch,
}: ComposerProps) {
  const t = getTranslations(language).composer;
  const [text, setText] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 176)}px`;
  }, [text]);

  const hasUploadingFiles = attachments.some(
    (a) => a.uploadStatus === 'uploading'
  );
  const hasContent = text.trim().length > 0 || attachments.length > 0;
  const canSend = hasContent && !hasUploadingFiles;

  const handleSubmit = () => {
    if (isGenerating || hasUploadingFiles) return;
    const trimmed = text.trim();
    if (!trimmed && attachments.length === 0) return;

    onSend(trimmed, attachments);
    setText('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleFiles = (e: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    if (files.length === 0) return;
    onAddFiles(files);
    e.target.value = '';
  };

  const handlePaste = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    const pastedFiles = Array.from(e.clipboardData.files ?? []);
    if (pastedFiles.length > 0) {
      e.preventDefault();
      onAddFiles(pastedFiles);
    }
  };

  return (
    <div className="mx-auto w-full max-w-3xl px-4 pt-2 pb-4">
      <div className="composer-glow-shell">
        <div className="composer-glow-inner p-3">
        {fileError && (
          <div className="mb-2 flex items-center justify-between gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-1.5 text-[12px] text-red-400">
            <span>{fileError}</span>
            {onDismissFileError && (
              <button
                type="button"
                onClick={onDismissFileError}
                className="text-red-300 hover:text-white"
              >
                <X className="h-3.5 w-3.5" strokeWidth={1.5} />
              </button>
            )}
          </div>
        )}
        {/* Attachments Preview */}
        {attachments.length > 0 && (
          <div className="mb-2 flex flex-wrap gap-2 px-1">
            {attachments.map((att) => (
              <div
                key={att.id}
                style={{
                  backgroundColor: 'var(--bg-raised)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="relative flex items-center gap-2 rounded-lg border p-1.5 pr-7 text-[12px]"
              >
                {att.previewUrl ? (
                  <img
                    src={att.previewUrl}
                    alt={att.name}
                    className="h-9 w-9 rounded object-cover"
                  />
                ) : (
                  <div className="flex h-9 w-9 items-center justify-center rounded bg-[var(--bg-card)]">
                    <FileText
                      className="h-4 w-4 text-[var(--text-muted)]"
                      strokeWidth={1.5}
                    />
                  </div>
                )}
                <div className="min-w-0">
                  <div className="max-w-36 truncate text-[var(--text-secondary)]">
                    {att.name}
                  </div>
                  {att.uploadStatus === 'uploading' ? (
                    <div className="mt-1 space-y-1">
                      <div className="flex items-center justify-between gap-2 font-mono text-[10px] text-[var(--text-muted)] tabular-nums">
                        <span>{att.uploadProgress ?? 0}%</span>
                        <span>{att.etaText ?? '...'}</span>
                      </div>
                      <div
                        style={{ backgroundColor: 'var(--bg-card)' }}
                        className="h-1 w-28 overflow-hidden rounded-full"
                      >
                        <div
                          style={{
                            width: `${att.uploadProgress ?? 0}%`,
                            backgroundColor: 'var(--accent)',
                          }}
                          className="h-full rounded-full transition-[width] duration-100"
                        />
                      </div>
                    </div>
                  ) : (
                    <div className="mt-0.5 flex items-center gap-1 font-mono text-[10px] text-[var(--text-muted)]">
                      <CheckCircle2
                        className="h-3 w-3 text-[var(--accent)]"
                        strokeWidth={1.75}
                      />
                      <span>
                        {language === 'en' ? 'Ready' : 'Selesai'} ·{' '}
                        {formatFileSize(att.size)}
                      </span>
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => onRemoveAttachment(att.id)}
                  className="absolute top-1.5 right-1.5 rounded p-0.5 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                >
                  <X className="h-4 w-4" strokeWidth={1.5} />
                </button>
              </div>
            ))}
          </div>
        )}

        {/* Textarea */}
        <textarea
          ref={textareaRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          onPaste={handlePaste}
          rows={1}
          placeholder={t.placeholder}
          className="max-h-44 w-full resize-none bg-transparent px-1 py-1 text-[15px] leading-6 text-[var(--text-primary)] placeholder-[var(--text-muted)] outline-none"
        />

        {/* Bottom action bar */}
        <div className="mt-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              onChange={handleFiles}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              title={t.attachFile}
              className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
            >
              <Paperclip className="h-4 w-4" strokeWidth={1.5} />
            </button>

            <button
              type="button"
              aria-pressed={deepThink}
              onClick={onToggleDeepThink}
              style={
                deepThink
                  ? {
                      backgroundColor: 'var(--accent-soft)',
                      color: 'var(--accent)',
                    }
                  : undefined
              }
              className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[12px] font-medium transition-colors duration-150 ${
                deepThink
                  ? ''
                  : 'text-[var(--text-secondary)] hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]'
              }`}
            >
              <Brain className="h-4 w-4" strokeWidth={1.5} />
              <span>Deep Think</span>
            </button>

            <button
              type="button"
              aria-pressed={webSearch}
              onClick={onToggleWebSearch}
              style={
                webSearch
                  ? {
                      backgroundColor: 'var(--accent-soft)',
                      color: 'var(--accent)',
                    }
                  : undefined
              }
              className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[12px] font-medium transition-colors duration-150 ${
                webSearch
                  ? ''
                  : 'text-[var(--text-secondary)] hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]'
              }`}
            >
              <Globe className="h-4 w-4" strokeWidth={1.5} />
              <span>Search</span>
            </button>

            {(attachments.length > 0 || webSearch || deepThink) && (
              <span className="hidden pl-2 font-mono text-[11px] text-[var(--text-muted)] sm:inline">
                {attachments.some((a) => a.category === 'image' || a.previewUrl)
                  ? '→ qwen3.8-omni-flash'
                  : attachments.some((a) => a.category === 'code')
                  ? '→ particle-1'
                  : attachments.some((a) => a.category === 'document')
                  ? attachments.reduce((sum, a) => sum + a.size, 0) > 20000
                    ? '→ kimi-k3.1-pro'
                    : '→ qwen4-max'
                  : attachments.length > 0
                  ? '→ qwen3.8-27b'
                  : webSearch
                  ? '→ qwen4-max (Search)'
                  : '→ NetCore Engine'}
              </span>
            )}
          </div>

          {isGenerating ? (
            <button
              type="button"
              onClick={onStop}
              title={t.stop}
              style={{
                backgroundColor: 'var(--text-primary)',
                color: 'var(--bg-page)',
              }}
              className="flex h-8 w-8 items-center justify-center rounded-lg transition-opacity duration-150 hover:opacity-85"
            >
              <Square className="h-4 w-4 fill-current" strokeWidth={1.5} />
            </button>
          ) : (
            <button
              type="button"
              onClick={handleSubmit}
              disabled={!canSend}
              title={t.send}
              style={
                canSend
                  ? {
                      backgroundColor: 'var(--accent)',
                      color: 'var(--accent-fg)',
                    }
                  : {
                      backgroundColor: 'var(--bg-raised)',
                      color: 'var(--text-muted)',
                    }
              }
              className={`flex h-8 w-8 items-center justify-center rounded-lg transition-opacity duration-150 ${
                canSend ? 'hover:opacity-90' : 'cursor-not-allowed'
              }`}
            >
              <ArrowUp className="h-4 w-4" strokeWidth={1.5} />
            </button>
          )}
        </div>
        </div>
      </div>

      <div className="mt-2 flex items-center justify-between px-1 text-[12px] text-[var(--text-muted)]">
        <span className="hidden items-center gap-1.5 sm:inline-flex">
          <kbd className="kbd-cap">Enter</kbd>
          <span>{t.keySend}</span>
          <span className="mx-1">·</span>
          <kbd className="kbd-cap">Shift+Enter</kbd>
          <span>{t.keyNewline}</span>
        </span>
        <span className="mx-auto sm:mx-0">{t.disclaimer}</span>
      </div>
    </div>
  );
}
