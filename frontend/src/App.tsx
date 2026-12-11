import gsap from 'gsap';
import { Upload } from 'lucide-react';
import {
  Suspense,
  lazy,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { Composer } from './components/Composer';
import { Header } from './components/Header';
import { IntroSplash } from './components/IntroSplash';
import { Sidebar } from './components/Sidebar';
import { WelcomeScreen } from './components/WelcomeScreen';
import { useAttachments } from './hooks/useAttachments';

const MessageItem = lazy(() =>
  import('./components/MessageItem').then((m) => ({ default: m.MessageItem }))
);
const SettingsModal = lazy(() =>
  import('./components/SettingsModal').then((m) => ({
    default: m.SettingsModal,
  }))
);
const UsageModal = lazy(() =>
  import('./components/UsageModal').then((m) => ({ default: m.UsageModal }))
);
import { useChatStream } from './hooks/useChatStream';
import { fetchHealthStatus, fetchPublicModels } from './services/chatService';
import {
  DEFAULT_MODELS,
  DEFAULT_MODEL_ID,
  DEFAULT_SETTINGS,
  type ApiSettings,
  type Attachment,
  type Conversation,
  type Message,
  type ModelOption,
  type PublicProviderMeta,
} from './types/chat';
import {
  STORAGE_CHATS_KEY,
  STORAGE_SETTINGS_KEY,
  STORAGE_THEME_KEY,
  loadAdminKey,
  loadByokKeys,
  loadJson,
  makeTitle,
  normalizeLoadedConversations,
  sanitizeConversationsForStorage,
  saveAdminKey,
  saveByokKeys,
} from './utils/chatStorage';
import {
  applyGoogleFont,
  getSavedFont,
  normalizeFontName,
} from './utils/fontLoader';
import { makeId } from './utils/id';

export function App() {
  const [conversations, setConversations] = useState<Conversation[]>(() =>
    normalizeLoadedConversations(loadJson<Conversation[]>(STORAGE_CHATS_KEY, []))
  );
  const [activeId, setActiveId] = useState<string | null>(null);
  const [settings, setSettings] = useState<ApiSettings>(() => {
    const saved = loadJson<Partial<ApiSettings>>(STORAGE_SETTINGS_KEY, {});
    return {
      ...DEFAULT_SETTINGS,
      ...saved,
      fontFamily: normalizeFontName(saved.fontFamily ?? getSavedFont()),
    };
  });
  const [selectedModelId, setSelectedModelId] =
    useState<string>(DEFAULT_MODEL_ID);
  const [adminKey, setAdminKey] = useState<string>(() => loadAdminKey());
  const [byokKeys, setByokKeys] = useState<Record<string, string>>(() => loadByokKeys());
  const [dynamicModels, setDynamicModels] = useState<ModelOption[]>([]);
  const [publicProviders, setPublicProviders] = useState<PublicProviderMeta[]>([]);
  const [isAdmin, setIsAdmin] = useState<boolean>(false);
  const [adminKeyConfigured, setAdminKeyConfigured] = useState<boolean>(true);
  const [isDark, setIsDark] = useState<boolean>(() => {
    const saved = localStorage.getItem(STORAGE_THEME_KEY);
    return saved ? saved === 'dark' : true;
  });

  // Unpinned by default on desktop so hovering the left edge smoothly slides the sidebar open via GSAP
  const [isSidebarPinned, setIsSidebarPinned] = useState<boolean>(false);
  const [isHoverOpen, setIsHoverOpen] = useState<boolean>(false);
  const [isMobileOpen, setIsMobileOpen] = useState<boolean>(false);

  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isUsageOpen, setIsUsageOpen] = useState(false);
  const [introDone, setIntroDone] = useState(false);
  const [deepThink, setDeepThink] = useState(false);
  const [webSearch, setWebSearch] = useState(false);

  const hoverCloseTimerRef = useRef<number | null>(null);
  const storageQuotaWarnedRef = useRef(false);
  const hasMountedChatsRef = useRef(false);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const dashboardRef = useRef<HTMLElement>(null);
  const actionCtxRef = useRef<{
    activeConversation: Conversation | null;
    streamingMsgId: string | null;
    selectedModelId: string;
    runTurn: (
      convId: string,
      historyForApi: Message[],
      assistantMsgId: string,
      modelId: string
    ) => Promise<void>;
  } | null>(null);

  const {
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
  } = useAttachments();

  const { streamingMsgId, runAssistantTurn, stopStreaming } = useChatStream({
    settings,
    adminKey,
    deepThink,
    webSearch,
    setConversations,
    setFileError,
  });

  const refreshModels = useCallback(() => {
    void fetchPublicModels(settings.backendUrl).then((res) => {
      if (!res) return;
      if (res.models.length > 0) setDynamicModels(res.models);
      if (res.providers.length > 0) setPublicProviders(res.providers);
    });
  }, [settings.backendUrl]);

  useEffect(() => {
    refreshModels();
  }, [refreshModels]);

  useEffect(() => {
    let cancelled = false;
    void fetchHealthStatus(settings.backendUrl, adminKey).then((status) => {
      if (cancelled) return;
      setIsAdmin(status.isAdmin);
      setAdminKeyConfigured(status.adminKeyConfigured);
      if (!status.isAdmin) {
        setSelectedModelId((curr) => {
          const allModels = dynamicModels.length > 0 ? dynamicModels : DEFAULT_MODELS;
          const found = allModels.find((m) => m.id === curr);
          const hasByok = Boolean(found?.providerId && byokKeys[found.providerId]?.trim());
          return found?.adminOnly && !hasByok ? DEFAULT_MODEL_ID : curr;
        });
      }
    });
    return () => {
      cancelled = true;
    };
  }, [settings.backendUrl, adminKey, dynamicModels, byokKeys]);

  const handleIntroComplete = useCallback(() => {
    setIntroDone(true);
  }, []);

  useEffect(() => {
    if (!introDone || !dashboardRef.current) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        '.dashboard-enter-top',
        { y: -14, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.5, ease: 'power3.out' }
      );
      gsap.fromTo(
        '.dashboard-enter-bottom',
        { y: 20, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.55, delay: 0.14, ease: 'power3.out' }
      );
    }, dashboardRef);

    return () => ctx.revert();
  }, [introDone]);

  useEffect(() => {
    if (!introDone) return;
    const preloadChatChunks = () => {
      void import('./components/MessageItem');
      void import('./components/MarkdownRenderer');
    };
    const w = window as Window & {
      requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number;
      cancelIdleCallback?: (id: number) => void;
    };
    if (typeof w.requestIdleCallback === 'function') {
      const id = w.requestIdleCallback(preloadChatChunks, { timeout: 1500 });
      return () => w.cancelIdleCallback?.(id);
    }
    const timer = window.setTimeout(preloadChatChunks, 500);
    return () => window.clearTimeout(timer);
  }, [introDone]);

  useEffect(() => {
    if (
      window.location.pathname !== '/' ||
      window.location.search ||
      window.location.hash
    ) {
      window.history.replaceState(null, '', '/');
    }
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', isDark);
    localStorage.setItem(STORAGE_THEME_KEY, isDark ? 'dark' : 'light');
  }, [isDark]);

  useEffect(() => {
    if (streamingMsgId) return;
    if (!hasMountedChatsRef.current) {
      hasMountedChatsRef.current = true;
      if (!settings.ephemeralMode) return;
    }
    if (settings.ephemeralMode) {
      try {
        localStorage.removeItem(STORAGE_CHATS_KEY);
      } catch {
        // Ignore storage errors
      }
      return;
    }
    const timer = window.setTimeout(() => {
      try {
        const sanitized = sanitizeConversationsForStorage(conversations);
        localStorage.setItem(STORAGE_CHATS_KEY, JSON.stringify(sanitized));
      } catch {
        if (!storageQuotaWarnedRef.current) {
          storageQuotaWarnedRef.current = true;
          setFileError(
            settings.language === 'en'
              ? 'Warning: Browser storage quota exceeded. Some chat history could not be saved.'
              : 'Peringatan: Penyimpanan browser penuh (kuota terlampaui). Sebagian riwayat chat gagal disimpan.'
          );
        }
      }
    }, 400);
    return () => window.clearTimeout(timer);
  }, [
    conversations,
    streamingMsgId,
    settings.language,
    settings.ephemeralMode,
    setFileError,
  ]);

  useEffect(() => {
    localStorage.setItem(STORAGE_SETTINGS_KEY, JSON.stringify(settings));
    applyGoogleFont(settings.fontFamily);
    document.documentElement.lang = settings.language;
  }, [settings]);

  const handleHoverEnter = useCallback(() => {
    if (hoverCloseTimerRef.current) {
      window.clearTimeout(hoverCloseTimerRef.current);
      hoverCloseTimerRef.current = null;
    }
    setIsHoverOpen(true);
  }, []);

  const handleHoverLeave = useCallback(() => {
    if (hoverCloseTimerRef.current) {
      window.clearTimeout(hoverCloseTimerRef.current);
    }
    hoverCloseTimerRef.current = window.setTimeout(() => {
      setIsHoverOpen(false);
    }, 140);
  }, []);

  const activeConversation = useMemo(
    () => conversations.find((c) => c.id === activeId) ?? null,
    [conversations, activeId]
  );

  useEffect(() => {
    const title = activeConversation?.title?.trim();
    document.title = title ? title : '0xlynnx';
  }, [activeConversation?.title]);

  const isNearBottom = useCallback(() => {
    const el = scrollContainerRef.current;
    if (!el) return true;
    return el.scrollHeight - el.scrollTop - el.clientHeight <= 120;
  }, []);

  const scrollToBottom = useCallback(
    (behavior: ScrollBehavior = 'smooth', onlyIfNearBottom = false) => {
      if (onlyIfNearBottom && !isNearBottom()) return;
      messagesEndRef.current?.scrollIntoView({ behavior });
    },
    [isNearBottom]
  );

  useEffect(() => {
    if (streamingMsgId) {
      scrollToBottom('auto', true);
    }
  }, [activeConversation?.messages, streamingMsgId, scrollToBottom]);

  const handleNewChat = useCallback(() => {
    stopStreaming();
    setActiveId(null);
    setIsMobileOpen(false);
  }, [stopStreaming]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        handleNewChat();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [handleNewChat]);

  const handleSelectConversation = (id: string) => {
    if (streamingMsgId) {
      stopStreaming();
    }
    setActiveId(id);
    const found = conversations.find((c) => c.id === id);
    if (found?.modelId) {
      const isSupported = DEFAULT_MODELS.some(
        (m) => m.id === found.modelId && (!m.adminOnly || isAdmin)
      );
      setSelectedModelId(isSupported ? found.modelId : DEFAULT_MODEL_ID);
    }
    setIsMobileOpen(false);
  };

  const handleDeleteConversation = (id: string) => {
    const target = conversations.find((c) => c.id === id);
    if (
      streamingMsgId &&
      target?.messages.some((m) => m.id === streamingMsgId)
    ) {
      stopStreaming();
    }
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeId === id) {
      setActiveId(null);
    }
  };

  const handleRenameConversation = (id: string, title: string) => {
    setConversations((prev) =>
      prev.map((c) => (c.id === id ? { ...c, title } : c))
    );
  };

  const handleSaveSettings = (next: ApiSettings) => {
    setSettings(next);
  };

  const handleSend = async (text: string, attachments: Attachment[]) => {
    setPendingAttachments([]);
    const now = Date.now();
    const userMessage: Message = {
      id: makeId(),
      role: 'user',
      content: text || (attachments.length ? 'Analisis lampiran ini' : ''),
      attachments: attachments.length ? attachments : undefined,
      createdAt: now,
    };

    const assistantMessage: Message = {
      id: makeId(),
      role: 'assistant',
      content: '',
      createdAt: now + 1,
    };

    let targetConvId = activeId;
    let historyForApi: Message[];

    if (!targetConvId) {
      targetConvId = makeId();
      const newConv: Conversation = {
        id: targetConvId,
        title: makeTitle(userMessage.content),
        modelId: selectedModelId,
        messages: [userMessage, assistantMessage],
        createdAt: now,
        updatedAt: now,
      };
      setConversations((prev) => [newConv, ...prev]);
      setActiveId(targetConvId);
      historyForApi = [userMessage];
    } else {
      const existing = conversations.find((c) => c.id === targetConvId);
      historyForApi = [...(existing?.messages ?? []), userMessage];
      setConversations((prev) =>
        prev.map((c) =>
          c.id === targetConvId
            ? {
                ...c,
                modelId: selectedModelId,
                updatedAt: now,
                messages: [...c.messages, userMessage, assistantMessage],
              }
            : c
        )
      );
    }

    setTimeout(() => scrollToBottom('smooth', false), 50);
    await runAssistantTurn(
      targetConvId,
      historyForApi,
      assistantMessage.id,
      selectedModelId
    );
  };

  const handleRegenerate = useCallback(async () => {
    const ctx = actionCtxRef.current;
    if (!ctx?.activeConversation || ctx.streamingMsgId) return;
    const conv = ctx.activeConversation;
    const msgs = conv.messages;
    const lastUserIdx = [...msgs]
      .reverse()
      .findIndex((m) => m.role === 'user');
    if (lastUserIdx === -1) return;

    const cutIndex = msgs.length - 1 - lastUserIdx;
    const historyForApi = msgs.slice(0, cutIndex + 1);
    const assistantMessage: Message = {
      id: makeId(),
      role: 'assistant',
      content: '',
      createdAt: Date.now(),
    };

    setConversations((prev) =>
      prev.map((c) =>
        c.id === conv.id
          ? {
              ...c,
              updatedAt: Date.now(),
              messages: [...historyForApi, assistantMessage],
            }
          : c
      )
    );

    await ctx.runTurn(
      conv.id,
      historyForApi,
      assistantMessage.id,
      ctx.selectedModelId
    );
  }, []);

  const handleEditUserMessage = useCallback(
    async (messageId: string, newContent: string) => {
      const ctx = actionCtxRef.current;
      if (!ctx?.activeConversation || ctx.streamingMsgId) return;
      const conv = ctx.activeConversation;
      const idx = conv.messages.findIndex((m) => m.id === messageId);
      if (idx === -1) return;

      const updatedUser: Message = {
        ...conv.messages[idx],
        content: newContent,
        createdAt: Date.now(),
      };
      const historyForApi = [...conv.messages.slice(0, idx), updatedUser];
      const assistantMessage: Message = {
        id: makeId(),
        role: 'assistant',
        content: '',
        createdAt: Date.now() + 1,
      };

      setConversations((prev) =>
        prev.map((c) =>
          c.id === conv.id
            ? {
                ...c,
                updatedAt: Date.now(),
                messages: [...historyForApi, assistantMessage],
              }
            : c
        )
      );

      await ctx.runTurn(
        conv.id,
        historyForApi,
        assistantMessage.id,
        ctx.selectedModelId
      );
    },
    []
  );

  useEffect(() => {
    actionCtxRef.current = {
      activeConversation,
      streamingMsgId,
      selectedModelId,
      runTurn: runAssistantTurn,
    };
  });

  const handleFeedback = useCallback(
    (messageId: string, value: 'up' | 'down' | null) => {
      setConversations((prev) =>
        prev.map((c) =>
          c.messages.some((m) => m.id === messageId)
            ? {
                ...c,
                messages: c.messages.map((m) =>
                  m.id === messageId
                    ? { ...m, feedback: value ?? undefined }
                    : m
                ),
              }
            : c
        )
      );
    },
    []
  );

  const handleToggleSidebar = () => {
    if (window.innerWidth >= 768) {
      setIsSidebarPinned((p) => !p);
      setIsHoverOpen(false);
    } else {
      setIsMobileOpen((o) => !o);
    }
  };

  return (
    <div
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      style={{
        backgroundColor: 'var(--bg-page)',
        color: 'var(--text-primary)',
      }}
      className="relative flex h-dvh w-full overflow-hidden"
    >
      <IntroSplash isDark={isDark} onComplete={handleIntroComplete} />

      {isDragging && (
        <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6 backdrop-blur-xs">
          <div
            style={{
              backgroundColor: 'var(--bg-card)',
              borderColor: 'var(--accent)',
            }}
            className="flex flex-col items-center gap-3 rounded-2xl border-2 border-dashed px-10 py-8 text-center shadow-2xl"
          >
            <div
              style={{
                backgroundColor: 'var(--accent-soft)',
                color: 'var(--accent)',
              }}
              className="flex h-12 w-12 items-center justify-center rounded-xl"
            >
              <Upload className="h-6 w-6" strokeWidth={1.5} />
            </div>
            <div className="text-[15px] font-medium text-[var(--text-primary)]">
              {settings.language === 'en'
                ? 'Drop files or images here'
                : 'Lepaskan file atau gambar di sini'}
            </div>
            <div className="font-mono text-[12px] text-[var(--text-muted)]">
              {settings.language === 'en'
                ? 'Attachments will be read automatically'
                : 'Lampiran akan dibaca otomatis'}
            </div>
          </div>
        </div>
      )}

      <Sidebar
        isPinned={isSidebarPinned}
        isHoverOpen={introDone ? isHoverOpen : false}
        isMobileOpen={introDone ? isMobileOpen : false}
        onHoverEnter={handleHoverEnter}
        onHoverLeave={handleHoverLeave}
        onTogglePin={() => {
          setIsSidebarPinned((p) => !p);
          setIsHoverOpen(false);
        }}
        onCloseMobile={() => setIsMobileOpen(false)}
        conversations={conversations}
        activeId={activeId}
        onSelect={handleSelectConversation}
        onNewChat={handleNewChat}
        onDelete={handleDeleteConversation}
        onRename={handleRenameConversation}
        onOpenSettings={() => {
          setIsSettingsOpen(true);
          setIsMobileOpen(false);
        }}
        settings={settings}
      />

      {introDone && (
        <>
          <main ref={dashboardRef} className="flex min-w-0 flex-1 flex-col">
            <div className="dashboard-enter-top">
              <Header
                isSidebarPinned={isSidebarPinned}
                onToggleSidebar={handleToggleSidebar}
                onHoverSidebarOpen={() => {
                  if (window.innerWidth >= 768 && !isSidebarPinned) {
                    handleHoverEnter();
                  }
                }}
                selectedModelId={selectedModelId}
                onSelectModel={(id) => {
                  setSelectedModelId(id);
                }}
                onNewChat={handleNewChat}
                isDark={isDark}
                onToggleTheme={() => setIsDark((d) => !d)}
                settings={settings}
                isAdmin={isAdmin}
                dynamicModels={dynamicModels}
                byokKeys={byokKeys}
                onToggleMockMode={() =>
                  setSettings((prev) => ({ ...prev, mockMode: !prev.mockMode }))
                }
                onOpenUsage={() => setIsUsageOpen(true)}
              />
            </div>

            {/* Chat scroll area */}
            <div
              ref={scrollContainerRef}
              className="flex flex-1 flex-col overflow-y-auto"
            >
              {!activeConversation || activeConversation.messages.length === 0 ? (
                <WelcomeScreen
                  language={settings.language}
                  onSelectPrompt={(prompt) => handleSend(prompt, [])}
                />
              ) : (
                <div className="flex-1 py-4">
                  <Suspense fallback={null}>
                    {activeConversation.messages.map((msg, idx) => {
                      const isLastAssistant =
                        msg.role === 'assistant' &&
                        idx === activeConversation.messages.length - 1;
                      return (
                        <MessageItem
                          key={msg.id}
                          message={msg}
                          language={settings.language}
                          isStreaming={streamingMsgId === msg.id}
                          onRegenerate={
                            isLastAssistant ? handleRegenerate : undefined
                          }
                          onEditUserMessage={handleEditUserMessage}
                          onFeedback={handleFeedback}
                        />
                      );
                    })}
                  </Suspense>
                  <div ref={messagesEndRef} className="h-4" />
                </div>
              )}
            </div>

            {/* Bottom composer */}
            <div className="dashboard-enter-bottom">
              <Composer
                language={settings.language}
                attachments={pendingAttachments}
                fileError={fileError}
                onDismissFileError={() => setFileError(null)}
                onAddFiles={handleAddFiles}
                onRemoveAttachment={handleRemoveAttachment}
                onSend={handleSend}
                onStop={stopStreaming}
                isGenerating={Boolean(streamingMsgId)}
                deepThink={deepThink}
                onToggleDeepThink={() => setDeepThink((v) => !v)}
                webSearch={webSearch}
                onToggleWebSearch={() => setWebSearch((v) => !v)}
              />
            </div>
          </main>

          {isSettingsOpen && (
            <Suspense fallback={null}>
              <SettingsModal
                key={isSettingsOpen ? 'open' : 'closed'}
                isOpen={isSettingsOpen}
                onClose={() => setIsSettingsOpen(false)}
                settings={settings}
                adminKey={adminKey}
                isAdmin={isAdmin}
                adminKeyConfigured={adminKeyConfigured}
                byokKeys={byokKeys}
                publicProviders={publicProviders}
                onSave={handleSaveSettings}
                onSaveAdminKey={(nextKey) => {
                  saveAdminKey(nextKey);
                  setAdminKey(nextKey);
                }}
                onSaveByokKeys={(nextByok) => {
                  saveByokKeys(nextByok);
                  setByokKeys(nextByok);
                }}
                onRefreshModels={refreshModels}
                onAdminKeyBootstrapped={(createdKey) => {
                  saveAdminKey(createdKey);
                  setAdminKey(createdKey);
                  setAdminKeyConfigured(true);
                  setIsAdmin(true);
                }}
                onToggleMockMode={() =>
                  setSettings((prev) => ({ ...prev, mockMode: !prev.mockMode }))
                }
                onClearAllChats={() => {
                  setConversations([]);
                  setActiveId(null);
                }}
              />
            </Suspense>
          )}

          {isUsageOpen && (
            <Suspense fallback={null}>
              <UsageModal
                isOpen={isUsageOpen}
                onClose={() => setIsUsageOpen(false)}
                backendUrl={settings.backendUrl}
                mockMode={settings.mockMode}
              />
            </Suspense>
          )}
        </>
      )}
    </div>
  );
}

export default App;
