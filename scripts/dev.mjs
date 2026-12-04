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
const pythonBin = candidateVenvs.find((p) => existsSync(p)) ?? 'python';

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
  shell: isWin,
});

function killProcessTree(child) {
  if (!child || !child.pid || child.killed) {
    return Promise.resolve();
  }
  if (isWin) {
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
const shutdown = async () => {
  if (shuttingDown) return;
  shuttingDown = true;
  await Promise.all([killProcessTree(backend), killProcessTree(frontend)]);
  process.exit(0);
};

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
backend.on('exit', (code) => {
  if (!shuttingDown && code !== null && code !== 0) {
    console.error(`[dev:all] Backend exited with code ${code}`);
  }
});
