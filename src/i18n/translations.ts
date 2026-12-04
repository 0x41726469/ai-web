import type { LanguageOption } from '../types/chat';

export const TRANSLATIONS = {
  id: {
    sidebar: {
      newChat: 'Chat baru',
      searchPlaceholder: 'Cari',
      noMatches: 'Tidak ada percakapan cocok',
      noHistory: 'Belum ada riwayat',
      today: 'Hari ini',
      yesterday: 'Kemarin',
      last7Days: '7 hari terakhir',
      older: 'Lebih lama',
      renameTitle: 'Ubah judul',
      deleteChat: 'Hapus chat',
      pinSidebar: 'Sematkan sidebar',
      unpinSidebar: 'Lepas sematan sidebar',
      closeSidebar: 'Tutup sidebar',
      aiSettings: 'Pengaturan AI',
      demoLocal: 'Demo lokal',
    },
    header: {
      openSidebar: 'Buka sidebar',
      newChat: 'Chat baru',
      availableModels: 'Model tersedia',
      demoLocal: 'Demo lokal',
      lightTheme: 'Tema terang',
      darkTheme: 'Tema gelap',
    },
    welcome: {
      eyebrow: 'NovaChat workspace',
      title: 'Ruang kerja percakapan AI',
      subtitle:
        'Pilih contoh tugas di bawah atau tulis prompt Anda untuk memulai sesi baru',
      cards: [
        {
          title: 'Komponen React TypeScript',
          subtitle: 'Counter interaktif dengan state fungsional',
          prompt:
            'Buatkan contoh kode komponen React dengan TypeScript yang bersih dan modern',
        },
        {
          title: 'Tabel perbandingan arsitektur',
          subtitle: 'Monolith vs Microservices untuk produk awal',
          prompt:
            'Buatkan tabel perbandingan antara Monolith vs Microservices untuk startup baru',
        },
        {
          title: 'Rencana fitur produk',
          subtitle: 'Susun prioritas dan alur peluncuran',
          prompt:
            'Berikan ide fitur utama dan rencana peluncuran untuk aplikasi produktivitas AI',
        },
        {
          title: 'Draf email progres mingguan',
          subtitle: 'Ringkas untuk tim atau klien',
          prompt:
            'Tulis draf email update progres mingguan yang singkat dan profesional',
        },
      ],
    },
    composer: {
      placeholder: 'Tulis prompt',
      attachFile: 'Lampirkan file',
      stop: 'Hentikan',
      send: 'Kirim',
      keySend: 'kirim',
      keyNewline: 'baris baru',
      disclaimer: 'Periksa kembali keluaran AI sebelum digunakan',
    },
    message: {
      thinking: 'Proses berpikir',
      generating: 'Menyusun respons...',
      copied: 'Tersalin',
      copyAnswer: 'Salin jawaban',
      regenerate: 'Buat ulang jawaban',
      goodResponse: 'Respons sesuai',
      badResponse: 'Respons kurang tepat',
      editMessage: 'Edit pesan',
      cancel: 'Batal',
      resend: 'Kirim ulang',
    },
    markdown: {
      copied: 'Tersalin',
      copy: 'Salin',
    },
    settings: {
      title: 'Pengaturan AI & tampilan',
      providerLabel: 'Sumber model',
      demoLocal: 'Demo lokal',
      demoDesc:
        'Mode demo berjalan lokal di browser tanpa API key. Pilih tab OpenAI / Compat atau Google Gemini untuk menyambungkan ke model nyata.',
      apiKey: 'API Key',
      baseUrl: 'Base URL',
      modelName: 'Nama model',
      openaiHint:
        'Mendukung OpenAI, Groq, OpenRouter, atau Ollama lokal (misal http://localhost:11434/v1). Key disimpan di browser Anda.',
      geminiApiKey: 'Gemini API Key',
      geminiModel: 'Model Gemini',
      fontLabel: 'Font antarmuka',
      languageLabel: 'Bahasa antarmuka',
      systemPrompt: 'System prompt',
      clearHistoryLabel: 'Hapus semua riwayat percakapan',
      clearHistoryBtn: 'Hapus riwayat',
      confirmDelete: 'Konfirmasi hapus',
      cancel: 'Batal',
      save: 'Simpan',
    },
    app: {
      newConversationTitle: 'Percakapan baru',
      analyzeAttachment: 'Analisis lampiran ini',
      genericError: 'Terjadi kesalahan saat menghubungi layanan AI',
    },
  },
  en: {
    sidebar: {
      newChat: 'New chat',
      searchPlaceholder: 'Search',
      noMatches: 'No matching conversations',
      noHistory: 'No history yet',
      today: 'Today',
      yesterday: 'Yesterday',
      last7Days: 'Previous 7 days',
      older: 'Older',
      renameTitle: 'Rename',
      deleteChat: 'Delete chat',
      pinSidebar: 'Pin sidebar',
      unpinSidebar: 'Unpin sidebar',
      closeSidebar: 'Close sidebar',
      aiSettings: 'AI settings',
      demoLocal: 'Local demo',
    },
    header: {
      openSidebar: 'Open sidebar',
      newChat: 'New chat',
      availableModels: 'Available models',
      demoLocal: 'Local demo',
      lightTheme: 'Light theme',
      darkTheme: 'Dark theme',
    },
    welcome: {
      eyebrow: 'NovaChat workspace',
      title: 'AI conversation workspace',
      subtitle:
        'Pick a starting task below or write your prompt to begin a new session',
      cards: [
        {
          title: 'React TypeScript component',
          subtitle: 'Interactive counter with functional state',
          prompt:
            'Create a clean, modern React TypeScript component example',
        },
        {
          title: 'Architecture comparison table',
          subtitle: 'Monolith vs Microservices for an early product',
          prompt:
            'Create a comparison table between Monolith vs Microservices for a new startup',
        },
        {
          title: 'Product feature plan',
          subtitle: 'Organize priorities and launch flow',
          prompt:
            'Give me core feature ideas and a launch plan for an AI productivity app',
        },
        {
          title: 'Weekly progress email draft',
          subtitle: 'Concise update for a team or client',
          prompt:
            'Write a short, professional weekly progress update email draft',
        },
      ],
    },
    composer: {
      placeholder: 'Write a prompt',
      attachFile: 'Attach file',
      stop: 'Stop',
      send: 'Send',
      keySend: 'send',
      keyNewline: 'new line',
      disclaimer: 'Verify AI outputs before using them',
    },
    message: {
      thinking: 'Reasoning',
      generating: 'Generating response...',
      copied: 'Copied',
      copyAnswer: 'Copy response',
      regenerate: 'Regenerate response',
      goodResponse: 'Helpful response',
      badResponse: 'Inaccurate response',
      editMessage: 'Edit message',
      cancel: 'Cancel',
      resend: 'Resend',
    },
    markdown: {
      copied: 'Copied',
      copy: 'Copy',
    },
    settings: {
      title: 'AI & appearance settings',
      providerLabel: 'Model source',
      demoLocal: 'Local demo',
      demoDesc:
        'Demo mode runs locally in your browser without an API key. Select OpenAI / Compat or Google Gemini to connect a live model.',
      apiKey: 'API Key',
      baseUrl: 'Base URL',
      modelName: 'Model name',
      openaiHint:
        'Supports OpenAI, Groq, OpenRouter, or local Ollama (e.g. http://localhost:11434/v1). Keys are stored in your browser.',
      geminiApiKey: 'Gemini API Key',
      geminiModel: 'Gemini model',
      fontLabel: 'Interface font',
      languageLabel: 'Interface language',
      systemPrompt: 'System prompt',
      clearHistoryLabel: 'Clear all conversation history',
      clearHistoryBtn: 'Clear history',
      confirmDelete: 'Confirm delete',
      cancel: 'Cancel',
      save: 'Save',
    },
    app: {
      newConversationTitle: 'New conversation',
      analyzeAttachment: 'Analyze this attachment',
      genericError: 'An error occurred while contacting the AI service',
    },
  },
} as const;

export function getTranslations(language: LanguageOption) {
  return TRANSLATIONS[language] ?? TRANSLATIONS.id;
}
