export type Role = 'user' | 'assistant';

export type AttachmentCategory = 'image' | 'code' | 'document' | 'general';

export interface Attachment {
  id: string;
  name: string;
  type: string;
  size: number;
  category?: AttachmentCategory;
  previewUrl?: string;
  base64Data?: string;
  extractedText?: string;
  uploadStatus?: 'uploading' | 'ready' | 'error';
  uploadProgress?: number;
  etaText?: string;
}

export interface SearchSource {
  title: string;
  url: string;
  snippet: string;
}

export interface CouncilAnalystPanel {
  index: number;
  label: string;
  model: string;
  reasoning?: string;
  content: string;
  status: 'pending' | 'streaming' | 'done' | 'error';
  error?: string;
}

export interface JuryEvaluation {
  juri_aktif: string;
  juri_dipakai?: string;
  juri_mode?: 'jev' | 'instructor' | 'typesafe_fallback' | 'mock';
  juri_runs?: number;
  prob_model_spread?: number;
  prob_model: Record<string, number>;
  prob_risiko: Record<string, number>;
  skor_sepakat: number | null;
  sepakat_metode?: string;
  confidence: number;
  keputusan_akhir?: string;
}

export interface PeerReviewEntry {
  reviewer: string;
  status: 'done' | 'error';
  ranking: string[];
  critique: string;
  error?: string;
}

export interface PeerReviewSummary {
  enabled: boolean;
  reviewer_count: number;
  total_reviewers?: number;
  scores: Record<string, number>;
  reviews: PeerReviewEntry[];
  error?: string;
}

export interface CouncilRunData {
  mockMode: boolean;
  deepThink?: boolean;
  webSearch?: boolean;
  searchStatus?: 'idle' | 'searching' | 'done' | 'error';
  searchSources?: SearchSource[];
  searchError?: string;
  analysts: CouncilAnalystPanel[];
  peerReviewStatus?: 'idle' | 'running' | 'done' | 'error';
  peerReview?: PeerReviewSummary;
  juryStatus: 'idle' | 'running' | 'done' | 'error';
  juryModel?: string;
  jury?: JuryEvaluation;
  synthesisStatus: 'idle' | 'streaming' | 'done' | 'error';
  synthesisModel?: string;
  synthesisReasoning?: string;
  savedFile?: string;
  error?: string;
}

export interface Message {
  id: string;
  role: Role;
  content: string;
  reasoning?: string;
  routedModel?: string;
  routedProvider?: string;
  routedNote?: string;
  attachments?: Attachment[];
  council?: CouncilRunData;
  createdAt: number;
  isError?: boolean;
  feedback?: 'up' | 'down';
}

export interface Conversation {
  id: string;
  title: string;
  messages: Message[];
  modelId: string;
  createdAt: number;
  updatedAt: number;
}

export type ProviderType = 'council' | 'single';

export type FontFamilyOption = string;

export type LanguageOption = 'id' | 'en';

export type ModelGroup = 'smart' | 'fast' | 'reasoning';

export interface ModelOption {
  id: string;
  name: string;
  sub: string;
  badge: string;
  providerLabel: string;
  providerId?: string;
  group: ModelGroup;
  provider: ProviderType;
  adminOnly?: boolean;
  hasServerKey?: boolean;
}

export type ByokKeysMap = Record<string, string>;

export interface PublicProviderMeta {
  id: string;
  label: string;
  hasServerKey: boolean;
  custom: boolean;
}

export interface AdminProviderEntry {
  id: string;
  label: string;
  baseUrl: string;
  hasKey: boolean;
  maskedKey: string;
  custom: boolean;
}

export interface AdminModelEntry {
  id: string;
  name: string;
  subtitle: string;
  badge: string;
  group: string;
  providerId: string;
  adminOnly: boolean;
  supportsVision: boolean;
}

export interface AdminAnalystEntry {
  label: string;
  model: string;
  providerId: string;
}

export interface AdminConfigPayload {
  providers: AdminProviderEntry[];
  singleModels: AdminModelEntry[];
  councilAnalysts: AdminAnalystEntry[];
}

export interface ApiSettings {
  provider: ProviderType;
  mockMode: boolean;
  backendUrl: string;
  systemPrompt: string;
  fontFamily: FontFamilyOption;
  language: LanguageOption;
  ephemeralMode?: boolean;
}

export const DEFAULT_MODEL_ID = 'auto';

