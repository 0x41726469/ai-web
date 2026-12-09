import gsap from 'gsap';
import { Activity, RefreshCw, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

interface GroqModelLimit {
  model: string;
  limit_requests?: number | null;
  remaining_requests?: number | null;
  reset_requests?: string | null;
  limit_tokens?: number | null;
  remaining_tokens?: number | null;
  reset_tokens?: string | null;
  retry_after?: string | null;
  rate_limited?: boolean;
  updated_at?: string;
}

interface UsageData {
  source?: string;
  fetched_at?: string | null;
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
    live?: boolean;
    error?: string | null;
    balance?: number | null;
    total_used?: number | null;
    credit_estimate: string;
    models: string[];
  };
  groq: {
    configured: boolean;
    live?: boolean;
    status: string;
    model: string;
    limits?: Record<string, GroqModelLimit>;
  };
  openrouter: {
    configured: boolean;
    live?: boolean;
    error?: string | null;
    status: string;
    label?: string | null;
    is_free_tier?: boolean | null;
    limit?: number | null;
    limit_remaining?: number | null;
    usage?: number | null;
    usage_daily?: number | null;
    usage_monthly?: number | null;
    free_model_daily_requests?: {
      used: number;
      limit: number;
      remaining: number;
    } | null;
    models: string[];
  };
}

function formatUsd(val?: number | null): string | null {
  if (val === null || val === undefined || Number.isNaN(val)) return null;
  return `$${val.toFixed(val >= 1 ? 2 : 4)}`;
}

function formatCompact(val?: number | null): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '-';
  return val.toLocaleString('id-ID');
}

