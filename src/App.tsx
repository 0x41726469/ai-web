import gsap from 'gsap';
import { Cloud, CloudOff, Upload } from 'lucide-react';
import type { User } from '@supabase/supabase-js';
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type DragEvent,
} from 'react';
import { AuthModal } from './components/AuthModal';
import { Composer } from './components/Composer';
import { Header } from './components/Header';
import { IntroSplash } from './components/IntroSplash';
import { MessageItem } from './components/MessageItem';
import { SettingsModal } from './components/SettingsModal';
import { Sidebar } from './components/Sidebar';
import { UsageModal } from './components/UsageModal';
import { WelcomeScreen } from './components/WelcomeScreen';
import {
  clearAllUserConversationsFromDb,
  deleteConversationFromDb,
  fetchUserConversations,
  syncConversationWithMessages,
  upsertConversation,
  upsertMessage,
} from './services/chatStorageService';
import {
  createInitialCouncilData,
  streamCouncilEvaluation,
  streamSingleChat,
  type ExtractedAttachmentText,
} from './services/councilService';
import { supabase } from './services/supabaseClient';
import {
  DEFAULT_MODEL_ID,
  DEFAULT_SETTINGS,
  type ApiSettings,
  type Attachment,
  type Conversation,
  type CouncilRunData,
  type Message,
} from './types/chat';
import {
  applyGoogleFont,
  getSavedFont,
  normalizeFontName,
} from './utils/fontLoader';
import {
  MAX_FILE_SIZE_BYTES,
  MAX_FILES_PER_REQUEST,
  MIN_FILE_SIZE_BYTES,
  processSingleFileWithProgress,
} from './utils/fileAttachments';
import { makeId } from './utils/id';

const STORAGE_CHATS_KEY = '0xlynnx_conversations_v1';
const STORAGE_SETTINGS_KEY = '0xlynnx_settings_v1';
const STORAGE_THEME_KEY = '0xlynnx_theme_v1';

function loadJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function makeTitle(text: string): string {
  const clean = text.replace(/\s+/g, ' ').trim();
  if (!clean) return 'Percakapan baru';
  return clean.length > 42 ? `${clean.slice(0, 42)}...` : clean;
}

function markInterruptedCouncil(
  council: CouncilRunData,
  analystReason: string
): CouncilRunData {
  return {
    ...council,
    searchStatus:
      council.searchStatus === 'searching' ? 'error' : council.searchStatus,
    analysts: council.analysts.map((panel) =>
      panel.status === 'streaming' || panel.status === 'pending'
        ? { ...panel, status: 'error', error: panel.error || analystReason }
        : panel
    ),
    juryStatus: council.juryStatus === 'running' ? 'error' : council.juryStatus,
    synthesisStatus:
      council.synthesisStatus === 'streaming'
        ? 'error'
        : council.synthesisStatus,
  };
}

function sanitizeConversationsForStorage(
  convs: Conversation[]
): Conversation[] {
  return convs.map((conv) => ({
    ...conv,
    messages: conv.messages.map((msg) => {
      if (!msg.attachments || msg.attachments.length === 0) return msg;
      return {
        ...msg,
        attachments: msg.attachments.map(
          ({ base64Data: _b64, previewUrl: _prev, ...rest }) => rest
        ),
      };
    }),
  }));
}

