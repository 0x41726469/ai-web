import {
  AlertCircle,
  Brain,
  Check,
  ChevronDown,
  Copy,
  FileText,
  Pencil,
  RotateCcw,
  Terminal,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import { Suspense, lazy, memo, useState } from 'react';
import { getTranslations } from '../i18n/translations';
import type { LanguageOption, Message } from '../types/chat';
import { copyToClipboard } from '../utils/clipboard';

const CouncilMessageView = lazy(() =>
  import('./CouncilMessageView').then((m) => ({
    default: m.CouncilMessageView,
  }))
);
const MarkdownRenderer = lazy(() =>
  import('./MarkdownRenderer').then((m) => ({ default: m.MarkdownRenderer }))
);

function stripThinkBlocks(text: string): string {
  return text
    .replace(/<think>[\s\S]*?<\/think>/gi, '')
    .replace(/<think>[\s\S]*$/gi, '')
    .trimStart();
}

interface MessageItemProps {
  message: Message;
  language?: LanguageOption;
  isStreaming?: boolean;
  onRegenerate?: () => void;
  onEditUserMessage?: (messageId: string, newContent: string) => void;
  onFeedback?: (messageId: string, value: 'up' | 'down' | null) => void;
}

export const MessageItem = memo(function MessageItem({
  message,
  language = 'id',
  isStreaming = false,
  onRegenerate,
  onEditUserMessage,
  onFeedback,
}: MessageItemProps) {
  const t = getTranslations(language).message;
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'failed'>('idle');
  const [showReasoning, setShowReasoning] = useState(true);
  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState(message.content);
  const feedback = message.feedback ?? null;

  const isUser = message.role === 'user';

  const handleCopy = async () => {
    const textToCopy = isUser
      ? message.content
      : stripThinkBlocks(message.content);
    const ok = await copyToClipboard(textToCopy);
    setCopyState(ok ? 'copied' : 'failed');
    setTimeout(() => setCopyState('idle'), 1800);
  };

  const handleSaveEdit = () => {
    const trimmed = draft.trim();
    if (trimmed && onEditUserMessage) {
      onEditUserMessage(message.id, trimmed);
    }
    setIsEditing(false);
  };

  if (isUser) {
    return (
      <div className="group mx-auto flex w-full max-w-3xl justify-end px-4 py-3">
        <div className="flex max-w-[85%] flex-col items-end gap-2 sm:max-w-[75%]">
          {message.attachments && message.attachments.length > 0 && (
            <div className="flex flex-wrap justify-end gap-2">
              {message.attachments.map((att) =>
                att.previewUrl ? (
                  <img
                    key={att.id}
                    src={att.previewUrl}
                    alt={att.name}
                    style={{ borderColor: 'var(--border-hairline)' }}
                    className="max-h-48 rounded-xl border object-cover"
                  />
                ) : (
                  <div
                    key={att.id}
                    style={{
                      backgroundColor: 'var(--bg-card)',
                      borderColor: 'var(--border-hairline)',
                    }}
                    className="flex items-center gap-2 rounded-lg border px-3 py-1.5 text-[12px] text-[var(--text-secondary)]"
                  >
                    <FileText
                      className="h-4 w-4 text-[var(--text-muted)]"
                      strokeWidth={1.5}
                    />
                    <span className="max-w-44 truncate">{att.name}</span>
                  </div>
                )
              )}
            </div>
          )}

          {isEditing ? (
            <div
              style={{
                backgroundColor: 'var(--bg-card)',
                borderColor: 'var(--border-strong)',
              }}
              className="w-full min-w-64 rounded-xl border p-3 sm:min-w-96"
            >
              <textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                rows={3}
                autoFocus
                className="w-full resize-none bg-transparent text-[14px] text-[var(--text-primary)] outline-none"
              />
              <div className="mt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setDraft(message.content);
                    setIsEditing(false);
                  }}
                  className="rounded-lg px-3 py-1.5 text-[12px] font-medium text-[var(--text-secondary)] transition-colors duration-150 hover:bg-[var(--bg-raised)]"
                >
                  {t.cancel}
                </button>
                <button
                  type="button"
                  onClick={handleSaveEdit}
                  style={{
                    backgroundColor: 'var(--accent)',
                    color: 'var(--accent-fg)',
                  }}
                  className="rounded-lg px-3 py-1.5 text-[12px] font-medium transition-opacity duration-150 hover:opacity-90"
                >
                  {t.resend}
                </button>
              </div>
            </div>
          ) : (
            <div className="relative flex items-start gap-2">
              {onEditUserMessage && (
                <button
                  type="button"
                  onClick={() => {
                    setDraft(message.content);
                    setIsEditing(true);
                  }}
                  title={t.editMessage}
                  className="mt-2 flex h-7 w-7 items-center justify-center rounded-lg text-[var(--text-muted)] opacity-0 transition-[opacity,background-color] duration-150 group-hover:opacity-100 group-focus-within:opacity-100 focus:opacity-100 [@media(hover:none)]:opacity-100 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
                >
                  <Pencil className="h-4 w-4" strokeWidth={1.5} />
                </button>
              )}
              <div
                style={{
                  backgroundColor: 'var(--bg-raised)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="rounded-xl border px-4 py-3 text-[15px] leading-relaxed whitespace-pre-wrap text-[var(--text-primary)]"
              >
                {message.content}
              </div>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      className={`group mx-auto flex w-full gap-3 px-4 py-4 ${
        message.council ? 'max-w-6xl' : 'max-w-3xl'
      }`}
    >
      {/* Assistant Avatar */}
      <div
        style={{
          backgroundColor: 'var(--bg-card)',
          borderColor: 'var(--border-hairline)',
        }}
        className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border text-[var(--text-secondary)]"
      >
        {message.isError ? (
          <AlertCircle className="h-4 w-4 text-red-500" strokeWidth={1.5} />
        ) : (
          <Terminal className="h-4 w-4" strokeWidth={1.5} />
        )}
      </div>

      {/* Assistant Body */}
      <div className="min-w-0 flex-1">
        {message.routedModel && !message.council && (
          <div className="mb-2 flex flex-col items-start gap-1">
            <span
              style={{
                backgroundColor: 'var(--bg-card)',
                borderColor: 'var(--border-hairline)',
                color: 'var(--text-secondary)',
              }}
              className="inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-[11px]"
            >
              <span
                className="inline-block h-1.5 w-1.5 rounded-full"
                style={{ backgroundColor: 'var(--accent)' }}
              />
              <span>{message.routedModel}</span>
            </span>
            {message.routedNote && (
              <span className="font-mono text-[11px] text-[var(--text-muted)]">
                {message.routedNote}
              </span>
            )}
          </div>
        )}
        {message.reasoning && (
          <div
            style={{
              backgroundColor: 'var(--bg-card)',
              borderColor: 'var(--border-hairline)',
            }}
            className="mb-3 rounded-xl border"
          >
            <button
              type="button"
              onClick={() => setShowReasoning((s) => !s)}
              className="flex h-9 w-full items-center justify-between px-3 text-[12px] font-medium text-[var(--text-secondary)]"
            >
              <span className="flex items-center gap-2">
                <Brain className="h-4 w-4 text-[var(--text-muted)]" strokeWidth={1.5} />
                <span>{t.thinking}</span>
              </span>
              <ChevronDown
                className={`h-4 w-4 text-[var(--text-muted)] transition-transform duration-150 ${
                  showReasoning ? 'rotate-180' : ''
                }`}
                strokeWidth={1.5}
              />
            </button>
            {showReasoning && (
              <div
                style={{ borderColor: 'var(--border-hairline)' }}
                className="border-t px-3 py-2.5 text-[12px] leading-relaxed whitespace-pre-wrap text-[var(--text-muted)]"
              >
                {message.reasoning}
              </div>
            )}
          </div>
        )}

        {message.council ? (
          <Suspense
            fallback={
              <div className="py-2 font-mono text-[12px] text-[var(--text-muted)]">
                Memuat panel NetCore Engine...
              </div>
            }
          >
            <CouncilMessageView
              council={message.council}
              synthesisContent={message.content}
              language={language}
            />
          </Suspense>
        ) : message.isError ? (
          <div className="rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-[14px] text-red-400">
            {message.content}
          </div>
        ) : message.content ? (
          <Suspense
            fallback={
              <div className="text-[15px] leading-relaxed whitespace-pre-wrap text-[var(--text-primary)]">
                {stripThinkBlocks(message.content)}
              </div>
            }
          >
            <MarkdownRenderer
              content={stripThinkBlocks(message.content)}
              isStreaming={isStreaming}
              language={language}
            />
          </Suspense>
        ) : (
          <div className="py-1 font-mono text-[13px] text-[var(--text-muted)]">
            {t.generating}
          </div>
        )}

        {/* Action bar */}
        {!isStreaming && message.content && (
          <div className="mt-2 flex items-center gap-1 opacity-100 transition-opacity duration-150 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100 [@media(hover:none)]:opacity-100">
            <button
              type="button"
              onClick={handleCopy}
              title={t.copyAnswer}
              className="inline-flex h-7 items-center gap-1.5 rounded-lg px-2 text-[12px] text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
            >
              {copyState === 'copied' ? (
                <>
                  <Check className="h-4 w-4 text-[var(--accent)]" strokeWidth={1.5} />
                  <span className="text-[var(--accent)]">{t.copied}</span>
                </>
              ) : copyState === 'failed' ? (
                <>
                  <AlertCircle className="h-4 w-4 text-red-500" strokeWidth={1.5} />
                  <span className="text-red-500">
                    {language === 'en' ? 'Failed' : 'Gagal'}
                  </span>
                </>
              ) : (
                <Copy className="h-4 w-4" strokeWidth={1.5} />
              )}
            </button>

            {onRegenerate && (
              <button
                type="button"
                onClick={onRegenerate}
                title={t.regenerate}
                className="flex h-7 w-7 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
              >
                <RotateCcw className="h-4 w-4" strokeWidth={1.5} />
              </button>
            )}

            <button
              type="button"
              onClick={() =>
                onFeedback?.(message.id, feedback === 'up' ? null : 'up')
              }
              title={t.goodResponse}
              className={`flex h-7 w-7 items-center justify-center rounded-lg transition-colors duration-150 hover:bg-[var(--bg-raised)] ${
                feedback === 'up'
                  ? 'text-[var(--accent)]'
                  : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
              }`}
            >
              <ThumbsUp className="h-4 w-4" strokeWidth={1.5} />
            </button>

            <button
              type="button"
              onClick={() =>
                onFeedback?.(message.id, feedback === 'down' ? null : 'down')
              }
              title={t.badResponse}
              className={`flex h-7 w-7 items-center justify-center rounded-lg transition-colors duration-150 hover:bg-[var(--bg-raised)] ${
                feedback === 'down'
                  ? 'text-red-500'
                  : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
              }`}
            >
              <ThumbsDown className="h-4 w-4" strokeWidth={1.5} />
            </button>
          </div>
        )}
      </div>
    </div>
  );
});
