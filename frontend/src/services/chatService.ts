import type {
  AdminConfigPayload,
  CouncilRunData,
  JuryEvaluation,
  ModelGroup,
  ModelOption,
  PeerReviewSummary,
  PublicProviderMeta,
  SearchSource,
} from '../types/chat';
import { loadByokKeys } from '../utils/chatStorage';

export interface ExtractedAttachmentText {
  file_name: string;
  text: string;
  category?: string;
}

export interface CouncilStreamCallbacks {
  onInit: (data: {
    mockMode: boolean;
    deepThink: boolean;
    webSearch: boolean;
    analysts: { index: number; label: string; model: string }[];
    juryModel: string;
    synthesisModel: string;
  }) => void;
  onAttachmentText?: (items: ExtractedAttachmentText[]) => void;
  onSearchStart: () => void;
  onSearchResult: (sources: SearchSource[], error?: string) => void;
  onAnalystReasoning: (index: number, delta: string) => void;
  onAnalystChunk: (index: number, delta: string) => void;
  onAnalystDone: (
    index: number,
    status: 'done' | 'error',
    error?: string
  ) => void;
  onPeerReviewStart?: (totalReviewers: number) => void;
  onPeerReviewResult?: (peerReview: PeerReviewSummary) => void;
  onJuryStart: (model: string) => void;
  onJuryResult: (jury: JuryEvaluation) => void;
  onSynthesisStart: (model: string) => void;
  onSynthesisReasoning: (delta: string) => void;
  onSynthesisChunk: (delta: string) => void;
  onSynthesisDone: (savedFile: string) => void;
  onError: (message: string) => void;
}

export interface AnalystMeta {
  index: number;
  label: string;
  model: string;
}

const DEFAULT_ANALYSTS_FALLBACK: AnalystMeta[] = [
  { index: 0, label: 'qwen4-max (Alibaba)', model: 'qwen4-max' },
  { index: 1, label: 'glm-5.4 (Alibaba)', model: 'glm-5.4' },
  {
    index: 2,
    label: 'nemotron-3-ultra-550b (OpenRouter)',
    model: 'nvidia/nemotron-3-ultra-550b-a55b:free',
  },
  { index: 3, label: 'gpt-oss-120b (Groq)', model: 'openai/gpt-oss-120b' },
  {
    index: 4,
    label: 'kimi-k3.1-pro (Alibaba)',
    model: 'kimi-k3.1-pro',
  },
];

let cachedHealthAnalysts: AnalystMeta[] | null = null;

export interface HealthStatus {
  analysts: AnalystMeta[];
  isAdmin: boolean;
  adminKeyConfigured: boolean;
}

export async function fetchHealthStatus(
  backendUrl: string,
  adminKey?: string
): Promise<HealthStatus> {
  try {
    const base = backendUrl.trim().replace(/\/+$/, '');
    const headers: Record<string, string> = {};
    const trimmedKey = adminKey?.trim();
    if (trimmedKey) {
      headers['X-Admin-Key'] = trimmedKey;
    }
    const res = await fetch(`${base}/api/health`, { headers });
    if (!res.ok) {
      return {
        analysts: cachedHealthAnalysts ?? DEFAULT_ANALYSTS_FALLBACK,
        isAdmin: false,
        adminKeyConfigured: false,
      };
    }
    const data = (await res.json()) as {
      analysts?: AnalystMeta[];
      is_admin?: boolean;
      admin_key_configured?: boolean;
    };
    const analysts =
      Array.isArray(data.analysts) && data.analysts.length > 0
        ? data.analysts
        : cachedHealthAnalysts ?? DEFAULT_ANALYSTS_FALLBACK;
    if (Array.isArray(data.analysts) && data.analysts.length > 0) {
      cachedHealthAnalysts = data.analysts;
    }
    return {
      analysts,
      isAdmin: Boolean(data.is_admin),
      adminKeyConfigured: Boolean(data.admin_key_configured),
    };
  } catch {
    // Fallback ke daftar default jika /api/health belum siap
  }
  return {
    analysts: cachedHealthAnalysts ?? DEFAULT_ANALYSTS_FALLBACK,
    isAdmin: false,
    adminKeyConfigured: false,
  };
}

export interface PublicModelsResponse {
  models: ModelOption[];
  providers: PublicProviderMeta[];
}

