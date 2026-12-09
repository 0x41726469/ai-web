# 0xlynnx

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**0xlynnx** is a multi-model AI workspace combining a fast single-model Smart Router with **NetCore Engine**—a 5-agent cross-vendor council featuring Deep Think peer-review, anti-bias jury evaluation, and Chairman synthesis. Built with React 19, TypeScript, Tailwind CSS, and FastAPI, with automatic secret redaction for sensitive infrastructure/NOC workflows.

## Fitur Utama

- **Auto Smart Router (`auto`)**: Pemilihan model otomatis berdasarkan konteks input (gambar, dokumen panjang, kode/konfigurasi jaringan, web search, hingga chat cepat).
- **NetCore Engine (`council-multi-agent`)**: 5 model analis lintas-vendor menjawab paralel (Alibaba, Groq, OpenRouter), dinilai juri anti-bias (anonimisasi + permutasi acak + skor konsensus Jaccard deterministik), lalu disintesis Ketua Sidang.
- **Cross Peer-Review (khusus Deep Think)**: Ronde tinjauan silang antar-analis secara anonim dengan agregasi skor Borda sebelum masuk tahap juri & sintesis.
- **Privasi & Redaksi Otomatis**: Penyamaran IP, MAC, FQDN internal, password, dan SNMP community sebelum dikirim ke juri/provider gratis, serta penguncian model kredit berbayar (`ADMIN_KEY`).
- **Live Vendor Quota Monitor**: Pemantauan kuota real-time untuk OpenRouter, Vercel AI Gateway, dan header rate-limit Groq di modal *Vendor Quota & Usage*.
- **Demo Mode (`MOCK_MODE=True`)**: Simulasi streaming end-to-end 0 token untuk pengujian lokal tanpa API key.

## Prasyarat

- **Python** 3.12+ (direkomendasikan 3.12–3.14 dengan virtual environment)
- **Node.js** 20+ LTS & npm

## Instalasi & Menjalankan (Desktop)

1. **Setup Backend:**
   ```powershell
   python -m venv backend/venv
   backend\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
   ```
2. **Setup Environment:**
   ```powershell
   Copy-Item backend\.env.example backend\.env
   ```
   Isi API key sesuai provider yang dipakai (biarkan `MOCK_MODE=True` untuk mencoba gratis 0 token).
3. **Setup Frontend & Jalankan Dev:**
   ```powershell
   npm install
   npm run dev:all
   ```
   - Frontend: `http://localhost:5173` (proxy `/api` → `http://127.0.0.1:8000`)
   - Backend FastAPI: `http://127.0.0.1:8000`

## Instalasi Ringan (Termux / Android)

Untuk lingkungan Termux/Android yang tidak memasang dependensi berat (`markitdown[pdf,docx,xlsx]`, `supabase`), gunakan `requirements-termux.txt`:

```bash
python -m venv backend/venv
backend/venv/bin/python -m pip install -r backend/requirements-termux.txt
cp backend/.env.example backend/.env
npm install
npm run dev:all
```

## Menjalankan Test & Build

```powershell
# Backend unit tests
backend\venv\Scripts\python.exe -m unittest discover -s backend/tests -v

# Frontend typecheck, lint, dan production build
npx tsc -b --noEmit
npm run lint
npm run build
```

## Struktur Folder

```text
0xlynnx/
├── frontend/
│   ├── index.html
│   ├── public/              # favicon & theme-init
│   └── src/
│       ├── components/      # Header, Sidebar, Composer, MessageItem, CouncilMessageView, Modals
│       ├── hooks/           # useChatStream, useAttachments
│       ├── services/        # chatService (SSE & API client)
│       ├── types/           # TypeScript types & model catalog
│       ├── utils/           # storage, fontLoader, clipboard, attachments
│       └── i18n/            # terjemahan ID & EN
├── backend/
│   ├── api.py               # FastAPI entrypoint & SSE endpoints
│   ├── services/            # orchestrator, config, jury, peer_review, redact, search, usage_tracker, file_parser, reports, demo_provider
│   ├── tests/               # unit tests per modul
│   ├── requirements.txt
│   └── requirements-termux.txt
├── scripts/
│   └── dev.mjs              # runner gabungan backend + frontend
├── LICENSE
└── README.md
```

## Screenshots

> *Placeholder: tambahkan tangkapan layar tampilan Welcome Screen, NetCore Engine (5-Agent + Peer-Review + Juri), dan Vendor Quota & Usage di sini.*