function normalizeLoadedConversations(convs: Conversation[]): Conversation[] {
  return convs.map((conv) => ({
    ...conv,
    messages: conv.messages.map((msg) => {
      if (!msg.council) return msg;
      return {
        ...msg,
        council: markInterruptedCouncil(msg.council, 'Terhenti saat muat ulang'),
      };
    }),
  }));
}

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [isAuthOpen, setIsAuthOpen] = useState(false);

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
  const [selectedModelId, setSelectedModelId] = useState<string>(
    DEFAULT_MODEL_ID
  );
  const [isDark, setIsDark] = useState<boolean>(() => {
    const saved = localStorage.getItem(STORAGE_THEME_KEY);
    return saved ? saved === 'dark' : true;
  });

  const [isSidebarPinned, setIsSidebarPinned] = useState<boolean>(false);
  const [isHoverOpen, setIsHoverOpen] = useState<boolean>(false);
  const [isMobileOpen, setIsMobileOpen] = useState<boolean>(false);

  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isUsageOpen, setIsUsageOpen] = useState(false);
  const [introDone, setIntroDone] = useState(false);
  const [deepThink, setDeepThink] = useState(false);
  const [webSearch, setWebSearch] = useState(false);
  const [streamingMsgId, setStreamingMsgId] = useState<string | null>(null);
  const [pendingAttachments, setPendingAttachments] = useState<Attachment[]>([]);
  const [fileError, setFileError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const hoverCloseTimerRef = useRef<number | null>(null);
  const dragCounterRef = useRef(0);
  const pendingCountRef = useRef(0);
  const storageQuotaWarnedRef = useRef(false);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const dashboardRef = useRef<HTMLElement>(null);
  const conversationsRef = useRef<Conversation[]>(conversations);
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

  useEffect(() => {
    conversationsRef.current = conversations;
  }, [conversations]);

  useEffect(() => {
    pendingCountRef.current = pendingAttachments.length;
  }, [pendingAttachments.length]);

  // Supabase Auth session listener + auto-load cloud history
  useEffect(() => {
    let mounted = true;

    const loadCloudData = async (currentUser: User | null) => {
      if (!mounted) return;
      setUser(currentUser);
      if (currentUser) {
        const cloudConvs = await fetchUserConversations(currentUser.id);
        if (!mounted) return;
        if (cloudConvs.length > 0) {
          setConversations(normalizeLoadedConversations(cloudConvs));
        } else {
          // Migrasi otomatis chat lokal pertama kali saat akun baru login
          const localConvs = conversationsRef.current;
          for (const c of localConvs) {
            await syncConversationWithMessages(currentUser.id, c);
          }
        }
      }
    };

    supabase.auth.getSession().then(({ data }) => {
      loadCloudData(data.session?.user ?? null);
    });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      loadCloudData(session?.user ?? null);
    });

    return () => {
      mounted = false;
      subscription.unsubscribe();
    };
  }, []);

  const handleIntroComplete = useCallback(() => {
    setIntroDone(true);
  }, []);

  useLayoutEffect(() => {
    if (!introDone || !dashboardRef.current) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        '.dashboard-enter-top',
        { y: -12, autoAlpha: 0 },
        { y: 0, autoAlpha: 1, duration: 0.55, ease: 'power3.out', clearProps: 'transform' }
      );
      gsap.fromTo(
        '.dashboard-enter-bottom',
        { y: 16, autoAlpha: 0 },
        { y: 0, autoAlpha: 1, duration: 0.6, delay: 0.1, ease: 'power3.out', clearProps: 'transform' }
      );
      gsap.fromTo(
        '.dashboard-enter-body',
        { autoAlpha: 0 },
        { autoAlpha: 1, duration: 0.5, delay: 0.05, ease: 'power2.out' }
      );
    }, dashboardRef);

    return () => ctx.revert();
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
  }, [conversations, streamingMsgId, settings.language]);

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
    abortRef.current?.abort();
    setStreamingMsgId(null);
    setActiveId(null);
    setIsMobileOpen(false);
  }, []);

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
      abortRef.current?.abort();
      setStreamingMsgId(null);
    }
    setActiveId(id);
    const found = conversations.find((c) => c.id === id);
    if (found?.modelId) {
      setSelectedModelId(found.modelId);
    }
    setIsMobileOpen(false);
  };

  const handleDeleteConversation = (id: string) => {
    const target = conversations.find((c) => c.id === id);
    if (
      streamingMsgId &&
      target?.messages.some((m) => m.id === streamingMsgId)
    ) {
      abortRef.current?.abort();
      setStreamingMsgId(null);
    }
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeId === id) {
      setActiveId(null);
    }
    if (user) {
      void deleteConversationFromDb(id);
    }
  };

  const handleRenameConversation = (id: string, title: string) => {
    setConversations((prev) =>
      prev.map((c) => {
        if (c.id !== id) return c;
        const updated = { ...c, title };
        if (user) void upsertConversation(user.id, updated);
        return updated;
      })
    );
  };

  const handleSaveSettings = (next: ApiSettings) => {
    setSettings(next);
  };

  const runAssistantTurn = async (
    convId: string,
    historyForApi: Message[],
    assistantMsgId: string,
    modelId: string
  ) => {
    const controller = new AbortController();
    abortRef.current = controller;
    setStreamingMsgId(assistantMsgId);

    const updateAssistant = (patch: Partial<Message>) => {
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId
            ? {
                ...c,
                updatedAt: Date.now(),
                messages: c.messages.map((m) =>
                  m.id === assistantMsgId ? { ...m, ...patch } : m
                ),
              }
            : c
        )
      );
    };

    const updateCouncil = (
      updater: (prev: CouncilRunData, currentContent: string) => {
        council: CouncilRunData;
        content?: string;
      }
    ) => {
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId
            ? {
                ...c,
                updatedAt: Date.now(),
                messages: c.messages.map((m) => {
                  if (m.id !== assistantMsgId) return m;
                  const baseCouncil =
                    m.council ?? createInitialCouncilData(settings.mockMode);
                  const res = updater(baseCouncil, m.content);
                  return {
                    ...m,
                    council: res.council,
                    ...(res.content !== undefined ? { content: res.content } : {}),
                  };
                }),
              }
            : c
        )
      );
    };

    const applySingleError = (errMsg: string) => {
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId
            ? {
                ...c,
                updatedAt: Date.now(),
                messages: c.messages.map((m) => {
                  if (m.id !== assistantMsgId) return m;
                  if (m.content.trim().length > 0) {
                    return {
                      ...m,
                      content: `${m.content}\n\n> **Error:** ${errMsg}`,
                      isError: false,
                    };
                  }
                  return { ...m, content: errMsg, isError: true };
                }),
              }
            : c
        )
      );
    };

    const lastUser = [...historyForApi]
      .reverse()
      .find((m) => m.role === 'user');
    const kasus = lastUser?.content ?? '';
    const hasImages = Boolean(
      lastUser?.attachments?.some(
        (a) => a.category === 'image' || Boolean(a.previewUrl)
      )
    );

    const saveExtractedAttachmentTexts = (items: ExtractedAttachmentText[]) => {
      if (!lastUser || items.length === 0) return;
      const byName = new Map(items.map((i) => [i.file_name, i.text]));
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId
            ? {
                ...c,
                messages: c.messages.map((m) =>
                  m.id === lastUser.id && m.attachments
                    ? {
                        ...m,
                        attachments: m.attachments.map((att) =>
                          byName.has(att.name)
                            ? { ...att, extractedText: byName.get(att.name) }
                            : att
                        ),
                      }
                    : m
                ),
              }
            : c
        )
      );
    };

    const allUploadAttachments =
      lastUser?.attachments
        ?.filter((a) => Boolean(a.base64Data) && !a.extractedText)
        .map((a) => ({
          file_name: a.name,
          file_base64: a.base64Data ?? '',
          mime_type: a.type,
          size: a.size,
          category: a.category,
        })) ?? [];

    const useCouncil = modelId === 'council-multi-agent';

    const MAX_HISTORY_DOC_CHARS = 60_000;
    const docEntries: { msgIdx: number; name: string; text: string }[] = [];
    historyForApi.forEach((m, msgIdx) => {
      const isLastUserMsg = lastUser && m.id === lastUser.id;
      m.attachments?.forEach((a) => {
        if (isLastUserMsg && a.base64Data && !a.extractedText) return;
        if (a.extractedText) {
          docEntries.push({ msgIdx, name: a.name, text: a.extractedText });
        }
      });
    });

    let remainingDocBudget = MAX_HISTORY_DOC_CHARS;
    let droppedOldDocs = false;
    const keptDocsByMsg = new Map<number, string[]>();
    for (let i = docEntries.length - 1; i >= 0; i -= 1) {
      const entry = docEntries[i];
      if (remainingDocBudget <= 0) {
        droppedOldDocs = true;
        continue;
      }
      let txt = entry.text;
      if (txt.length > remainingDocBudget) {
        txt = txt.slice(0, remainingDocBudget) + '\n\n[dipotong]';
        remainingDocBudget = 0;
        droppedOldDocs = true;
      } else {
        remainingDocBudget -= txt.length;
      }
      const list = keptDocsByMsg.get(entry.msgIdx) ?? [];
      list.unshift(`\n\n[Isi Dokumen: ${entry.name}]\n\`\`\`\n${txt}\n\`\`\``);
      keptDocsByMsg.set(entry.msgIdx, list);
    }

    try {
      if (!useCouncil) {
        const apiMessages = historyForApi.map((m, msgIdx) => {
          const imgs = m.attachments
            ?.map((a) => a.previewUrl)
            .filter((u): u is string => Boolean(u));
          const docBlocks = keptDocsByMsg.get(msgIdx) ?? [];
          const omittedNote =
            droppedOldDocs && msgIdx === historyForApi.length - 1
              ? '\n\n[Catatan: sebagian lampiran lama dilewati karena batas 60.000 karakter]'
              : '';
          return {
            role: m.role,
            content: `${m.content}${docBlocks.join('')}${omittedNote}`,
            ...(imgs && imgs.length > 0 ? { image_urls: imgs } : {}),
          };
        });

        const singleUploadAttachments = allUploadAttachments
          .filter((a) => a.category !== 'image')
          .map(({ file_name, file_base64, mime_type, size }) => ({
            file_name,
            file_base64,
            mime_type,
            size,
          }));

        const fileCategories =
          lastUser?.attachments
            ?.map((a) => a.category)
            .filter((c): c is NonNullable<typeof c> => Boolean(c)) ?? [];

        await streamSingleChat(
          {
            model: modelId,
            messages: apiMessages,
            systemPrompt: settings.systemPrompt,
            mockMode: settings.mockMode,
            backendUrl: settings.backendUrl,
            hasAttachments: hasImages,
            webSearch,
            deepThink,
            fileCategories,
            attachments: singleUploadAttachments,
          },
          {
            onInit: (initData) => {
              updateAssistant({
                routedModel: initData.routedLabel,
                routedProvider: initData.provider,
                content: '',
              });
            },
            onAttachmentText: saveExtractedAttachmentTexts,
            onFallback: (fb) => {
              const sourceName =
                fb.fromProvider || fb.fromLabel || fb.fromModel;
              const targetName = fb.toLabel || fb.toModel;
              updateAssistant({
                routedNote: `${sourceName} gagal (${fb.reason}), pakai ${targetName}`,
              });
            },
            onReasoning: (delta) => {
              setConversations((prev) =>
                prev.map((c) =>
                  c.id === convId
                    ? {
                        ...c,
                        updatedAt: Date.now(),
                        messages: c.messages.map((m) =>
                          m.id === assistantMsgId
                            ? { ...m, reasoning: (m.reasoning ?? '') + delta }
                            : m
                        ),
                      }
                    : c
                )
              );
            },
            onChunk: (delta) => {
              setConversations((prev) =>
                prev.map((c) =>
                  c.id === convId
                    ? {
                        ...c,
                        updatedAt: Date.now(),
                        messages: c.messages.map((m) =>
                          m.id === assistantMsgId
                            ? { ...m, content: m.content + delta }
                            : m
                        ),
                      }
                    : c
                )
              );
            },
            onError: (errMsg) => {
              applySingleError(errMsg);
            },
          },
          controller.signal
        );
        return;
      }

      if (hasImages) {
        setFileError(
          settings.language === 'en'
            ? 'Note: Image attachments are ignored in NetCore Engine (only text and documents are processed).'
            : 'Catatan: Lampiran gambar tidak dipakai di NetCore Engine (hanya teks dan dokumen yang diproses).'
        );
      }

      const councilUploadAttachments = allUploadAttachments.map(
        ({ file_name, file_base64, mime_type, size }) => ({
          file_name,
          file_base64,
          mime_type,
          size,
        })
      );

      const councilDocBlocks = lastUser
        ? keptDocsByMsg.get(historyForApi.length - 1) ?? []
        : [];
      const councilKasus = `${kasus}${councilDocBlocks.join('')}`.trim();

      const priorMsgs = lastUser
        ? historyForApi.filter((m) => m.id !== lastUser.id)
        : historyForApi;
      const councilHistory: { role: string; content: string }[] = [];
      let historyBudget = 3000;
      for (
        let i = Math.max(0, priorMsgs.length - 4);
        i < priorMsgs.length && historyBudget > 0;
        i += 1
      ) {
        const txt = priorMsgs[i].content.trim();
        if (!txt) continue;
        const clipped = txt.slice(0, historyBudget);
        historyBudget -= clipped.length;
        councilHistory.push({ role: priorMsgs[i].role, content: clipped });
      }

      updateAssistant({
        council: createInitialCouncilData(settings.mockMode, {
          deepThink,
          webSearch,
        }),
        content: '',
      });

      await streamCouncilEvaluation(
        councilKasus,
        settings.mockMode,
        settings.backendUrl,
        {
          deepThink,
          webSearch,
          attachments: councilUploadAttachments,
          history: councilHistory,
        },
        {
          onAttachmentText: saveExtractedAttachmentTexts,
          onInit: (initData) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                mockMode: initData.mockMode,
                deepThink: initData.deepThink,
                webSearch: initData.webSearch,
                juryModel: initData.juryModel,
                synthesisModel: initData.synthesisModel,
                analysts: initData.analysts.map((a) => ({
                  index: a.index,
                  label: a.label,
                  model: a.model,
                  content: '',
                  status: 'streaming',
                })),
              },
            }));
          },
          onSearchStart: () => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                searchStatus: 'searching',
              },
            }));
          },
          onSearchResult: (sources, error) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                searchStatus: error ? 'error' : 'done',
                searchSources: sources,
                searchError: error,
              },
            }));
          },
          onAnalystReasoning: (index, delta) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                analysts: prev.analysts.map((panel) =>
                  panel.index === index
                    ? {
                        ...panel,
                        reasoning: (panel.reasoning ?? '') + delta,
                      }
                    : panel
                ),
              },
            }));
          },
          onAnalystChunk: (index, delta) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                analysts: prev.analysts.map((panel) =>
                  panel.index === index
                    ? { ...panel, content: panel.content + delta }
                    : panel
                ),
              },
            }));
          },
          onAnalystDone: (index, status, error) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                analysts: prev.analysts.map((panel) =>
                  panel.index === index
                    ? { ...panel, status, error }
                    : panel
                ),
              },
            }));
          },
          onJuryStart: (model) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                juryStatus: 'running',
                juryModel: model || prev.juryModel,
              },
            }));
          },
          onJuryResult: (jury) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                juryStatus: 'done',
                jury,
              },
            }));
          },
          onSynthesisStart: (model) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                synthesisStatus: 'streaming',
                synthesisModel: model || prev.synthesisModel,
              },
            }));
          },
          onSynthesisReasoning: (delta) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                synthesisReasoning: (prev.synthesisReasoning ?? '') + delta,
              },
            }));
          },
          onSynthesisChunk: (delta) => {
            updateCouncil((prev, currentContent) => ({
              council: prev,
              content: currentContent + delta,
            }));
          },
          onSynthesisDone: (savedFile) => {
            updateCouncil((prev) => ({
              council: {
                ...prev,
                synthesisStatus: 'done',
                savedFile,
              },
            }));
          },
          onError: (errMsg) => {
            updateCouncil((prev) => ({
              council: {
                ...markInterruptedCouncil(prev, errMsg),
                error: errMsg,
              },
            }));
          },
        },
        controller.signal
      );
    } catch (err) {
      if ((err as Error)?.name === 'AbortError') {
        if (useCouncil) {
          updateCouncil((prev) => ({
            council: markInterruptedCouncil(prev, 'Dibatalkan'),
          }));
        }
        return;
      }
      const message =
        err instanceof Error
          ? err.message
          : 'Terjadi kesalahan saat menghubungi layanan AI';
      if (useCouncil) {
        updateCouncil((prev) => ({
          council: {
            ...markInterruptedCouncil(prev, message),
            error: message,
          },
        }));
      } else {
        applySingleError(message);
      }
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      setStreamingMsgId(null);

      // Sync hasil akhir turn ini ke Supabase jika user sedang login
      if (user) {
        setTimeout(() => {
          const latestConv = conversationsRef.current.find((c) => c.id === convId);
          if (latestConv) {
            void syncConversationWithMessages(user.id, latestConv);
          }
        }, 100);
      }
    }
  };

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

    if (rejected.length > 0) {
      setFileError(rejected.join(' · '));
    } else {
      setFileError(null);
    }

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

  const handleDragEnter = (e: DragEvent<HTMLDivElement>) => {
    if (!e.dataTransfer?.types?.includes('Files')) return;
    e.preventDefault();
    e.stopPropagation();
    dragCounterRef.current += 1;
    setIsDragging(true);
  };

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    if (!e.dataTransfer?.types?.includes('Files')) return;
    e.preventDefault();
    e.stopPropagation();
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    if (!e.dataTransfer?.types?.includes('Files')) return;
    e.preventDefault();
    e.stopPropagation();
    dragCounterRef.current = Math.max(0, dragCounterRef.current - 1);
    if (dragCounterRef.current === 0) {
      setIsDragging(false);
    }
  };

  const handleDrop = async (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounterRef.current = 0;
    setIsDragging(false);
    const files = Array.from(e.dataTransfer?.files ?? []);
    if (files.length > 0) {
      await handleAddFiles(files);
    }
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
      if (user) {
        void upsertConversation(user.id, newConv);
        void upsertMessage(targetConvId, userMessage);
      }
    } else {
      const existing = conversations.find((c) => c.id === targetConvId);
      historyForApi = [...(existing?.messages ?? []), userMessage];
      setConversations((prev) =>
        prev.map((c) => {
          if (c.id !== targetConvId) return c;
          const updatedConv = {
            ...c,
            modelId: selectedModelId,
            updatedAt: now,
            messages: [...c.messages, userMessage, assistantMessage],
          };
          if (user) {
            void upsertConversation(user.id, updatedConv);
            void upsertMessage(targetConvId!, userMessage);
          }
          return updatedConv;
        })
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
                messages: c.messages.map((m) => {
                  if (m.id !== messageId) return m;
                  const updatedMsg = { ...m, feedback: value ?? undefined };
                  if (user) void upsertMessage(c.id, updatedMsg);
                  return updatedMsg;
                }),
              }
            : c
        )
      );
    },
    [user]
  );

  const handleStop = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreamingMsgId(null);
  };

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
            <div className="dashboard-enter-top invisible relative opacity-0">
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
                onToggleMockMode={() =>
                  setSettings((prev) => ({ ...prev, mockMode: !prev.mockMode }))
                }
                onOpenUsage={() => setIsUsageOpen(true)}
                user={user}
                onOpenAuth={() => setIsAuthOpen(true)}
              />
            </div>

            {/* Chat scroll area */}
            <div
              ref={scrollContainerRef}
              className="dashboard-enter-body invisible flex flex-1 flex-col overflow-y-auto opacity-0"
            >
              {!activeConversation || activeConversation.messages.length === 0 ? (
                <WelcomeScreen
                  language={settings.language}
                  onSelectPrompt={(prompt) => handleSend(prompt, [])}
                />
              ) : (
                <div className="flex-1 py-4">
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
                        onRegenerate={isLastAssistant ? handleRegenerate : undefined}
                        onEditUserMessage={handleEditUserMessage}
                        onFeedback={handleFeedback}
                      />
                    );
                  })}
                  <div ref={messagesEndRef} className="h-4" />
                </div>
              )}
            </div>

            {/* Bottom composer */}
            <div className="dashboard-enter-bottom invisible opacity-0">
              <Composer
                language={settings.language}
                attachments={pendingAttachments}
                fileError={fileError}
                onDismissFileError={() => setFileError(null)}
                onAddFiles={handleAddFiles}
                onRemoveAttachment={handleRemoveAttachment}
                onSend={handleSend}
                onStop={handleStop}
                isGenerating={Boolean(streamingMsgId)}
                deepThink={deepThink}
                onToggleDeepThink={() => setDeepThink((v) => !v)}
                webSearch={webSearch}
                onToggleWebSearch={() => setWebSearch((v) => !v)}
              />
            </div>
          </main>

          <AuthModal
            isOpen={isAuthOpen}
            onClose={() => setIsAuthOpen(false)}
            user={user}
            language={settings.language}
          />

          <SettingsModal
            key={isSettingsOpen ? 'open' : 'closed'}
            isOpen={isSettingsOpen}
            onClose={() => setIsSettingsOpen(false)}
            settings={settings}
            onSave={handleSaveSettings}
            onClearAllChats={() => {
              setConversations([]);
              setActiveId(null);
              if (user) {
                void clearAllUserConversationsFromDb(user.id);
              }
            }}
          />

          <UsageModal
            isOpen={isUsageOpen}
            onClose={() => setIsUsageOpen(false)}
            backendUrl={settings.backendUrl}
            mockMode={settings.mockMode}
          />
        </>
      )}
    </div>
  );
}

export default App;