export async function fetchPublicModels(
  backendUrl: string
): Promise<PublicModelsResponse | null> {
  try {
    const base = backendUrl.trim().replace(/\/+$/, '');
    const res = await fetch(`${base}/api/models`);
    if (!res.ok) return null;
    const data = (await res.json()) as {
      models?: Array<{
        id: string;
        name: string;
        subtitle?: string;
        sub?: string;
        badge?: string;
        group?: string;
        providerId?: string;
        providerLabel?: string;
        adminOnly?: boolean;
        hasServerKey?: boolean;
      }>;
      providers?: PublicProviderMeta[];
    };
    const mappedModels: ModelOption[] = (data.models ?? []).map((m) => ({
      id: m.id,
      name: m.name,
      sub: m.subtitle ?? m.sub ?? '',
      badge: m.badge ?? '',
      providerLabel: m.providerLabel ?? m.providerId ?? '',
      providerId: m.providerId,
      group: (m.group === 'fast' ? 'fast' : 'reasoning') as ModelGroup,
      provider: 'single',
      adminOnly: Boolean(m.adminOnly),
      hasServerKey: Boolean(m.hasServerKey),
    }));
    return {
      models: mappedModels,
      providers: Array.isArray(data.providers) ? data.providers : [],
    };
  } catch {
    return null;
  }
}

export async function fetchAdminConfig(
  backendUrl: string,
  adminKey: string
): Promise<AdminConfigPayload> {
  const base = backendUrl.trim().replace(/\/+$/, '');
  const res = await fetch(`${base}/api/admin/config`, {
    headers: { 'X-Admin-Key': adminKey.trim() },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(String((err as { detail?: string }).detail || 'Gagal memuat konfigurasi admin.'));
  }
  return (await res.json()) as AdminConfigPayload;
}

export async function saveAdminConfig(
  backendUrl: string,
  adminKey: string,
  payload: Record<string, unknown>
): Promise<AdminConfigPayload> {
  const base = backendUrl.trim().replace(/\/+$/, '');
  const res = await fetch(`${base}/api/admin/config`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      'X-Admin-Key': adminKey.trim(),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(String((err as { detail?: string }).detail || 'Gagal menyimpan konfigurasi admin.'));
  }
  return (await res.json()) as AdminConfigPayload;
}

export async function bootstrapAdminKey(
  backendUrl: string,
  adminKey: string
): Promise<void> {
  const base = backendUrl.trim().replace(/\/+$/, '');
  const res = await fetch(`${base}/api/admin/bootstrap`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminKey: adminKey.trim() }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(String((err as { detail?: string }).detail || 'Gagal membuat Admin Key.'));
  }
}

export function createInitialCouncilData(
  mockMode: boolean,
  options?: { deepThink?: boolean; webSearch?: boolean; analysts?: AnalystMeta[] }
): CouncilRunData {
  const sourceAnalysts =
    options?.analysts && options.analysts.length > 0
      ? options.analysts
      : cachedHealthAnalysts ?? DEFAULT_ANALYSTS_FALLBACK;
  return {
    mockMode,
    deepThink: options?.deepThink,
    webSearch: options?.webSearch,
    searchStatus: options?.webSearch ? 'searching' : 'idle',
    analysts: sourceAnalysts.map((a) => ({
      index: a.index,
      label: a.label,
      model: a.model,
      content: '',
      status: 'streaming' as const,
    })),
    juryStatus: 'idle',
    synthesisStatus: 'idle',
  };
}

export interface FileUploadPayload {
  file_name: string;
  file_base64: string;
  mime_type: string;
  size: number;
}

async function fetchSSE(
  url: string,
  body: Record<string, unknown>,
  signal?: AbortSignal,
  adminKey?: string
): Promise<Response> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };
  const trimmedKey = adminKey?.trim();
  if (trimmedKey) {
    headers['X-Admin-Key'] = trimmedKey;
  }
  const byokKeys = loadByokKeys();
  if (Object.keys(byokKeys).length > 0) {
    headers['X-BYOK-Keys'] = JSON.stringify(byokKeys);
  }
  try {
    return await fetch(url, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err instanceof TypeError) {
      throw new Error('Tidak bisa terhubung ke backend.');
    }
    throw err;
  }
}

const SSE_IDLE_TIMEOUT_MS = 60_000;

