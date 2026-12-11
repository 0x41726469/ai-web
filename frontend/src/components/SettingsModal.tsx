import gsap from 'gsap';
import {
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  Plus,
  Server,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
  X,
} from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { getTranslations } from '../i18n/translations';
import {
  bootstrapAdminKey,
  fetchAdminConfig,
  saveAdminConfig,
} from '../services/chatService';
import type {
  AdminAnalystEntry,
  AdminConfigPayload,
  AdminModelEntry,
  ApiSettings,
  LanguageOption,
  PublicProviderMeta,
} from '../types/chat';
import { applyGoogleFont } from '../utils/fontLoader';
import { FontCombobox } from './FontCombobox';

const FALLBACK_BYOK_PROVIDERS: PublicProviderMeta[] = [
  { id: 'alibaba', label: 'Alibaba', hasServerKey: false, custom: false },
  { id: 'groq', label: 'Groq', hasServerKey: false, custom: false },
  { id: 'openrouter', label: 'OpenRouter', hasServerKey: false, custom: false },
  { id: 'gemini', label: 'Google Gemini', hasServerKey: false, custom: false },
  { id: 'nvidia', label: 'NVIDIA NIM', hasServerKey: false, custom: false },
  { id: 'vercel', label: 'Vercel', hasServerKey: false, custom: false },
];

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  settings: ApiSettings;
  adminKey: string;
  isAdmin: boolean;
  adminKeyConfigured: boolean;
  byokKeys?: Record<string, string>;
  publicProviders?: PublicProviderMeta[];
  onSave: (settings: ApiSettings) => void;
  onSaveAdminKey: (key: string) => void;
  onSaveByokKeys?: (keys: Record<string, string>) => void;
  onRefreshModels?: () => void;
  onAdminKeyBootstrapped?: (key: string) => void;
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
  byokKeys = {},
  publicProviders = [],
  onSave,
  onSaveAdminKey,
  onSaveByokKeys,
  onRefreshModels,
  onAdminKeyBootstrapped,
  onToggleMockMode,
  onClearAllChats,
}: SettingsModalProps) {
  const [activeTab, setActiveTab] = useState<'general' | 'byok' | 'admin'>('general');
  const [draft, setDraft] = useState<ApiSettings>(settings);
  const [draftAdminKey, setDraftAdminKey] = useState<string>(adminKey);
  const [draftByok, setDraftByok] = useState<Record<string, string>>(byokKeys);
  const [showByokMap, setShowByokMap] = useState<Record<string, boolean>>({});
  const [showAdminKey, setShowAdminKey] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const [prevIsOpen, setPrevIsOpen] = useState(isOpen);

  // Admin server config state
  const [adminCfg, setAdminCfg] = useState<AdminConfigPayload | null>(null);
  const [adminKeyEdits, setAdminKeyEdits] = useState<Record<string, string>>({});
  const [adminModels, setAdminModels] = useState<AdminModelEntry[]>([]);
  const [adminAnalysts, setAdminAnalysts] = useState<AdminAnalystEntry[]>([]);
  const [adminLoading, setAdminLoading] = useState(false);
  const [adminSaving, setAdminSaving] = useState(false);
  const [adminStatusMsg, setAdminStatusMsg] = useState<string | null>(null);
  const [adminErrorMsg, setAdminErrorMsg] = useState<string | null>(null);
  const [bootstrapKeyInput, setBootstrapKeyInput] = useState('');
  const [newModelId, setNewModelId] = useState('');
  const [newModelName, setNewModelName] = useState('');
  const [newModelProvider, setNewModelProvider] = useState('openrouter');
  const [newModelGroup, setNewModelGroup] = useState('fast');
  const [newModelAdminOnly, setNewModelAdminOnly] = useState(false);

  const panelRef = useRef<HTMLDivElement>(null);

  if (isOpen !== prevIsOpen) {
    setPrevIsOpen(isOpen);
    if (isOpen) {
      setActiveTab('general');
      setDraft(settings);
      setDraftAdminKey(adminKey);
      setDraftByok(byokKeys);
      setShowByokMap({});
      setShowAdminKey(false);
      setConfirmClear(false);
      setAdminStatusMsg(null);
      setAdminErrorMsg(null);
    }
  }

  const t = getTranslations(draft.language).settings;
  const urlValidation = validateBackendUrl(draft.backendUrl);
  const providerList =
    publicProviders.length > 0 ? publicProviders : FALLBACK_BYOK_PROVIDERS;

  const loadAdminPanel = useCallback(
    async (keyOverride?: string) => {
      const effectiveKey = (keyOverride ?? adminKey).trim();
      if (!effectiveKey || (!isAdmin && !keyOverride)) return;
      setAdminLoading(true);
      setAdminErrorMsg(null);
      try {
        const data = await fetchAdminConfig(draft.backendUrl, effectiveKey);
        setAdminCfg(data);
        setAdminModels(data.singleModels);
        setAdminAnalysts(data.councilAnalysts);
        setAdminKeyEdits({});
      } catch (err) {
        setAdminErrorMsg(err instanceof Error ? err.message : 'Gagal memuat konfigurasi.');
      } finally {
        setAdminLoading(false);
      }
    },
    [adminKey, draft.backendUrl, isAdmin]
  );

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
    setDraftByok(byokKeys);
    setShowAdminKey(false);
    setConfirmClear(false);
    applyGoogleFont(settings.fontFamily);
    onClose();
  };

  const handleSave = () => {
    if (urlValidation.error) return;
    onSave({ ...draft, backendUrl: draft.backendUrl.trim() });
    onSaveAdminKey(draftAdminKey.trim());
    onSaveByokKeys?.(draftByok);
    onClose();
  };

  const handleBootstrapAdmin = async () => {
    setAdminErrorMsg(null);
    setAdminStatusMsg(null);
    try {
      await bootstrapAdminKey(draft.backendUrl, bootstrapKeyInput);
      const created = bootstrapKeyInput.trim();
      setDraftAdminKey(created);
      setBootstrapKeyInput('');
      onAdminKeyBootstrapped?.(created);
      setAdminStatusMsg('Admin Key berhasil dibuat dan diaktifkan.');
      void loadAdminPanel(created);
    } catch (err) {
      setAdminErrorMsg(err instanceof Error ? err.message : 'Gagal membuat Admin Key.');
    }
  };

  const handleSaveAdminPanel = async () => {
    if (!adminKey.trim()) return;
    setAdminSaving(true);
    setAdminErrorMsg(null);
    setAdminStatusMsg(null);
    try {
      const updated = await saveAdminConfig(draft.backendUrl, adminKey, {
        providerKeys: adminKeyEdits,
        singleModels: adminModels,
        councilAnalysts: adminAnalysts,
      });
      setAdminCfg(updated);
      setAdminModels(updated.singleModels);
      setAdminAnalysts(updated.councilAnalysts);
      setAdminKeyEdits({});
      onRefreshModels?.();
      setAdminStatusMsg('Konfigurasi server tersimpan & dropdown diperbarui.');
    } catch (err) {
      setAdminErrorMsg(err instanceof Error ? err.message : 'Gagal menyimpan konfigurasi.');
    } finally {
      setAdminSaving(false);
    }
  };

  const handleAddModel = () => {
    const cleanId = newModelId.trim();
    if (!cleanId) return;
    if (adminModels.some((m) => m.id === cleanId)) {
      setAdminErrorMsg(`Model "${cleanId}" sudah ada.`);
      return;
    }
    setAdminErrorMsg(null);
    setAdminModels((prev) => [
      ...prev,
      {
        id: cleanId,
        name: newModelName.trim() || cleanId,
        subtitle: newModelAdminOnly ? 'Paid' : 'Custom',
        badge: newModelAdminOnly ? 'Admin' : 'Custom',
        group: newModelGroup,
        providerId: newModelProvider,
        adminOnly: newModelAdminOnly,
        supportsVision: false,
      },
    ]);
    setNewModelId('');
    setNewModelName('');
    setNewModelAdminOnly(false);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <div
        ref={panelRef}
        style={{
          backgroundColor: 'var(--bg-card)',
          borderColor: 'var(--border-hairline)',
        }}
        className="w-full max-w-2xl overflow-hidden rounded-2xl border shadow-[0_16px_40px_rgba(0,0,0,0.3)]"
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

        {/* Tabs */}
        <div
          style={{ borderColor: 'var(--border-hairline)' }}
          className="flex gap-1 border-b px-5 py-2"
        >
          {[
            { id: 'general', label: 'Umum', icon: SlidersHorizontal },
            { id: 'byok', label: 'My Keys (BYOK)', icon: KeyRound },
            { id: 'admin', label: 'Server & Models', icon: Server },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  const nextTab = tab.id as 'general' | 'byok' | 'admin';
                  setActiveTab(nextTab);
                  if (nextTab === 'admin') {
                    void loadAdminPanel();
                  }
                }}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium transition-colors duration-150 ${
                  active
                    ? 'bg-[var(--bg-raised)] text-[var(--text-primary)]'
                    : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                }`}
              >
                <Icon className="h-3.5 w-3.5" strokeWidth={1.6} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* Body */}
        <div className="max-h-[70vh] space-y-5 overflow-y-auto p-5">
          {activeTab === 'general' && (
            <>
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
            </>
          )}

          {activeTab === 'byok' && (
            <div className="space-y-4">
              <div
                style={{
                  backgroundColor: 'var(--bg-page)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="rounded-xl border p-3 text-[12px] text-[var(--text-secondary)]"
              >
                Masukkan API key milik lu sendiri (disimpan hanya di <code>localStorage</code> browser ini dan dikirim per-request lewat header <code>X-BYOK-Keys</code>). Tidak disimpan di server.
              </div>

              <div className="space-y-3">
                {providerList.map((prov) => {
                  const val = draftByok[prov.id] ?? '';
                  const visible = Boolean(showByokMap[prov.id]);
                  return (
                    <div key={prov.id} className="space-y-1">
                      <div className="flex items-center justify-between text-[12px]">
                        <span className="font-medium text-[var(--text-primary)]">
                          {prov.label}
                        </span>
                        <span className="text-[11px] text-[var(--text-muted)]">
                          {val.trim()
                            ? 'Pakai BYOK Lu'
                            : prov.hasServerKey
                              ? 'Server Key Tersedia'
                              : 'Belum Ada Key'}
                        </span>
                      </div>
                      <div className="flex gap-2">
                        <input
                          type={visible ? 'text' : 'password'}
                          value={val}
                          onChange={(e) =>
                            setDraftByok({ ...draftByok, [prov.id]: e.target.value })
                          }
                          placeholder={`API key ${prov.label} (opsional)`}
                          style={{
                            backgroundColor: 'var(--bg-page)',
                            borderColor: 'var(--border-hairline)',
                            color: 'var(--text-primary)',
                          }}
                          className="h-9 flex-1 rounded-lg border px-3 font-mono text-[12px] outline-none focus:border-[var(--border-strong)]"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setShowByokMap((p) => ({ ...p, [prov.id]: !p[prov.id] }))
                          }
                          style={{ borderColor: 'var(--border-hairline)' }}
                          className="flex h-9 w-9 items-center justify-center rounded-lg border text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                          title={visible ? 'Sembunyikan' : 'Tampilkan'}
                        >
                          {visible ? (
                            <EyeOff className="h-3.5 w-3.5" />
                          ) : (
                            <Eye className="h-3.5 w-3.5" />
                          )}
                        </button>
                        {val && (
                          <button
                            type="button"
                            onClick={() => {
                              const next = { ...draftByok };
                              delete next[prov.id];
                              setDraftByok(next);
                            }}
                            style={{ borderColor: 'var(--border-hairline)' }}
                            className="h-9 rounded-lg border px-2.5 text-[11px] text-[var(--text-muted)] hover:text-red-500"
                          >
                            Hapus
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {activeTab === 'admin' && (
            <div className="space-y-4">
              {!adminKeyConfigured ? (
                <div
                  style={{
                    backgroundColor: 'var(--bg-page)',
                    borderColor: 'var(--border-hairline)',
                  }}
                  className="space-y-3 rounded-xl border p-4"
                >
                  <div className="text-[13px] font-medium text-[var(--text-primary)]">
                    Setup Admin Key Pertama (Self-Host)
                  </div>
                  <p className="text-[12px] text-[var(--text-secondary)]">
                    Server belum punya <code>ADMIN_KEY</code>. Bikin Admin Key minimal 8 karakter untuk mengunci pengaturan API server &amp; model berbayar.
                  </p>
                  <div className="flex gap-2">
                    <input
                      type="password"
                      value={bootstrapKeyInput}
                      onChange={(e) => setBootstrapKeyInput(e.target.value)}
                      placeholder="Minimal 8 karakter..."
                      style={{
                        backgroundColor: 'var(--bg-card)',
                        borderColor: 'var(--border-hairline)',
                        color: 'var(--text-primary)',
                      }}
                      className="h-9 flex-1 rounded-lg border px-3 font-mono text-[12px] outline-none"
                    />
                    <button
                      type="button"
                      onClick={handleBootstrapAdmin}
                      style={{
                        backgroundColor: 'var(--accent)',
                        color: 'var(--accent-fg)',
                      }}
                      className="h-9 rounded-lg px-4 text-[12px] font-medium"
                    >
                      Aktifkan Key
                    </button>
                  </div>
                </div>
              ) : !isAdmin ? (
                <div
                  style={{
                    backgroundColor: 'var(--bg-page)',
                    borderColor: 'var(--border-hairline)',
                  }}
                  className="flex items-center gap-2 rounded-xl border p-4 text-[12px] text-[var(--text-secondary)]"
                >
                  <Lock className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                  <span>
                    Masukkan Admin Key yang valid di tab <strong>Umum</strong> untuk mengedit API key server, daftar analis NetCore Engine, dan model berbayar.
                  </span>
                </div>
              ) : adminLoading ? (
                <div className="py-6 text-center text-[12px] text-[var(--text-muted)]">
                  Memuat konfigurasi server...
                </div>
              ) : (
                <>
                  {adminErrorMsg && (
                    <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-[12px] text-red-500">
                      {adminErrorMsg}
                    </div>
                  )}
                  {adminStatusMsg && (
                    <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-[12px] text-emerald-500">
                      {adminStatusMsg}
                    </div>
                  )}

                  {/* Server Provider Keys */}
                  <div className="space-y-2">
                    <h3 className="text-[12px] font-semibold text-[var(--text-primary)]">
                      API Key Server (Disimpan di runtime_config.json)
                    </h3>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {(adminCfg?.providers ?? []).map((p) => (
                        <div key={p.id} className="space-y-1">
                          <div className="flex items-center justify-between text-[11px]">
                            <span className="font-medium text-[var(--text-secondary)]">
                              {p.label}
                            </span>
                            <span className="font-mono text-[var(--text-muted)]">
                              {p.hasKey ? p.maskedKey : 'Kosong'}
                            </span>
                          </div>
                          <input
                            type="password"
                            value={adminKeyEdits[p.id] ?? ''}
                            onChange={(e) =>
                              setAdminKeyEdits({ ...adminKeyEdits, [p.id]: e.target.value })
                            }
                            placeholder={p.hasKey ? 'Isi untuk ganti key' : 'Isi API key baru'}
                            style={{
                              backgroundColor: 'var(--bg-page)',
                              borderColor: 'var(--border-hairline)',
                              color: 'var(--text-primary)',
                            }}
                            className="h-8 w-full rounded-lg border px-2.5 font-mono text-[11px] outline-none"
                          />
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* NetCore Engine Analysts */}
                  <div className="space-y-2">
                    <h3 className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Analis NetCore Engine ({adminAnalysts.length})
                    </h3>
                    <div className="space-y-1.5">
                      {adminAnalysts.map((a, idx) => (
                        <div key={idx} className="flex gap-1.5">
                          <input
                            type="text"
                            value={a.model}
                            onChange={(e) => {
                              const next = [...adminAnalysts];
                              next[idx] = { ...a, model: e.target.value };
                              setAdminAnalysts(next);
                            }}
                            placeholder="model id"
                            style={{
                              backgroundColor: 'var(--bg-page)',
                              borderColor: 'var(--border-hairline)',
                              color: 'var(--text-primary)',
                            }}
                            className="h-8 flex-1 rounded-lg border px-2 font-mono text-[11px] outline-none"
                          />
                          <select
                            value={a.providerId}
                            onChange={(e) => {
                              const next = [...adminAnalysts];
                              next[idx] = { ...a, providerId: e.target.value };
                              setAdminAnalysts(next);
                            }}
                            style={{
                              backgroundColor: 'var(--bg-page)',
                              borderColor: 'var(--border-hairline)',
                              color: 'var(--text-primary)',
                            }}
                            className="h-8 rounded-lg border px-2 text-[11px] outline-none"
                          >
                            {(adminCfg?.providers ?? []).map((p) => (
                              <option key={p.id} value={p.id}>
                                {p.label}
                              </option>
                            ))}
                          </select>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Single-Chat Models + Admin Only toggle */}
                  <div className="space-y-2">
                    <h3 className="text-[12px] font-semibold text-[var(--text-primary)]">
                      Model Single Chat ({adminModels.length})
                    </h3>
                    <div className="max-h-44 space-y-1.5 overflow-y-auto pr-1">
                      {adminModels.map((m, idx) => (
                        <div
                          key={m.id}
                          style={{
                            backgroundColor: 'var(--bg-page)',
                            borderColor: 'var(--border-hairline)',
                          }}
                          className="flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-[11px]"
                        >
                          <div className="min-w-0 flex-1">
                            <div className="truncate font-medium text-[var(--text-primary)]">
                              {m.name}
                            </div>
                            <div className="truncate font-mono text-[10px] text-[var(--text-muted)]">
                              {m.id} · {m.providerId}
                            </div>
                          </div>
                          <label className="flex cursor-pointer items-center gap-1 text-[10px] text-[var(--text-secondary)]">
                            <input
                              type="checkbox"
                              checked={m.adminOnly}
                              onChange={(e) => {
                                const next = [...adminModels];
                                next[idx] = { ...m, adminOnly: e.target.checked };
                                setAdminModels(next);
                              }}
                            />
                            <span>Admin Only</span>
                          </label>
                          <button
                            type="button"
                            onClick={() =>
                              setAdminModels((prev) => prev.filter((_, i) => i !== idx))
                            }
                            className="text-[var(--text-muted)] hover:text-red-500"
                            title="Hapus model"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>

                    {/* Add new model row */}
                    <div className="grid grid-cols-1 gap-1.5 pt-1 sm:grid-cols-12">
                      <input
                        type="text"
                        value={newModelId}
                        onChange={(e) => setNewModelId(e.target.value)}
                        placeholder="model id (mis: gemini-3.5-flash-lite)"
                        style={{
                          backgroundColor: 'var(--bg-page)',
                          borderColor: 'var(--border-hairline)',
                          color: 'var(--text-primary)',
                        }}
                        className="h-8 rounded-lg border px-2 font-mono text-[11px] outline-none sm:col-span-5"
                      />
                      <input
                        type="text"
                        value={newModelName}
                        onChange={(e) => setNewModelName(e.target.value)}
                        placeholder="Nama tampilan"
                        style={{
                          backgroundColor: 'var(--bg-page)',
                          borderColor: 'var(--border-hairline)',
                          color: 'var(--text-primary)',
                        }}
                        className="h-8 rounded-lg border px-2 text-[11px] outline-none sm:col-span-3"
                      />
                      <select
                        value={newModelProvider}
                        onChange={(e) => setNewModelProvider(e.target.value)}
                        style={{
                          backgroundColor: 'var(--bg-page)',
                          borderColor: 'var(--border-hairline)',
                          color: 'var(--text-primary)',
                        }}
                        className="h-8 rounded-lg border px-1.5 text-[11px] outline-none sm:col-span-2"
                      >
                        {(adminCfg?.providers ?? []).map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={handleAddModel}
                        style={{
                          backgroundColor: 'var(--bg-raised)',
                          borderColor: 'var(--border-hairline)',
                        }}
                        className="inline-flex h-8 items-center justify-center gap-1 rounded-lg border px-2 text-[11px] font-medium text-[var(--text-primary)] sm:col-span-2"
                      >
                        <Plus className="h-3.5 w-3.5" />
                        <span>Tambah</span>
                      </button>
                    </div>
                    <div className="flex items-center gap-4 text-[11px] text-[var(--text-secondary)]">
                      <label className="flex items-center gap-1.5">
                        <span>Kategori:</span>
                        <select
                          value={newModelGroup}
                          onChange={(e) => setNewModelGroup(e.target.value)}
                          style={{
                            backgroundColor: 'var(--bg-page)',
                            borderColor: 'var(--border-hairline)',
                          }}
                          className="h-7 rounded border px-1.5 text-[11px]"
                        >
                          <option value="fast">Fast &amp; Coding</option>
                          <option value="reasoning">Reasoning &amp; Vision</option>
                        </select>
                      </label>
                      <label className="flex cursor-pointer items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={newModelAdminOnly}
                          onChange={(e) => setNewModelAdminOnly(e.target.checked)}
                        />
                        <span>Kunci khusus Admin Key (Paid)</span>
                      </label>
                    </div>
                  </div>

                  <div className="flex justify-end pt-1">
                    <button
                      type="button"
                      onClick={handleSaveAdminPanel}
                      disabled={adminSaving}
                      style={{
                        backgroundColor: 'var(--accent)',
                        color: 'var(--accent-fg)',
                      }}
                      className="h-8 rounded-lg px-4 text-[12px] font-medium transition-opacity hover:opacity-90 disabled:opacity-50"
                    >
                      {adminSaving ? 'Menyimpan...' : 'Simpan Konfigurasi Server'}
                    </button>
                  </div>
                </>
              )}
            </div>
          )}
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