function formatLocalTime(iso?: string | null): string | null {
  if (!iso) return null;
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return null;
  return dt.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

interface UsageModalProps {
  isOpen: boolean;
  onClose: () => void;
  backendUrl: string;
  mockMode: boolean;
}

function isExpiringSoon(expires: string): boolean {
  if (!expires || expires.toLowerCase() === 'active') return false;
  const parsed = Date.parse(expires);
  if (Number.isNaN(parsed)) return false;
  const diffDays = (parsed - Date.now()) / 86_400_000;
  return diffDays < 7;
}

async function requestUsageJson(
  backendUrl: string,
  forceRefresh: boolean
): Promise<UsageData> {
  const base = backendUrl.trim().replace(/\/+$/, '');
  const url = forceRefresh ? `${base}/api/usage?refresh=1` : `${base}/api/usage`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as UsageData;
}

export function UsageModal({
  isOpen,
  onClose,
  backendUrl,
  mockMode,
}: UsageModalProps) {
  const [data, setData] = useState<UsageData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);
  const requestSeqRef = useRef(0);

  const loading = isOpen && data === null && error === null;

  const handleRefresh = () => {
    const seq = ++requestSeqRef.current;
    setRefreshing(true);
    void requestUsageJson(backendUrl, true)
      .then((json) => {
        if (seq === requestSeqRef.current) {
          setData(json);
          setError(null);
        }
      })
      .catch((err) => {
        if (seq === requestSeqRef.current) {
          setError(err instanceof Error ? err.message : 'Gagal memuat kuota');
        }
      })
      .finally(() => {
        if (seq === requestSeqRef.current) {
          setRefreshing(false);
        }
      });
  };

  useEffect(() => {
    if (!isOpen) return;
    if (panelRef.current) {
      gsap.fromTo(
        panelRef.current,
        { y: 8, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.2, ease: 'power3.out' }
      );
    }

    const seq = ++requestSeqRef.current;
    void requestUsageJson(backendUrl, false)
      .then((json) => {
        if (seq === requestSeqRef.current) {
          setData(json);
          setError(null);
        }
      })
      .catch((err) => {
        if (seq === requestSeqRef.current) {
          setError(err instanceof Error ? err.message : 'Gagal memuat kuota');
        }
      });

    return () => {
      requestSeqRef.current += 1;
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
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={handleRefresh}
              disabled={refreshing}
              title="Refresh kuota real-time"
              className="flex h-8 items-center gap-1.5 rounded-lg px-2 text-[11px] font-medium text-[var(--text-secondary)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)] disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`}
                strokeWidth={1.5}
              />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
            >
              <X className="h-4 w-4" strokeWidth={1.5} />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="max-h-[75vh] space-y-4 overflow-y-auto p-5">
          <div
            style={{
              backgroundColor: 'var(--bg-page)',
              borderColor: 'var(--border-hairline)',
            }}
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-[12px]"
          >
            <span className="text-[var(--text-secondary)]">Runtime Mode</span>
            <div className="flex items-center gap-3 font-mono text-[11px]">
              <span
                className="font-medium"
                style={{
                  color: mockMode ? 'var(--accent)' : 'var(--text-primary)',
                }}
              >
                Klien: {mockMode ? 'MOCK_MODE=True' : 'LIVE API'}
              </span>
              {data && (
                <span
                  className="rounded px-1.5 py-0.5 font-medium"
                  style={{
                    backgroundColor: 'var(--bg-raised)',
                    color: data.mock_mode ? 'var(--accent)' : 'var(--text-primary)',
                  }}
                >
                  Server: {data.mock_mode ? 'MOCK_MODE=True' : 'LIVE'}
                </span>
              )}
              {data?.fetched_at && formatLocalTime(data.fetched_at) && (
                <span className="text-[10px] text-[var(--text-muted)]">
                  @{formatLocalTime(data.fetched_at)}
                </span>
              )}
            </div>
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
                  {data.alibaba.models.map((m) => {
                    const expiringSoon = isExpiringSoon(m.expires);
                    return (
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
                              backgroundColor: expiringSoon
                                ? 'rgba(245, 158, 11, 0.16)'
                                : 'var(--bg-raised)',
                              color: expiringSoon ? '#f59e0b' : 'var(--text-muted)',
                            }}
                            className="rounded px-1.5 py-0.5"
                          >
                            {expiringSoon ? `Segera habis (${m.expires})` : m.expires}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Vercel AI Gateway */}
              <div
                style={{
                  backgroundColor: 'var(--bg-page)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="rounded-xl border p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-[13px] font-medium text-[var(--text-primary)]">
                        Vercel AI Gateway
                      </span>
                      {data.vercel.live && (
                        <span
                          style={{
                            backgroundColor: 'var(--accent-soft)',
                            color: 'var(--accent)',
                          }}
                          className="rounded px-1.5 py-0.5 font-mono text-[10px] font-medium"
                        >
                          LIVE
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[12px] text-[var(--text-muted)]">
                      <span>
                        Sisa kredit:{' '}
                        <span className="font-mono font-medium text-[var(--text-primary)]">
                          {data.vercel.credit_estimate}
                        </span>
                      </span>
                      {formatUsd(data.vercel.total_used) && (
                        <span>
                          Terpakai:{' '}
                          <span className="font-mono text-[var(--text-secondary)]">
                            {formatUsd(data.vercel.total_used)}
                          </span>
                        </span>
                      )}
                    </div>
                  </div>
                  <span
                    className="inline-flex shrink-0 items-center gap-1.5 font-mono text-[11px]"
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
                    {data.vercel.configured
                      ? data.vercel.error
                        ? `Fallback (${data.vercel.error})`
                        : 'Active'
                      : 'Missing Key'}
                  </span>
                </div>
                {data.vercel.models.length > 0 && (
                  <div className="mt-1.5 font-mono text-[11px] text-[var(--text-muted)]">
                    {data.vercel.models.join(', ')}
                  </div>
                )}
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
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span className="text-[13px] font-medium text-[var(--text-primary)]">
                        Groq
                      </span>
                      {data.groq.live && (
                        <span
                          style={{
                            backgroundColor: 'var(--accent-soft)',
                            color: 'var(--accent)',
                          }}
                          className="rounded px-1.5 py-0.5 font-mono text-[10px] font-medium"
                        >
                          LIVE
                        </span>
                      )}
                    </div>
                    <span
                      className="inline-flex shrink-0 items-center gap-1.5 font-mono text-[11px]"
                      style={{
                        color: !data.groq.configured
                          ? '#ef4444'
                          : data.groq.status.includes('429')
                            ? '#f59e0b'
                            : 'var(--accent)',
                      }}
                    >
                      <span
                        className="inline-block h-1.5 w-1.5 rounded-full"
                        style={{
                          backgroundColor: !data.groq.configured
                            ? '#ef4444'
                            : data.groq.status.includes('429')
                              ? '#f59e0b'
                              : 'var(--accent)',
                        }}
                      />
                      {data.groq.status}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                    {data.groq.model}
                  </div>
                  {data.groq.limits &&
                  Object.keys(data.groq.limits).length > 0 ? (
                    <div className="mt-2.5 space-y-2">
                      {Object.values(data.groq.limits).map((lim) => (
                        <div
                          key={lim.model}
                          style={{ borderColor: 'var(--border-hairline)' }}
                          className="border-t pt-2 font-mono text-[11px]"
                        >
                          <div className="flex items-center justify-between gap-1 text-[var(--text-primary)]">
                            <span className="truncate font-medium">
                              {lim.model}
                            </span>
                            {lim.rate_limited && (
                              <span className="rounded bg-amber-500/15 px-1 py-0.5 text-[10px] text-amber-400">
                                429
                              </span>
                            )}
                          </div>
                          <div className="mt-1 flex items-center justify-between text-[var(--text-secondary)]">
                            <span>Req (RPD)</span>
                            <span>
                              {formatCompact(lim.remaining_requests)} /{' '}
                              {formatCompact(lim.limit_requests)}
                              {lim.reset_requests
                                ? ` · ${lim.reset_requests}`
                                : ''}
                            </span>
                          </div>
                          <div className="flex items-center justify-between text-[var(--text-secondary)]">
                            <span>Tok (TPM)</span>
                            <span>
                              {formatCompact(lim.remaining_tokens)} /{' '}
                              {formatCompact(lim.limit_tokens)}
                              {lim.reset_tokens
                                ? ` · ${lim.reset_tokens}`
                                : ''}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    data.groq.configured && (
                      <div className="mt-2 text-[11px] text-[var(--text-muted)]">
                        Sisa RPD/TPM tampil otomatis setelah panggilan Groq pertama.
                      </div>
                    )
                  )}
                </div>

                <div
                  style={{
                    backgroundColor: 'var(--bg-page)',
                    borderColor: 'var(--border-hairline)',
                  }}
                  className="rounded-xl border p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span className="text-[13px] font-medium text-[var(--text-primary)]">
                        OpenRouter
                      </span>
                      {data.openrouter.live && (
                        <span
                          style={{
                            backgroundColor: 'var(--accent-soft)',
                            color: 'var(--accent)',
                          }}
                          className="rounded px-1.5 py-0.5 font-mono text-[10px] font-medium"
                        >
                          LIVE
                        </span>
                      )}
                    </div>
                    <span
                      className="inline-flex shrink-0 items-center gap-1.5 font-mono text-[11px]"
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
                      {data.openrouter.configured && data.openrouter.error
                        ? `Fallback (${data.openrouter.error})`
                        : data.openrouter.status}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                    {data.openrouter.models.length > 0
                      ? data.openrouter.models.join(', ')
                      : '-'}
                  </div>
                  {data.openrouter.live && (
                    <div
                      style={{ borderColor: 'var(--border-hairline)' }}
                      className="mt-2.5 space-y-1 border-t pt-2 font-mono text-[11px]"
                    >
                      {data.openrouter.free_model_daily_requests && (
                        <div className="flex items-center justify-between text-[var(--text-primary)]">
                          <span>Free harian</span>
                          <span>
                            {data.openrouter.free_model_daily_requests.remaining}{' '}
                            / {data.openrouter.free_model_daily_requests.limit}{' '}
                            sisa
                          </span>
                        </div>
                      )}
                      {formatUsd(data.openrouter.limit_remaining) && (
                        <div className="flex items-center justify-between text-[var(--text-secondary)]">
                          <span>Sisa kredit</span>
                          <span>
                            {formatUsd(data.openrouter.limit_remaining)}
                            {formatUsd(data.openrouter.limit)
                              ? ` / ${formatUsd(data.openrouter.limit)}`
                              : ''}
                          </span>
                        </div>
                      )}
                      {formatUsd(data.openrouter.usage_daily) && (
                        <div className="flex items-center justify-between text-[var(--text-secondary)]">
                          <span>Pakai hari ini</span>
                          <span>{formatUsd(data.openrouter.usage_daily)}</span>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