async function readSSE(
  response: Response,
  onEvent: (eventName: string, payload: Record<string, unknown>) => void
): Promise<void> {
  if (!response.ok) {
    const errText = (await response.text()).trim();
    if (
      (response.status === 502 ||
        response.status === 503 ||
        response.status === 504) &&
      !errText
    ) {
      throw new Error('Backend tidak merespons. Cek terminal dev:all.');
    }
    throw new Error(
      `Backend error (${response.status}): ${errText.slice(0, 250)}`
    );
  }

  const reader = response.body?.getReader();
  if (!reader) {
    throw new Error('SSE stream tidak tersedia dari backend.');
  }

  const decoder = new TextDecoder();
  let buffer = '';
  let receivedDone = false;

  const dispatchEvent = (rawEvent: string) => {
    const lines = rawEvent.split('\n');
    let eventName = 'message';
    const dataLines: string[] = [];

    for (const line of lines) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    }

    if (eventName === 'done') {
      receivedDone = true;
    }

    if (dataLines.length === 0) return;
    let payload: Record<string, unknown> = {};
    try {
      payload = JSON.parse(dataLines.join('\n')) as Record<string, unknown>;
    } catch (err) {
      console.warn(`[SSE] Gagal mengurai JSON pada event "${eventName}":`, err);
      return;
    }

    onEvent(eventName, payload);
  };

  const readWithTimeout = async () => {
    let timerId: ReturnType<typeof setTimeout> | undefined;
    try {
      return await Promise.race([
        reader.read(),
        new Promise<never>((_, reject) => {
          timerId = setTimeout(() => {
            void reader.cancel().catch(() => {});
            reject(new Error('Koneksi stream timeout (tidak ada data diterima).'));
          }, SSE_IDLE_TIMEOUT_MS);
        }),
      ]);
    } finally {
      if (timerId !== undefined) clearTimeout(timerId);
    }
  };

  while (true) {
    const { done, value } = await readWithTimeout();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');

    let boundaryIdx = buffer.indexOf('\n\n');
    while (boundaryIdx !== -1) {
      const rawEvent = buffer.slice(0, boundaryIdx);
      buffer = buffer.slice(boundaryIdx + 2);
      if (rawEvent.trim()) {
        dispatchEvent(rawEvent);
      }
      boundaryIdx = buffer.indexOf('\n\n');
    }
  }

  if (buffer.trim()) {
    dispatchEvent(buffer);
  }

  if (!receivedDone) {
    throw new Error('Stream berakhir sebelum selesai (respons kemungkinan terpotong).');
  }
}

export async function streamCouncilEvaluation(
  kasus: string,
  mockMode: boolean,
  backendUrl: string,
  options: {
    deepThink: boolean;
    webSearch: boolean;
    attachments?: FileUploadPayload[];
    history?: { role: string; content: string }[];
    systemPrompt?: string;
    adminKey?: string;
  },
  callbacks: CouncilStreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const base = backendUrl.trim().replace(/\/+$/, '');
  const endpoint = `${base}/api/evaluate/stream`;

  const response = await fetchSSE(
    endpoint,
    {
      kasus,
      mock_mode: mockMode,
      deep_think: options.deepThink,
      web_search: options.webSearch,
      attachments: options.attachments ?? [],
      history: options.history ?? [],
      system_prompt: options.systemPrompt ?? '',
    },
    signal,
    options.adminKey
  );

  await readSSE(response, (eventName, payload) => {
    switch (eventName) {
      case 'init':
        callbacks.onInit({
          mockMode: Boolean(payload.mock_mode),
          deepThink: Boolean(payload.deep_think),
          webSearch: Boolean(payload.web_search),
          analysts:
            (payload.analysts as {
              index: number;
              label: string;
              model: string;
            }[]) ?? [],
          juryModel: String(payload.jury_model ?? ''),
          synthesisModel: String(payload.synthesis_model ?? ''),
        });
        break;
      case 'attachment_text':
        callbacks.onAttachmentText?.(
          (payload.attachments as ExtractedAttachmentText[]) ?? []
        );
        break;
      case 'search_start':
        callbacks.onSearchStart();
        break;
      case 'search_result':
        callbacks.onSearchResult(
          (payload.sources as SearchSource[]) ?? [],
          payload.error ? String(payload.error) : undefined
        );
        break;
      case 'analyst_reasoning':
        callbacks.onAnalystReasoning(
          Number(payload.index),
          String(payload.delta ?? '')
        );
        break;
      case 'analyst_chunk':
        callbacks.onAnalystChunk(
          Number(payload.index),
          String(payload.delta ?? '')
        );
        break;
      case 'analyst_done':
        callbacks.onAnalystDone(
          Number(payload.index),
          payload.status === 'error' ? 'error' : 'done',
          payload.error ? String(payload.error) : undefined
        );
        break;
      case 'peer_review_start':
        callbacks.onPeerReviewStart?.(Number(payload.total_reviewers ?? 0));
        break;
      case 'peer_review_result':
        callbacks.onPeerReviewResult?.(payload as unknown as PeerReviewSummary);
        break;
      case 'jury_start':
        callbacks.onJuryStart(String(payload.model ?? ''));
        break;
      case 'jury_result':
        callbacks.onJuryResult(payload as unknown as JuryEvaluation);
        break;
      case 'synthesis_start':
        callbacks.onSynthesisStart(String(payload.model ?? ''));
        break;
      case 'synthesis_reasoning':
        callbacks.onSynthesisReasoning(String(payload.delta ?? ''));
        break;
      case 'synthesis_chunk':
        callbacks.onSynthesisChunk(String(payload.delta ?? ''));
        break;
      case 'synthesis_done':
        callbacks.onSynthesisDone(String(payload.saved_file ?? ''));
        break;
      case 'error':
        callbacks.onError(String(payload.message ?? 'Terjadi kesalahan.'));
        break;
      default:
        break;
    }
  });
}

