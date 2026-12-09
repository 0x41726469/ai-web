import gsap from 'gsap';
import { Eye, EyeOff, Lock, ShieldCheck, SlidersHorizontal, Trash2, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { getTranslations } from '../i18n/translations';
import type { ApiSettings, LanguageOption } from '../types/chat';
import { applyGoogleFont } from '../utils/fontLoader';
import { FontCombobox } from './FontCombobox';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  settings: ApiSettings;
  adminKey: string;
  isAdmin: boolean;
  adminKeyConfigured: boolean;
  onSave: (settings: ApiSettings) => void;
  onSaveAdminKey: (key: string) => void;
  onToggleMockMode?: () => void;
  onClearAllChats: () => void;
}

function validateBackendUrl(rawUrl: string): {
  error: string | null;
  warning: string | null;
} {
  const trimmed = rawUrl.trim();
  if (!trimmed) return { error: null, warning: null };
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return {
      error: 'Format URL tidak valid. Gunakan skema http:// atau https://.',
      warning: null,
    };
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return {
      error: 'Skema URL harus http:// atau https://.',
      warning: null,
    };
  }
  const host = parsed.hostname.toLowerCase();
  const isLocal =
    host === 'localhost' || host === '127.0.0.1' || host === '::1' || host === '[::1]';
  if (!isLocal) {
    if (parsed.protocol === 'http:') {
      return {
        error:
          'HTTP tidak terenkripsi ke host jarak jauh diblokir demi keamanan data NOC. Gunakan HTTPS atau localhost.',
        warning: null,
      };
    }
    return {
      error: null,
      warning: 'Peringatan: Backend mengarah ke host non-localhost.',
    };
  }
  return { error: null, warning: null };
}