export const DEFAULT_MODELS: ModelOption[] = [
  // Smart Mode
  {
    id: 'auto',
    name: 'Auto',
    sub: 'Smart Router',
    badge: '100% Free',
    providerLabel: 'Auto Router',
    group: 'smart',
    provider: 'single',
  },
  {
    id: 'council-multi-agent',
    name: 'NetCore Engine',
    sub: 'Multi-Agent',
    badge: '5-Agent + Juri',
    providerLabel: 'Multi-Vendor',
    group: 'smart',
    provider: 'council',
  },

  // Fast & Coding
  {
    id: 'qwen/qwen3.8-27b',
    name: 'Qwen 3.8 27B',
    sub: 'Ultra Fast',
    badge: 'Free',
    providerLabel: 'Groq',
    group: 'fast',
    provider: 'single',
  },
  {
    id: 'nvidia/nemotron-3.5-lightning-free',
    name: 'Nemotron 3.5 Lightning',
    sub: 'Fast',
    badge: 'Free',
    providerLabel: 'Vercel',
    group: 'fast',
    provider: 'single',
  },
  {
    id: 'deepseek-v4.1-flash-1017',
    name: 'DeepSeek V4.1 Flash',
    sub: 'Fast',
    badge: '809K · Exp 12 Des',
    providerLabel: 'Alibaba',
    group: 'fast',
    provider: 'single',
  },
  {
    id: 'openai/gpt-oss-120b',
    name: 'GPT-OSS 120B',
    sub: 'Groq Heavy',
    badge: 'Free',
    providerLabel: 'Groq',
    group: 'fast',
    provider: 'single',
  },
  {
    id: 'qwen4-35b-a3b',
    name: 'Qwen 4 35B-A3B',
    sub: 'Lite',
    badge: '1M Free',
    providerLabel: 'Alibaba',
    group: 'fast',
    provider: 'single',
  },
  {
    id: 'alibaba/qwen3.7-flash',
    name: 'Qwen 3.7 Flash',
    sub: 'Vercel Hemat',
    badge: '$0.03/1M',
    providerLabel: 'Vercel',
    group: 'fast',
    provider: 'single',
    adminOnly: true,
  },
  {
    id: 'alibaba/qwen3-coder-30b-a3b',
    name: 'Qwen 3 Coder 30B',
    sub: 'Coding',
    badge: '$0.15/1M',
    providerLabel: 'Vercel',
    group: 'fast',
    provider: 'single',
    adminOnly: true,
  },
  {
    id: 'openai/gpt-5.1-codex-mini',
    name: 'GPT-5.1 Codex Mini',
    sub: 'Coding',
    badge: '$0.25/1M',
    providerLabel: 'Vercel',
    group: 'fast',
    provider: 'single',
    adminOnly: true,
  },
  {
    id: 'mistral/codestral',
    name: 'Codestral',
    sub: 'Coding',
    badge: '$0.30/1M',
    providerLabel: 'Vercel',
    group: 'fast',
    provider: 'single',
    adminOnly: true,
  },
  {
    id: 'alibaba/qwen3-coder-next',
    name: 'Qwen 3 Coder Next',
    sub: 'Coding Heavy',
    badge: '$0.50/1M',
    providerLabel: 'Vercel',
    group: 'fast',
    provider: 'single',
    adminOnly: true,
  },

  // Reasoning & Vision
  {
    id: 'nvidia/nemotron-3-ultra-550b-a55b:free',
    name: 'Nemotron 3 Ultra 550B',
    sub: 'Frontier 550B',
    badge: 'Free',
    providerLabel: 'OpenRouter',
    group: 'reasoning',
    provider: 'single',
  },
  {
    id: 'qwen4-max',
    name: 'Qwen 4 Max',
    sub: 'Reasoning',
    badge: '944K Free',
    providerLabel: 'Alibaba',
    group: 'reasoning',
    provider: 'single',
  },
  {
    id: 'glm-5.4',
    name: 'GLM-5.4',
    sub: 'Reasoning',
    badge: '993K Free',
    providerLabel: 'Alibaba',
    group: 'reasoning',
    provider: 'single',
  },
  {
    id: 'kimi-k3.1-pro',
    name: 'Kimi K3.1 Pro',
    sub: 'Long Context',
    badge: '989K Free',
    providerLabel: 'Alibaba',
    group: 'reasoning',
    provider: 'single',
  },
  {
    id: 'qwen3.8-omni-flash',
    name: 'Qwen 3.8 Omni Flash',
    sub: 'Multimodal',
    badge: '999K · Exp 16 Des',
    providerLabel: 'Alibaba',
    group: 'reasoning',
    provider: 'single',
  },
  {
    id: 'nvidia/nemotron-3.5-super-vl:free',
    name: 'Nemotron 3.5 Super VL',
    sub: 'Vision 120B',
    badge: 'Free',
    providerLabel: 'OpenRouter',
    group: 'reasoning',
    provider: 'single',
  },
];

export const DEFAULT_SETTINGS: ApiSettings = {
  provider: 'single',
  mockMode: true,
  backendUrl: '',
  systemPrompt:
    'You are a concise and accurate AI assistant. Reply in the same language as the user (Indonesian or English) using clean Markdown formatting.',
  fontFamily: 'Lexend Deca',
  language: 'id',
  ephemeralMode: false,
};
