import { useCallback, useRef, useState, type Dispatch, type SetStateAction } from 'react';
import {
  createInitialCouncilData,
  streamCouncilEvaluation,
  streamSingleChat,
  type ExtractedAttachmentText,
} from '../services/chatService';
import type {
  ApiSettings,
  Conversation,
  CouncilRunData,
  Message,
} from '../types/chat';
import { markInterruptedCouncil } from '../utils/chatStorage';

interface UseChatStreamOptions {
  settings: ApiSettings;
  adminKey?: string;
  deepThink: boolean;
  webSearch: boolean;
  setConversations: Dispatch<SetStateAction<Conversation[]>>;
  setFileError: Dispatch<SetStateAction<string | null>>;
}

interface StreamBuffers {
  singleReasoning: string;
  singleContent: string;
  analystReasoning: Map<number, string>;
  analystContent: Map<number, string>;
  synthReasoning: string;
  synthContent: string;
}

function buildDocumentContext(historyForApi: Message[], lastUser?: Message) {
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

  return { keptDocsByMsg, droppedOldDocs };
}

function buildCouncilHistory(historyForApi: Message[], lastUser?: Message) {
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

  return councilHistory;
}

export function useChatStream({
  settings,
  adminKey,
  deepThink,
  webSearch,
  setConversations,
  setFileError,
}: UseChatStreamOptions) {
  const [streamingMsgId, setStreamingMsgId] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const stopStreaming = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const runAssistantTurn = useCallback(
    async (
      convId: string,
      historyForApi: Message[],
      assistantMsgId: string,
      modelId: string
    ) => {
      const controller = new AbortController();
      abortRef.current = controller;
      setStreamingMsgId(assistantMsgId);

      const streamBufRef: StreamBuffers = {
        singleReasoning: '',
        singleContent: '',
        analystReasoning: new Map<number, string>(),
        analystContent: new Map<number, string>(),
        synthReasoning: '',
        synthContent: '',
      };
      let rafId: number | null = null;

      const flushStreamBuffers = () => {
        if (rafId !== null) {
          cancelAnimationFrame(rafId);
          rafId = null;
        }
        const rSingle = streamBufRef.singleReasoning;
        const cSingle = streamBufRef.singleContent;
        const hasAnalyst =
          streamBufRef.analystReasoning.size > 0 ||
          streamBufRef.analystContent.size > 0;
        const rSynth = streamBufRef.synthReasoning;
        const cSynth = streamBufRef.synthContent;

        if (!rSingle && !cSingle && !hasAnalyst && !rSynth && !cSynth) return;

        const analystRCopy = new Map(streamBufRef.analystReasoning);
        const analystCCopy = new Map(streamBufRef.analystContent);
        streamBufRef.singleReasoning = '';
        streamBufRef.singleContent = '';
        streamBufRef.analystReasoning.clear();
        streamBufRef.analystContent.clear();
        streamBufRef.synthReasoning = '';
        streamBufRef.synthContent = '';

        setConversations((prev) =>
          prev.map((c) => {
            if (c.id !== convId) return c;
            return {
              ...c,
              updatedAt: Date.now(),
              messages: c.messages.map((m) => {
                if (m.id !== assistantMsgId) return m;
                let nextMsg = m;
                if (rSingle || cSingle) {
                  nextMsg = {
                    ...nextMsg,
                    ...(rSingle
                      ? { reasoning: (nextMsg.reasoning ?? '') + rSingle }
                      : {}),
                    ...(cSingle ? { content: nextMsg.content + cSingle } : {}),
                  };
                }
                if (hasAnalyst || rSynth || cSynth) {
                  const baseCouncil =
                    nextMsg.council ?? createInitialCouncilData(settings.mockMode);
                  const updatedAnalysts = hasAnalyst
                    ? baseCouncil.analysts.map((panel) => {
                        const ar = analystRCopy.get(panel.index);
                        const ac = analystCCopy.get(panel.index);
                        if (!ar && !ac) return panel;
                        return {
                          ...panel,
                          ...(ar
                            ? { reasoning: (panel.reasoning ?? '') + ar }
                            : {}),
                          ...(ac ? { content: panel.content + ac } : {}),
                        };
                      })
                    : baseCouncil.analysts;
                  nextMsg = {
                    ...nextMsg,
                    council: {
                      ...baseCouncil,
                      analysts: updatedAnalysts,
                      ...(rSynth
                        ? {
                            synthesisReasoning:
                              (baseCouncil.synthesisReasoning ?? '') + rSynth,
                          }
                        : {}),
                    },
                    ...(cSynth ? { content: nextMsg.content + cSynth } : {}),
                  };
                }
                return nextMsg;
              }),
            };
          })
        );
      };

      const scheduleFlush = () => {
        if (rafId !== null) return;
        rafId = requestAnimationFrame(() => {
          rafId = null;
          flushStreamBuffers();
        });
      };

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
                      ...(res.content !== undefined
                        ? { content: res.content }
                        : {}),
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

      const saveExtractedAttachmentTexts = (
        items: ExtractedAttachmentText[]
      ) => {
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
      const { keptDocsByMsg, droppedOldDocs } = buildDocumentContext(
        historyForApi,
        lastUser
      );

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
              adminKey,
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
                streamBufRef.singleReasoning += delta;
                scheduleFlush();
              },
              onChunk: (delta) => {
                streamBufRef.singleContent += delta;
                scheduleFlush();
              },
              onError: (errMsg) => {
                flushStreamBuffers();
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
        const councilHistory = buildCouncilHistory(historyForApi, lastUser);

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
            systemPrompt: settings.systemPrompt,
            adminKey,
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
                council: { ...prev, searchStatus: 'searching' },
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
              streamBufRef.analystReasoning.set(
                index,
                (streamBufRef.analystReasoning.get(index) ?? '') + delta
              );
              scheduleFlush();
            },
            onAnalystChunk: (index, delta) => {
              streamBufRef.analystContent.set(
                index,
                (streamBufRef.analystContent.get(index) ?? '') + delta
              );
              scheduleFlush();
            },
            onAnalystDone: (index, status, error) => {
              flushStreamBuffers();
              updateCouncil((prev) => ({
                council: {
                  ...prev,
                  analysts: prev.analysts.map((panel) =>
                    panel.index === index ? { ...panel, status, error } : panel
                  ),
                },
              }));
            },
            onPeerReviewStart: () => {
              updateCouncil((prev) => ({
                council: { ...prev, peerReviewStatus: 'running' },
              }));
            },
            onPeerReviewResult: (peerReview) => {
              updateCouncil((prev) => ({
                council: {
                  ...prev,
                  peerReviewStatus:
                    peerReview.error && peerReview.reviewer_count === 0
                      ? 'error'
                      : 'done',
                  peerReview,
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
                council: { ...prev, juryStatus: 'done', jury },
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
              streamBufRef.synthReasoning += delta;
              scheduleFlush();
            },
            onSynthesisChunk: (delta) => {
              streamBufRef.synthContent += delta;
              scheduleFlush();
            },
            onSynthesisDone: (savedFile) => {
              flushStreamBuffers();
              updateCouncil((prev) => ({
                council: { ...prev, synthesisStatus: 'done', savedFile },
              }));
            },
            onError: (errMsg) => {
              flushStreamBuffers();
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
        flushStreamBuffers();
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
        setStreamingMsgId(null);
      }
    },
    [adminKey, deepThink, setConversations, setFileError, settings.backendUrl, settings.language, settings.mockMode, settings.systemPrompt, webSearch]
  );

  return {
    streamingMsgId,
    runAssistantTurn,
    stopStreaming,
  };
}