export function SettingsModal({
  isOpen,
  onClose,
  settings,
  adminKey,
  isAdmin,
  adminKeyConfigured,
  onSave,
  onSaveAdminKey,
  onToggleMockMode,
  onClearAllChats,
}: SettingsModalProps) {
  const [draft, setDraft] = useState<ApiSettings>(settings);
  const [draftAdminKey, setDraftAdminKey] = useState<string>(adminKey);
  const [showAdminKey, setShowAdminKey] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const [prevIsOpen, setPrevIsOpen] = useState(isOpen);
  const panelRef = useRef<HTMLDivElement>(null);

  if (isOpen !== prevIsOpen) {
    setPrevIsOpen(isOpen);
    if (isOpen) {
      setDraft(settings);
      setDraftAdminKey(adminKey);
      setShowAdminKey(false);
      setConfirmClear(false);
    }
  }

  const t = getTranslations(draft.language).settings;
  const urlValidation = validateBackendUrl(draft.backendUrl);

  useEffect(() => {
    if (!isOpen) return;
    applyGoogleFont(settings.fontFamily);
  }, [isOpen, settings.fontFamily]);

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
    setDraft(settings);
    setDraftAdminKey(adminKey);
    setShowAdminKey(false);
    setConfirmClear(false);
    applyGoogleFont(settings.fontFamily);
    onClose();
  };

  const handleSave = () => {
    if (urlValidation.error) return;
    onSave({ ...draft, backendUrl: draft.backendUrl.trim() });
    onSaveAdminKey(draftAdminKey.trim());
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
                onClick={() => {
                  const nextMock = !settings.mockMode;
                  setDraft((prev) => ({ ...prev, mockMode: nextMock }));
                  if (onToggleMockMode) {
                    onToggleMockMode();
                  } else {
                    onSave({ ...settings, mockMode: nextMock });
                  }
                }}
                style={{
                  backgroundColor: settings.mockMode
                    ? 'var(--accent)'
                    : 'var(--bg-raised)',
                  color: settings.mockMode
                    ? 'var(--accent-fg)'
                    : 'var(--text-secondary)',
                }}
                className="h-8 shrink-0 rounded-lg px-3 font-mono text-[12px] font-medium"
              >
                {settings.mockMode ? 'TRUE' : 'FALSE'}
              </button>
            </div>
            <div className="flex items-center justify-between gap-3 pt-1">
              <div>
                <div className="text-[13px] font-medium text-[var(--text-primary)]">
                  {draft.language === 'en'
                    ? 'Ephemeral Privacy Mode'
                    : 'Mode Privasi Ephemeral'}
                </div>
                <div className="text-[12px] text-[var(--text-muted)]">
                  {draft.language === 'en'
                    ? 'Do not save chat history or extracted document text in browser storage'
                    : 'Jangan simpan riwayat chat & teks dokumen di penyimpanan browser'}
                </div>
              </div>
              <button
                type="button"
                onClick={() =>
                  setDraft((prev) => ({
                    ...prev,
                    ephemeralMode: !prev.ephemeralMode,
                  }))
                }
                style={{
                  backgroundColor: draft.ephemeralMode
                    ? 'var(--accent)'
                    : 'var(--bg-raised)',
                  color: draft.ephemeralMode
                    ? 'var(--accent-fg)'
                    : 'var(--text-secondary)',
                }}
                className="h-8 shrink-0 rounded-lg px-3 font-mono text-[12px] font-medium"
              >
                {draft.ephemeralMode ? 'ON' : 'OFF'}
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
                  borderColor: urlValidation.error
                    ? '#ef4444'
                    : 'var(--border-hairline)',
                  color: 'var(--text-primary)',
                }}
                className="h-9 w-full rounded-lg border px-3 font-mono text-[12px] outline-none focus:border-[var(--border-strong)]"
              />
              {urlValidation.error && (
                <p className="mt-1 text-[11px] text-red-500">
                  {urlValidation.error}
                </p>
              )}
              {!urlValidation.error && urlValidation.warning && (
                <p className="mt-1 text-[11px] text-amber-500">
                  {urlValidation.warning}
                </p>
              )}
            </div>
            <div>
              <div className="mb-1 flex items-center justify-between gap-2">
                <label className="text-[12px] font-medium text-[var(--text-secondary)]">
                  {draft.language === 'en'
                    ? 'Admin Key (Vercel Paid Models)'
                    : 'Admin Key (Model Berbayar Vercel)'}
                </label>
                <span
                  style={{
                    backgroundColor: isAdmin
                      ? 'var(--accent-soft)'
                      : 'var(--bg-raised)',
                    color: isAdmin ? 'var(--accent)' : 'var(--text-muted)',
                  }}
                  className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[10px] font-medium"
                >
                  {isAdmin ? (
                    <>
                      <ShieldCheck className="h-3 w-3" strokeWidth={1.75} />
                      <span>Admin Aktif</span>
                    </>
                  ) : (
                    <>
                      <Lock className="h-3 w-3" strokeWidth={1.75} />
                      <span>Terkunci</span>
                    </>
                  )}
                </span>
              </div>
              <div className="relative flex items-center">
                <input
                  type={showAdminKey ? 'text' : 'password'}
                  value={draftAdminKey}
                  onChange={(e) => setDraftAdminKey(e.target.value)}
                  autoComplete="off"
                  placeholder={
                    draft.language === 'en'
                      ? 'Enter ADMIN_KEY to unlock paid models'
                      : 'Masukkan ADMIN_KEY untuk membuka model berbayar'
                  }
                  style={{
                    backgroundColor: 'var(--bg-card)',
                    borderColor: 'var(--border-hairline)',
                    color: 'var(--text-primary)',
                  }}
                  className="h-9 w-full rounded-lg border pr-9 pl-3 font-mono text-[12px] outline-none focus:border-[var(--border-strong)]"
                />
                <button
                  type="button"
                  onClick={() => setShowAdminKey((v) => !v)}
                  title={showAdminKey ? 'Sembunyikan' : 'Tampilkan'}
                  className="absolute right-2 flex h-6 w-6 items-center justify-center rounded text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                >
                  {showAdminKey ? (
                    <EyeOff className="h-3.5 w-3.5" strokeWidth={1.5} />
                  ) : (
                    <Eye className="h-3.5 w-3.5" strokeWidth={1.5} />
                  )}
                </button>
              </div>
              <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                {!adminKeyConfigured
                  ? draft.language === 'en'
                    ? 'Set ADMIN_KEY in backend/.env to enable unlocking.'
                    : 'Set ADMIN_KEY di backend/.env untuk mengaktifkan akses admin.'
                  : draft.language === 'en'
                    ? 'Stored only in this browser to unlock Vercel credit models.'
                    : 'Hanya disimpan di browser ini untuk membuka 5 model kredit Vercel.'}
              </p>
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
            disabled={Boolean(urlValidation.error)}
            style={{
              backgroundColor: 'var(--accent)',
              color: 'var(--accent-fg)',
            }}
            className="h-9 rounded-lg px-4 text-[13px] font-medium transition-opacity duration-150 hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {t.save}
          </button>
        </div>
      </div>
    </div>
  );
}
