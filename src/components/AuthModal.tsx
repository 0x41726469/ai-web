import { useState, type FormEvent } from 'react';
import { LogIn, LogOut, UserPlus, X } from 'lucide-react';
import type { User } from '@supabase/supabase-js';
import { supabase } from '../services/supabaseClient';

interface AuthModalProps {
  isOpen: boolean;
  onClose: () => void;
  user: User | null;
  language: 'id' | 'en';
}

export function AuthModal({ isOpen, onClose, user, language }: AuthModalProps) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  if (!isOpen) return null;

  const isEn = language === 'en';

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setLoading(true);

    try {
      if (mode === 'login') {
        const { error: err } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (err) throw err;
        onClose();
      } else {
        const { data, error: err } = await supabase.auth.signUp({
          email: email.trim(),
          password,
        });
        if (err) throw err;
        if (data.session) {
          onClose();
        } else {
          setInfo(
            isEn
              ? 'Account created! Check your email or sign in now.'
              : 'Akun berhasil dibuat! Cek email atau silakan langsung login.'
          );
          setMode('login');
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = async () => {
    setLoading(true);
    await supabase.auth.signOut();
    setLoading(false);
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        style={{
          backgroundColor: 'var(--bg-card)',
          borderColor: 'var(--border-subtle)',
          color: 'var(--text-primary)',
        }}
        className="w-full max-w-sm rounded-2xl border p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-[16px] font-semibold">
            {user
              ? isEn
                ? 'Cloud Sync Account'
                : 'Akun Cloud Sync'
              : mode === 'login'
              ? isEn
                ? 'Sign in to 0xlynx'
                : 'Masuk ke 0xlynx'
              : isEn
              ? 'Create Account'
              : 'Buat Akun Baru'}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-white/5 hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {user ? (
          <div className="space-y-4">
            <div
              style={{
                backgroundColor: 'var(--bg-page)',
                borderColor: 'var(--border-subtle)',
              }}
              className="rounded-xl border p-3.5 text-[13px]"
            >
              <div className="text-[var(--text-muted)]">
                {isEn ? 'Signed in as' : 'Login sebagai'}
              </div>
              <div className="mt-0.5 truncate font-mono font-medium">
                {user.email}
              </div>
              <div className="mt-2 text-[11px] text-emerald-400">
                ● {isEn ? 'Supabase Cloud Sync active' : 'Sinkronisasi Cloud Supabase aktif'}
              </div>
            </div>

            <button
              type="button"
              onClick={handleLogout}
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-red-500/15 px-4 py-2.5 text-[13px] font-medium text-red-400 transition hover:bg-red-500/25 disabled:opacity-50"
            >
              <LogOut className="h-4 w-4" />
              {loading ? '...' : isEn ? 'Sign Out' : 'Keluar'}
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3.5">
            <p className="text-[12px] text-[var(--text-muted)]">
              {isEn
                ? 'Sync your chat history across devices via Supabase.'
                : 'Sinkronkan riwayat chat lintas perangkat lewat Supabase.'}
            </p>

            <div>
              <label className="mb-1 block text-[12px] text-[var(--text-muted)]">
                Email
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                style={{
                  backgroundColor: 'var(--bg-page)',
                  borderColor: 'var(--border-subtle)',
                }}
                className="w-full rounded-xl border px-3 py-2 text-[13px] outline-none focus:border-[var(--accent)]"
              />
            </div>

            <div>
              <label className="mb-1 block text-[12px] text-[var(--text-muted)]">
                Password
              </label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                style={{
                  backgroundColor: 'var(--bg-page)',
                  borderColor: 'var(--border-subtle)',
                }}
                className="w-full rounded-xl border px-3 py-2 text-[13px] outline-none focus:border-[var(--accent)]"
              />
            </div>

            {error && (
              <div className="rounded-lg bg-red-500/15 px-3 py-2 text-[12px] text-red-400">
                {error}
              </div>
            )}
            {info && (
              <div className="rounded-lg bg-emerald-500/15 px-3 py-2 text-[12px] text-emerald-400">
                {info}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              style={{ backgroundColor: 'var(--accent)', color: '#fff' }}
              className="flex w-full items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-[13px] font-medium transition hover:opacity-90 disabled:opacity-50"
            >
              {mode === 'login' ? (
                <LogIn className="h-4 w-4" />
              ) : (
                <UserPlus className="h-4 w-4" />
              )}
              {loading
                ? '...'
                : mode === 'login'
                ? isEn
                  ? 'Sign In'
                  : 'Masuk'
                : isEn
                ? 'Register'
                : 'Daftar'}
            </button>

            <div className="pt-1 text-center text-[12px] text-[var(--text-muted)]">
              {mode === 'login' ? (
                <>
                  {isEn ? "Don't have an account? " : 'Belum punya akun? '}
                  <button
                    type="button"
                    onClick={() => {
                      setMode('register');
                      setError(null);
                    }}
                    className="font-medium text-[var(--accent)] hover:underline"
                  >
                    {isEn ? 'Register' : 'Daftar'}
                  </button>
                </>
              ) : (
                <>
                  {isEn ? 'Already have an account? ' : 'Sudah punya akun? '}
                  <button
                    type="button"
                    onClick={() => {
                      setMode('login');
                      setError(null);
                    }}
                    className="font-medium text-[var(--accent)] hover:underline"
                  >
                    {isEn ? 'Sign In' : 'Masuk'}
                  </button>
                </>
              )}
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
