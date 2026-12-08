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
  prob_model: Record<string, number>;
  prob_risiko: Record<string, number>;
  skor_sepakat: number;
  confidence: number;
}

export interface CouncilRunData {
  mockMode: boolean;
  deepThink?: boolean;
  webSearch?: boolean;
  searchStatus?: 'idle' | 'searching' | 'done' | 'error';
  searchSources?: SearchSource[];
  searchError?: string;
  analysts: CouncilAnalystPanel[];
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
  group: ModelGroup;
  provider: ProviderType;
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
    badge: '$0 Free',
    providerLabel: 'Vercel',
    group: 'fast',
    provider: 'single',
  },
  {
    id: 'particle-ai/particle-1:free',
    name: 'Particle-1',
    sub: 'Agentic Coding',
    badge: 'Free 1M',
    providerLabel: 'OpenRouter',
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
    sub: 'General',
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
    badge: 'Vision 999K',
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
