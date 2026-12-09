# 0xlynnx

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**0xlynnx** is a multi-model AI workspace combining a fast single-model Smart Router with **NetCore Engine**—a 5-agent cross-vendor council featuring Deep Think peer-review, anti-bias jury evaluation, and Chairman synthesis. Built with React 19, TypeScript, Tailwind CSS, and FastAPI, with automatic secret redaction for sensitive infrastructure/NOC workflows.

## Prasyarat & Setup

- **Python**: `Python 3.14.7` (hasil `python --version` dari virtual environment yang digunakan).
- **Node.js**: Node.js LTS + npm.

### 1. Setup Backend (`backend/venv`)

```powershell
python -m venv backend/venv
backend\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

> **Catatan:** `backend/requirements.txt` harus selalu di-`pip freeze` dari virtual environment backend (`backend/venv`), bukan dari Python global.

### 2. Setup Environment

Salin `backend/.env.example` menjadi `backend/.env`, lalu isi API key sesuai provider yang digunakan (untuk pengujian gratis tanpa token, biarkan `MOCK_MODE=true`):

```powershell
Copy-Item backend\.env.example backend\.env
```

### 3. Setup Frontend & Jalankan Dev

```powershell
npm install
npm run dev:all
```

- Frontend berjalan di `http://localhost:5173` (proxy `/api` → `http://127.0.0.1:8000`).
- Backend FastAPI berjalan di `http://127.0.0.1:8000`.

### 4. Keamanan File Konfigurasi Sensitif

- File konfigurasi ber-ekstensi `.rsc`, `.conf`, `.ini`, dan `.cfg` melewati redaksi kredensial di `backend/file_parser.py` serta dirutekan oleh `resolve_auto_route` ke `["qwen4-max", "openai/gpt-oss-120b"]` (menghindari model `:free` OpenRouter).
- **Catatan:** Routing ini hanya *mengurangi*, bukan menghilangkan, risiko retensi data oleh penyedia API pihak ketiga.
