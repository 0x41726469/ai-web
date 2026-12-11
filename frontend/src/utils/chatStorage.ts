import type { Conversation, CouncilRunData } from '../types/chat';

export const STORAGE_CHATS_KEY = 'novachat_conversations_v1';
export const STORAGE_SETTINGS_KEY = 'novachat_settings_v1';
export const STORAGE_THEME_KEY = 'novachat_theme_v1';
export const STORAGE_ADMIN_KEY = 'novachat_admin_key_v1';
export const STORAGE_BYOK_KEYS = 'novachat_byok_keys_v1';

export function loadByokKeys(): Record<string, string> {
  try {
    const raw = localStorage.getItem(STORAGE_BYOK_KEYS);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {};
    const out: Record<string, string> = {};
    for (const [k, v] of Object.entries(parsed)) {
      const pid = String(k || '').trim().toLowerCase();
      const val = String(v || '').trim();
      if (pid && val) out[pid] = val;
    }
    return out;
  } catch {
    return {};
  }
}

export function saveByokKeys(keys: Record<string, string>): void {
  try {
    const cleaned: Record<string, string> = {};
    for (const [k, v] of Object.entries(keys || {})) {
      const pid = String(k || '').trim().toLowerCase();
      const val = String(v || '').trim();
      if (pid && val) cleaned[pid] = val;
    }
    if (Object.keys(cleaned).length > 0) {
      localStorage.setItem(STORAGE_BYOK_KEYS, JSON.stringify(cleaned));
    } else {
      localStorage.removeItem(STORAGE_BYOK_KEYS);
    }
  } catch {
    // Ignore storage access errors
  }
}

export function loadAdminKey(): string {
  try {
    return (localStorage.getItem(STORAGE_ADMIN_KEY) ?? '').trim();
  } catch {
    return '';
  }
}

export function saveAdminKey(key: string): void {
  try {
    const trimmed = key.trim();
    if (trimmed) {
      localStorage.setItem(STORAGE_ADMIN_KEY, trimmed);
    } else {
      localStorage.removeItem(STORAGE_ADMIN_KEY);
    }
  } catch {
    // Ignore storage access errors
  }
}

export function loadJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

export function makeTitle(text: string): string {
  const clean = text.replace(/\s+/g, ' ').trim();
  if (!clean) return 'Percakapan baru';
  return clean.length > 42 ? `${clean.slice(0, 42)}...` : clean;
}

export function markInterruptedCouncil(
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
    peerReviewStatus:
      council.peerReviewStatus === 'running'
        ? 'error'
        : council.peerReviewStatus,
    synthesisStatus:
      council.synthesisStatus === 'streaming'
        ? 'error'
        : council.synthesisStatus,
  };
}

export function sanitizeConversationsForStorage(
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

export function normalizeLoadedConversations(
  convs: Conversation[]
): Conversation[] {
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