export interface SingleChatStreamCallbacks {
  onInit: (data: {
    mockMode: boolean;
    routedModel: string;
    routedLabel: string;
    provider: string;
  }) => void;
  onAttachmentText?: (items: ExtractedAttachmentText[]) => void;
  onFallback?: (data: {
    fromModel: string;
    toModel: string;
    reason: string;
    fromProvider?: string;
    fromLabel?: string;
    toLabel?: string;
    toProvider?: string;
  }) => void;
  onReasoning: (delta: string) => void;
  onChunk: (delta: string) => void;
  onError: (message: string) => void;
}

export async function streamSingleChat(
  params: {
    model: string;
    messages: { role: string; content: string; image_urls?: string[] }[];
    systemPrompt: string;
    mockMode: boolean;
    backendUrl: string;
    hasAttachments: boolean;
    webSearch: boolean;
    deepThink: boolean;
    fileCategories?: string[];
    attachments?: FileUploadPayload[];
    adminKey?: string;
  },
  callbacks: SingleChatStreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const base = params.backendUrl.trim().replace(/\/+$/, '');
  const response = await fetchSSE(
    `${base}/api/chat/stream`,
    {
      model: params.model,
      messages: params.messages,
      system_prompt: params.systemPrompt,
      mock_mode: params.mockMode,
      has_attachments: params.hasAttachments,
      web_search: params.webSearch,
      deep_think: params.deepThink,
      file_categories: params.fileCategories ?? [],
      attachments: params.attachments ?? [],
    },
    signal,
    params.adminKey
  );

  await readSSE(response, (eventName, payload) => {
    switch (eventName) {
      case 'init':
        callbacks.onInit({
          mockMode: Boolean(payload.mock_mode),
          routedModel: String(payload.routed_model ?? params.model),
          routedLabel: String(
            payload.routed_label ?? payload.routed_model ?? params.model
          ),
          provider: String(payload.provider ?? ''),
        });
        break;
      case 'attachment_text':
        callbacks.onAttachmentText?.(
          (payload.attachments as ExtractedAttachmentText[]) ?? []
        );
        break;
      case 'fallback':
        callbacks.onFallback?.({
          fromModel: String(payload.from_model ?? ''),
          toModel: String(payload.to_model ?? ''),
          reason: String(payload.reason ?? ''),
          fromProvider: payload.from_provider
            ? String(payload.from_provider)
            : undefined,
          fromLabel: payload.from_label ? String(payload.from_label) : undefined,
          toLabel: payload.to_label ? String(payload.to_label) : undefined,
          toProvider: payload.to_provider
            ? String(payload.to_provider)
            : undefined,
        });
        break;
      case 'reasoning':
        callbacks.onReasoning(String(payload.delta ?? ''));
        break;
      case 'chunk':
        callbacks.onChunk(String(payload.delta ?? ''));
        break;
      case 'error':
        callbacks.onError(String(payload.message ?? 'Terjadi kesalahan.'));
        break;
      default:
        break;
    }
  });
}
