import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const rootDir = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const backendDir = resolve(rootDir, 'backend');
const isWin = process.platform === 'win32';

const venvPythonRel = isWin ? ['Scripts', 'python.exe'] : ['bin', 'python'];
const candidateVenvs = [
  resolve(backendDir, 'venv', ...venvPythonRel),
  resolve(backendDir, '.venv', ...venvPythonRel),
  resolve(rootDir, 'venv', ...venvPythonRel),
  resolve(rootDir, '.venv', ...venvPythonRel),
];
const foundVenv = candidateVenvs.find((p) => existsSync(p));
const pythonBin = foundVenv ?? 'python';

if (!foundVenv) {
  console.warn(
    '[dev:all] PERINGATAN: Virtual environment Python tidak ditemukan; memakai `python` global.\n' +
      '           Buat venv dengan: python -m venv backend/venv\n' +
      '           Lalu install dependensi: backend\\venv\\Scripts\\python.exe -m pip install -r backend/requirements.txt'
  );
}

const backendPort = process.env.BACKEND_PORT || '8001';

console.log(`[dev:all] Starting FastAPI backend on port ${backendPort} (${pythonBin})...`);
const backend = spawn(
  pythonBin,
  ['-m', 'uvicorn', 'api:app', '--host', '127.0.0.1', '--port', backendPort, '--reload'],
  { cwd: backendDir, stdio: 'inherit' }
);

const viteBin = resolve(rootDir, 'node_modules', 'vite', 'bin', 'vite.js');
console.log('[dev:all] Starting Vite frontend...');
const frontendEnv = { ...process.env, BACKEND_PORT: backendPort };
const frontend = existsSync(viteBin)
  ? spawn(process.execPath, [viteBin, '--port', '5173'], {
      cwd: rootDir,
      stdio: 'inherit',
      env: frontendEnv,
    })
  : spawn('npx', ['vite', '--port', '5173'], {
      cwd: rootDir,
      stdio: 'inherit',
      shell: isWin,
      env: frontendEnv,
    });

function killProcessTree(child, useTaskkillOnWin) {
  if (!child || !child.pid || child.killed) {
    return Promise.resolve();
  }
  if (isWin && useTaskkillOnWin) {
    return new Promise((res) => {
      const killer = spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], {
        stdio: 'ignore',
      });
      killer.on('exit', () => res());
      killer.on('error', () => res());
    });
  }
  child.kill();
  return Promise.resolve();
}

let shuttingDown = false;
let backendHealthy = false;
const shutdown = async (exitCode = 0) => {
  if (shuttingDown) return;
  shuttingDown = true;
  await Promise.all([
    killProcessTree(backend, true),
    killProcessTree(frontend, !existsSync(viteBin)),
  ]);
  process.exit(exitCode);
};

async function pollBackendHealth() {
  const deadline = Date.now() + 45000;
  while (!shuttingDown && Date.now() < deadline) {
    try {
      const res = await fetch(`http://127.0.0.1:${backendPort}/api/health`);
      if (res.ok) {
        backendHealthy = true;
        return;
      }
    } catch {
      // Backend still starting up
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  if (!shuttingDown && !backendHealthy) {
    console.error('[dev:all] Backend gagal start, lihat traceback di atas');
    await shutdown(1);
  }
}

pollBackendHealth();

process.on('SIGINT', () => shutdown(0));
process.on('SIGTERM', () => shutdown(0));
backend.on('error', (err) => {
  if (!shuttingDown) {
    console.error(`[dev:all] Gagal menjalankan backend (${pythonBin}): ${err.message}`);
    shutdown(1);
  }
});
frontend.on('error', (err) => {
  if (!shuttingDown) {
    console.error(`[dev:all] Gagal menjalankan frontend: ${err.message}`);
    shutdown(1);
  }
});
backend.on('exit', (code) => {
  if (!shuttingDown && code !== null && code !== 0) {
    console.error(`[dev:all] Backend exited with code ${code}`);
    shutdown(code);
  }
});
frontend.on('exit', (code) => {
  if (!shuttingDown && code !== null && code !== 0) {
    console.error(`[dev:all] Frontend exited with code ${code}`);
    shutdown(code);
  }
});
