import gsap from 'gsap';
import { Activity, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

interface UsageData {
  mock_mode: boolean;
  alibaba: {
    configured: boolean;
    endpoint: string;
    models: {
      name: string;
      model: string;
      remaining: string;
      badge: string;
      expires: string;
    }[];
  };
  vercel: {
    configured: boolean;
    credit_estimate: string;
    models: string[];
  };
  groq: {
    configured: boolean;
    status: string;
    model: string;
  };
  openrouter: {
    configured: boolean;
    status: string;
    models: string[];
  };
}

interface UsageModalProps {
  isOpen: boolean;
  onClose: () => void;
  backendUrl: string;
  mockMode: boolean;
}

export function UsageModal({
  isOpen,
  onClose,
  backendUrl,
  mockMode,
}: UsageModalProps) {
  const [data, setData] = useState<UsageData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  const loading = isOpen && data === null && error === null;

  useEffect(() => {
    if (!isOpen) return;
    if (panelRef.current) {
      gsap.fromTo(
        panelRef.current,
        { y: 8, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.2, ease: 'power3.out' }
      );
    }

    let cancelled = false;
    const base = backendUrl.trim().replace(/\/+$/, '');
    fetch(`${base}/api/usage`)
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return (await res.json()) as UsageData;
      })
      .then((json) => {
        if (!cancelled) {
          setData(json);
          setError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Gagal memuat kuota');
        }
      });

    return () => {
      cancelled = true;
    };
  }, [isOpen, backendUrl]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <div
        ref={panelRef}
        style={{
          backgroundColor: 'var(--bg-card)',
          borderColor: 'var(--border-hairline)',
        }}
        className="w-full max-w-xl overflow-hidden rounded-2xl border shadow-[0_16px_40px_rgba(0,0,0,0.35)]"
      >
        {/* Header */}
        <div
          style={{ borderColor: 'var(--border-hairline)' }}
          className="flex h-14 items-center justify-between border-b px-5"
        >
          <div className="flex items-center gap-2">
            <Activity
              className="h-4 w-4 text-[var(--accent)]"
              strokeWidth={1.5}
            />
            <h2 className="text-[15px] font-medium text-[var(--text-primary)]">
              Vendor Quota & Usage
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" strokeWidth={1.5} />
          </button>
        </div>

        {/* Body */}
        <div className="max-h-[75vh] space-y-4 overflow-y-auto p-5">
          <div
            style={{
              backgroundColor: 'var(--bg-page)',
              borderColor: 'var(--border-hairline)',
            }}
            className="flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-[12px]"
          >
            <span className="text-[var(--text-secondary)]">Runtime Mode</span>
            <span
              className="font-mono font-medium"
              style={{
                color: mockMode ? 'var(--accent)' : 'var(--text-primary)',
              }}
            >
              {mockMode ? 'MOCK_MODE=True (0 Token)' : 'LIVE API'}
            </span>
          </div>

          {loading && (
            <div className="py-6 text-center font-mono text-[12px] text-[var(--text-muted)]">
              Memuat status kuota...
            </div>
          )}

          {error && (
            <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-[12px] text-red-400">
              {error}
            </div>
          )}

          {data && (
            <>
              {/* Alibaba MaaS */}
              <div
                style={{
                  backgroundColor: 'var(--bg-page)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="rounded-xl border p-3.5"
              >
                <div className="mb-2.5 flex items-center justify-between">
                  <div>
                    <div className="text-[13px] font-medium text-[var(--text-primary)]">
                      Alibaba Cloud MaaS
                    </div>
                    <div className="font-mono text-[11px] text-[var(--text-muted)]">
                      {data.alibaba.endpoint}
                    </div>
                  </div>
                  <span
                    className="inline-flex items-center gap-1.5 font-mono text-[11px]"
                    style={{
                      color: data.alibaba.configured
                        ? 'var(--accent)'
                        : '#ef4444',
                    }}
                  >
                    <span
                      className="inline-block h-1.5 w-1.5 rounded-full"
                      style={{
                        backgroundColor: data.alibaba.configured
                          ? 'var(--accent)'
                          : '#ef4444',
                      }}
                    />
                    {data.alibaba.configured ? 'Active' : 'Missing Key'}
                  </span>
                </div>

                <div className="space-y-1.5">
                  {data.alibaba.models.map((m) => (
                    <div
                      key={m.model}
                      style={{ borderColor: 'var(--border-hairline)' }}
                      className="flex items-center justify-between border-t pt-1.5 text-[12px]"
                    >
                      <div className="min-w-0">
                        <span className="font-medium text-[var(--text-primary)]">
                          {m.name}
                        </span>
                        <span className="ml-2 font-mono text-[11px] text-[var(--text-muted)]">
                          {m.model}
                        </span>
                      </div>
                      <div className="flex shrink-0 items-center gap-2 font-mono text-[11px]">
                        <span className="text-[var(--text-secondary)]">
                          {m.remaining}
                        </span>
                        <span
                          style={{
                            backgroundColor: 'var(--bg-raised)',
                            color: 'var(--text-muted)',
                          }}
                          className="rounded px-1.5 py-0.5"
                        >
                          {m.expires}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Vercel AI Gateway */}
              <div
                style={{
                  backgroundColor: 'var(--bg-page)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="flex items-center justify-between rounded-xl border p-3.5"
              >
                <div>
                  <div className="text-[13px] font-medium text-[var(--text-primary)]">
                    Vercel AI Gateway
                  </div>
                  <div className="mt-0.5 text-[12px] text-[var(--text-muted)]">
                    Estimasi sisa kredit:{' '}
                    <span className="font-mono font-medium text-[var(--text-primary)]">
                      {data.vercel.credit_estimate}
                    </span>
                  </div>
                </div>
                <span
                  className="inline-flex items-center gap-1.5 font-mono text-[11px]"
                  style={{
                    color: data.vercel.configured ? 'var(--accent)' : '#ef4444',
                  }}
                >
                  <span
                    className="inline-block h-1.5 w-1.5 rounded-full"
                    style={{
                      backgroundColor: data.vercel.configured
                        ? 'var(--accent)'
                        : '#ef4444',
                    }}
                  />
                  {data.vercel.configured ? 'Active' : 'Missing Key'}
                </span>
              </div>

              {/* Groq & OpenRouter */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div
                  style={{
                    backgroundColor: 'var(--bg-page)',
                    borderColor: 'var(--border-hairline)',
                  }}
                  className="rounded-xl border p-3.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[13px] font-medium text-[var(--text-primary)]">
                      Groq
                    </span>
                    <span
                      className="inline-flex items-center gap-1.5 font-mono text-[11px]"
                      style={{
                        color: data.groq.configured
                          ? 'var(--accent)'
                          : '#ef4444',
                      }}
                    >
                      <span
                        className="inline-block h-1.5 w-1.5 rounded-full"
                        style={{
                          backgroundColor: data.groq.configured
                            ? 'var(--accent)'
                            : '#ef4444',
                        }}
                      />
                      {data.groq.status}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                    {data.groq.model}
                  </div>
                </div>

                <div
                  style={{
                    backgroundColor: 'var(--bg-page)',
                    borderColor: 'var(--border-hairline)',
                  }}
                  className="rounded-xl border p-3.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[13px] font-medium text-[var(--text-primary)]">
                      OpenRouter
                    </span>
                    <span
                      className="inline-flex items-center gap-1.5 font-mono text-[11px]"
                      style={{
                        color: data.openrouter.configured
                          ? 'var(--accent)'
                          : '#ef4444',
                      }}
                    >
                      <span
                        className="inline-block h-1.5 w-1.5 rounded-full"
                        style={{
                          backgroundColor: data.openrouter.configured
                            ? 'var(--accent)'
                            : '#ef4444',
                        }}
                      />
                      {data.openrouter.status}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                    Gemma 4 31B, Nemotron 3 Ultra
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
