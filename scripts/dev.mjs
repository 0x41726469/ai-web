import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const rootDir = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const backendDir = resolve(rootDir, 'backend');

const localVenvPy = resolve(backendDir, 'venv', 'Scripts', 'python.exe');
const fallbackVenvPy = resolve(rootDir, '..', 'penalaran-typesafe', 'venv', 'Scripts', 'python.exe');
const pythonBin = existsSync(localVenvPy)
  ? localVenvPy
  : existsSync(fallbackVenvPy)
  ? fallbackVenvPy
  : 'python';

console.log(`[dev:all] Starting FastAPI backend (${pythonBin})...`);
const backend = spawn(
  pythonBin,
  ['-m', 'uvicorn', 'api:app', '--host', '127.0.0.1', '--port', '8000', '--reload'],
  { cwd: backendDir, stdio: 'inherit' }
);

console.log('[dev:all] Starting Vite frontend...');
const frontend = spawn('npx', ['vite', '--port', '5173'], {
  cwd: rootDir,
  stdio: 'inherit',
  shell: true,
});

const shutdown = () => {
  backend.kill();
  frontend.kill();
  process.exit(0);
};

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
backend.on('exit', (code) => {
  if (code !== null && code !== 0) {
    console.error(`[dev:all] Backend exited with code ${code}`);
  }
});
