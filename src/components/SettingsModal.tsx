import gsap from 'gsap';
import { SlidersHorizontal, Trash2, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { getTranslations } from '../i18n/translations';
import type { ApiSettings, LanguageOption } from '../types/chat';
import { applyGoogleFont } from '../utils/fontLoader';
import { FontCombobox } from './FontCombobox';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  settings: ApiSettings;
  onSave: (settings: ApiSettings) => void;
  onClearAllChats: () => void;
}

export function SettingsModal({
  isOpen,
  onClose,
  settings,
  onSave,
  onClearAllChats,
}: SettingsModalProps) {
  const [draft, setDraft] = useState<ApiSettings>(settings);
  const [confirmClear, setConfirmClear] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);

  const t = getTranslations(draft.language).settings;

  useEffect(() => {
    if (isOpen && panelRef.current) {
      gsap.fromTo(
        panelRef.current,
        { y: 8, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.22, ease: 'power3.out' }
      );
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleClose = () => {
    applyGoogleFont(settings.fontFamily);
    onClose();
  };

  const handleSave = () => {
    onSave({ ...draft, provider: 'council' });
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <div
        ref={panelRef}
        style={{
          backgroundColor: 'var(--bg-card)',
          borderColor: 'var(--border-hairline)',
        }}
        className="w-full max-w-lg overflow-hidden rounded-2xl border shadow-[0_16px_40px_rgba(0,0,0,0.3)]"
      >
        {/* Header */}
        <div
          style={{ borderColor: 'var(--border-hairline)' }}
          className="flex h-14 items-center justify-between border-b px-5"
        >
          <div className="flex items-center gap-2">
            <SlidersHorizontal
              className="h-4 w-4 text-[var(--text-muted)]"
              strokeWidth={1.5}
            />
            <h2 className="text-[15px] font-medium text-[var(--text-primary)]">
              {t.title}
            </h2>
          </div>
          <button
            type="button"
            onClick={handleClose}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" strokeWidth={1.5} />
          </button>
        </div>

        {/* Body */}
        <div className="max-h-[75vh] space-y-5 overflow-y-auto p-5">
          {/* Font & Language selectors */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="settings-font"
                className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]"
              >
                {t.fontLabel}
              </label>
              <FontCombobox
                value={draft.fontFamily}
                language={draft.language}
                onChange={(fontName) => {
                  setDraft({ ...draft, fontFamily: fontName });
                  applyGoogleFont(fontName);
                }}
              />
            </div>

            <div>
              <label
                htmlFor="settings-language"
                className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]"
              >
                {t.languageLabel}
              </label>
              <select
                id="settings-language"
                value={draft.language}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    language: e.target.value as LanguageOption,
                  })
                }
                style={{
                  backgroundColor: 'var(--bg-page)',
                  borderColor: 'var(--border-hairline)',
                  color: 'var(--text-primary)',
                }}
                className="h-9 w-full rounded-lg border px-3 text-[13px] outline-none focus:border-[var(--border-strong)]"
              >
                <option value="id">Bahasa Indonesia</option>
                <option value="en">English</option>
              </select>
            </div>
          </div>

          {/* NetCore Engine config */}
          <div
            style={{
              backgroundColor: 'var(--bg-page)',
              borderColor: 'var(--border-hairline)',
            }}
            className="space-y-3 rounded-xl border p-4"
          >
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-[13px] font-medium text-[var(--text-primary)]">
                  MOCK_MODE (0 Token Testing)
                </div>
                <div className="text-[12px] text-[var(--text-muted)]">
                  {draft.language === 'en'
                    ? 'Simulate 5 parallel analysts, jury, and synthesis without calling paid APIs'
                    : 'Simulasi 5 analis paralel, juri, dan sintesis tanpa memanggil API berbayar'}
                </div>
              </div>
              <button
                type="button"
                onClick={() =>
                  setDraft((prev) => ({ ...prev, mockMode: !prev.mockMode }))
                }
                style={{
                  backgroundColor: draft.mockMode
                    ? 'var(--accent)'
                    : 'var(--bg-raised)',
                  color: draft.mockMode
                    ? 'var(--accent-fg)'
                    : 'var(--text-secondary)',
                }}
                className="h-8 shrink-0 rounded-lg px-3 font-mono text-[12px] font-medium"
              >
                {draft.mockMode ? 'TRUE' : 'FALSE'}
              </button>
            </div>
            <div>
              <label className="mb-1 block text-[12px] font-medium text-[var(--text-secondary)]">
                Backend URL (opsional)
              </label>
              <input
                type="text"
                value={draft.backendUrl}
                onChange={(e) =>
                  setDraft({ ...draft, backendUrl: e.target.value })
                }
                placeholder="Kosongkan untuk Vite proxy (/api)"
                style={{
                  backgroundColor: 'var(--bg-card)',
                  borderColor: 'var(--border-hairline)',
                  color: 'var(--text-primary)',
                }}
                className="h-9 w-full rounded-lg border px-3 font-mono text-[12px] outline-none focus:border-[var(--border-strong)]"
              />
            </div>
          </div>

          {/* System prompt */}
          <div>
            <label className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]">
              {t.systemPrompt}
            </label>
            <textarea
              rows={3}
              value={draft.systemPrompt}
              onChange={(e) =>
                setDraft({ ...draft, systemPrompt: e.target.value })
              }
              style={{
                backgroundColor: 'var(--bg-page)',
                borderColor: 'var(--border-hairline)',
                color: 'var(--text-primary)',
              }}
              className="w-full resize-none rounded-lg border p-3 text-[13px] leading-relaxed outline-none focus:border-[var(--border-strong)]"
            />
          </div>

          {/* Danger zone */}
          <div
            style={{ borderColor: 'var(--border-hairline)' }}
            className="flex items-center justify-between border-t pt-4"
          >
            <span className="text-[12px] text-[var(--text-secondary)]">
              {t.clearHistoryLabel}
            </span>
            {confirmClear ? (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setConfirmClear(false)}
                  className="h-8 rounded-lg px-3 text-[12px] text-[var(--text-secondary)] hover:bg-[var(--bg-raised)]"
                >
                  {t.cancel}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    onClearAllChats();
                    setConfirmClear(false);
                    onClose();
                  }}
                  className="h-8 rounded-lg bg-red-600 px-3 text-[12px] font-medium text-white hover:bg-red-500"
                >
                  {t.confirmDelete}
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmClear(true)}
                style={{ borderColor: 'var(--border-hairline)' }}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border px-3 text-[12px] font-medium text-red-500 transition-colors duration-150 hover:bg-red-500/10"
              >
                <Trash2 className="h-4 w-4" strokeWidth={1.5} />
                <span>{t.clearHistoryBtn}</span>
              </button>
            )}
          </div>
        </div>

        {/* Footer */}
        <div
          style={{
            backgroundColor: 'var(--bg-sidebar)',
            borderColor: 'var(--border-hairline)',
          }}
          className="flex justify-end gap-2 border-t px-5 py-3"
        >
          <button
            type="button"
            onClick={handleClose}
            className="h-9 rounded-lg px-4 text-[13px] font-medium text-[var(--text-secondary)] transition-colors duration-150 hover:bg-[var(--bg-raised)]"
          >
            {t.cancel}
          </button>
          <button
            type="button"
            onClick={handleSave}
            style={{
              backgroundColor: 'var(--accent)',
              color: 'var(--accent-fg)',
            }}
            className="h-9 rounded-lg px-4 text-[13px] font-medium transition-opacity duration-150 hover:opacity-90"
          >
            {t.save}
          </button>
        </div>
      </div>
    </div>
  );
}
