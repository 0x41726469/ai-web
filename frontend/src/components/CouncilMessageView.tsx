import {
  AlertCircle,
  Brain,
  CheckCircle2,
  ChevronDown,
  ExternalLink,
  FileCheck2,
  Globe,
  MessageSquareQuote,
  Scale,
  Terminal,
} from 'lucide-react';
import { useState } from 'react';
import type { CouncilRunData, LanguageOption } from '../types/chat';
import { MarkdownRenderer } from './MarkdownRenderer';

interface CouncilMessageViewProps {
  council: CouncilRunData;
  synthesisContent: string;
  language: LanguageOption;
}

function ReasoningAccordion({
  text,
  label,
}: {
  text: string;
  label: string;
}) {
  const [open, setOpen] = useState(false);

  return (
    <div
      style={{
        backgroundColor: 'var(--bg-page)',
        borderColor: 'var(--border-hairline)',
      }}
      className="mb-2.5 rounded-lg border"
    >
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex h-8 w-full items-center justify-between px-2.5 text-[11px] font-medium text-[var(--text-secondary)]"
      >
        <span className="flex items-center gap-1.5">
          <Brain className="h-3.5 w-3.5 text-[var(--accent)]" strokeWidth={1.5} />
          <span>{label}</span>
        </span>
        <ChevronDown
          className={`h-3.5 w-3.5 text-[var(--text-muted)] transition-transform duration-150 ${
            open ? 'rotate-180' : ''
          }`}
          strokeWidth={1.5}
        />
      </button>
      {open && (
        <div
          style={{ borderColor: 'var(--border-hairline)' }}
          className="border-t px-2.5 py-2 font-mono text-[11px] leading-relaxed whitespace-pre-wrap text-[var(--text-muted)]"
        >
          {text}
        </div>
      )}
    </div>
  );
}

export function CouncilMessageView({
  council,
  synthesisContent,
  language,
}: CouncilMessageViewProps) {
  const [showPeerCritiques, setShowPeerCritiques] = useState(false);
  const isEn = language === 'en';
  const reasoningLabel = isEn ? 'Reasoning trace' : 'Proses berpikir';

  const sortedPeerScores = council.peerReview?.scores
    ? Object.entries(council.peerReview.scores).sort((a, b) => b[1] - a[1])
    : [];

  const sortedModels = council.jury
    ? Object.entries(council.jury.prob_model).sort((a, b) => b[1] - a[1])
    : [];

  const riskEntries = council.jury
    ? [
        { key: 'rendah', label: isEn ? 'Low' : 'Rendah', color: 'var(--accent)' },
        { key: 'sedang', label: isEn ? 'Medium' : 'Sedang', color: '#eab308' },
        { key: 'tinggi', label: isEn ? 'High' : 'Tinggi', color: '#ef4444' },
      ]
    : [];

  return (
    <div className="space-y-5">
      {/* Stage 0 (Optional): Web Search Context */}
      {council.webSearch && (
        <div
          style={{
            backgroundColor: 'var(--bg-card)',
            borderColor: 'var(--border-hairline)',
          }}
          className="rounded-xl border p-3.5"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[12px] font-medium text-[var(--text-primary)]">
              <Globe className="h-4 w-4 text-[var(--accent)]" strokeWidth={1.5} />
              <span>
                {isEn ? 'Web Search Context' : 'Konteks Web Search'}
              </span>
            </div>
            <span className="font-mono text-[11px] text-[var(--text-muted)]">
              {council.searchStatus === 'searching'
                ? isEn
                  ? 'Searching...'
                  : 'Mencari...'
                : `${council.searchSources?.length ?? 0} ${
                    isEn ? 'sources' : 'sumber'
                  }`}
            </span>
          </div>

          {council.searchError && (
            <p className="text-[12px] text-red-400">{council.searchError}</p>
          )}

          {council.searchSources && council.searchSources.length > 0 && (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {council.searchSources.map((src, i) => {
                const isSafeHttpUrl = /^https?:\/\//i.test(src.url || '');
                const cardBody = (
                  <>
                    <div className="flex items-start justify-between gap-1.5">
                      <span className="line-clamp-1 text-[12px] font-medium text-[var(--text-primary)] group-hover:text-[var(--accent)]">
                        {src.title || src.url}
                      </span>
                      {isSafeHttpUrl && (
                        <ExternalLink
                          className="mt-0.5 h-3 w-3 shrink-0 text-[var(--text-muted)]"
                          strokeWidth={1.5}
                        />
                      )}
                    </div>
                    <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-[var(--text-muted)]">
                      {src.snippet}
                    </p>
                  </>
                );
                if (!isSafeHttpUrl) {
                  return (
                    <div
                      key={`${src.url}-${i}`}
                      style={{
                        backgroundColor: 'var(--bg-page)',
                        borderColor: 'var(--border-hairline)',
                      }}
                      className="rounded-lg border p-2.5"
                    >
                      {cardBody}
                    </div>
                  );
                }
                return (
                  <a
                    key={`${src.url}-${i}`}
                    href={src.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      backgroundColor: 'var(--bg-page)',
                      borderColor: 'var(--border-hairline)',
                    }}
                    className="group rounded-lg border p-2.5 transition-colors duration-150 hover:border-[var(--border-strong)]"
                  >
                    {cardBody}
                  </a>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Header status */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[13px] font-medium text-[var(--text-primary)]">
          <span>
            {isEn
              ? '1. Parallel 5-Analyst Panel'
              : '1. Panel 5 Analis Lintas-Vendor (Paralel)'}
          </span>
          {council.deepThink && (
            <span
              style={{
                backgroundColor: 'var(--accent-soft)',
                color: 'var(--accent)',
              }}
              className="inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-mono text-[11px]"
            >
              <Brain className="h-3 w-3" strokeWidth={1.5} />
              Deep Think
            </span>
          )}
        </div>
        <span
          style={{
            backgroundColor: 'var(--bg-card)',
            borderColor: 'var(--border-hairline)',
            color: council.mockMode ? 'var(--accent)' : 'var(--text-secondary)',
          }}
          className="inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-[11px]"
        >
          <span
            className="inline-block h-1.5 w-1.5 rounded-full"
            style={{
              backgroundColor: council.mockMode
                ? 'var(--accent)'
                : 'var(--text-muted)',
            }}
          />
          {council.mockMode ? 'MOCK_MODE=True (0 Token)' : 'LIVE API'}
        </span>
      </div>

      {/* 5 Parallel Analyst Cards */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
        {council.analysts.map((panel) => {
          const isStreaming = panel.status === 'streaming';
          const isError = panel.status === 'error';
          const isDone = panel.status === 'done';

          return (
            <div
              key={panel.index}
              style={{
                backgroundColor: 'var(--bg-card)',
                borderColor: isStreaming
                  ? 'rgba(59, 130, 246, 0.45)'
                  : 'var(--border-hairline)',
              }}
              className="flex flex-col overflow-hidden rounded-xl border transition-colors duration-150"
            >
              {/* Card header */}
              <div
                style={{
                  backgroundColor: 'var(--bg-sidebar)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="flex items-center justify-between gap-2 border-b px-3 py-2"
              >
                <span className="truncate font-mono text-[12px] font-medium text-[var(--text-primary)]">
                  {panel.label}
                </span>
                <span className="inline-flex shrink-0 items-center gap-1 font-mono text-[11px]">
                  {isStreaming && (
                    <span className="text-blue-400">Streaming</span>
                  )}
                  {isDone && (
                    <CheckCircle2
                      className="h-3.5 w-3.5 text-[var(--accent)]"
                      strokeWidth={1.75}
                    />
                  )}
                  {isError && (
                    <AlertCircle
                      className="h-3.5 w-3.5 text-red-500"
                      strokeWidth={1.75}
                    />
                  )}
                </span>
              </div>

              {/* Card body */}
              <div className="max-h-72 flex-1 overflow-y-auto p-3 text-[13px] leading-relaxed">
                {panel.reasoning && (
                  <ReasoningAccordion
                    text={panel.reasoning}
                    label={reasoningLabel}
                  />
                )}
                {isError ? (
                  <p className="text-red-400">
                    {panel.error || (isEn ? 'Analyst failed' : 'Analis gagal')}
                  </p>
                ) : panel.content ? (
                  <div className="text-[13px]">
                    <MarkdownRenderer
                      content={panel.content}
                      isStreaming={isStreaming}
                      language={language}
                    />
                  </div>
                ) : (
                  <span className="font-mono text-[12px] text-[var(--text-muted)]">
                    {isEn ? 'Waiting stream...' : 'Menunggu stream...'}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Stage 1.5 (Deep Think only): Cross Peer-Review */}
      {council.peerReviewStatus && council.peerReviewStatus !== 'idle' && (
        <div
          style={{
            backgroundColor: 'var(--bg-card)',
            borderColor: 'var(--border-hairline)',
          }}
          className="rounded-xl border p-4"
        >
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[13px] font-medium text-[var(--text-primary)]">
              <MessageSquareQuote
                className="h-4 w-4 text-[var(--accent)]"
                strokeWidth={1.5}
              />
              <span>
                {isEn
                  ? '1.5. Cross Peer-Review (Deep Think)'
                  : '1.5. Peer-Review Silang Antar-Analis (Deep Think)'}
              </span>
            </div>
            {council.peerReview && (
              <span className="font-mono text-[11px] text-[var(--text-muted)]">
                {council.peerReview.reviewer_count} /{' '}
                {council.peerReview.total_reviewers ??
                  council.peerReview.reviews.length}{' '}
                reviewer
              </span>
            )}
          </div>

          {council.peerReviewStatus === 'running' && !council.peerReview && (
            <div className="py-1.5 font-mono text-[12px] text-[var(--text-muted)]">
              {isEn
                ? 'Analysts are anonymously reviewing and ranking each other...'
                : 'Para analis sedang saling menguji & memberi peringkat secara anonim...'}
            </div>
          )}

          {council.peerReview?.error &&
            council.peerReview.reviewer_count === 0 && (
              <p className="font-mono text-[12px] text-amber-400">
                {council.peerReview.error}
              </p>
            )}

          {sortedPeerScores.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {sortedPeerScores.map(([name, val]) => (
                <div
                  key={name}
                  style={{
                    backgroundColor: 'var(--bg-page)',
                    borderColor: 'var(--border-hairline)',
                  }}
                  className="inline-flex items-center gap-2 rounded-lg border px-2.5 py-1 text-[11px]"
                >
                  <span className="text-[var(--text-primary)]">{name}</span>
                  <span className="font-mono font-medium text-[var(--accent)] tabular-nums">
                    {Math.round(val * 100)}%
                  </span>
                </div>
              ))}
            </div>
          )}

          {council.peerReview &&
            council.peerReview.reviews.some((r) => r.status === 'done') && (
              <div className="mt-3">
                <button
                  type="button"
                  onClick={() => setShowPeerCritiques((s) => !s)}
                  className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
                >
                  <ChevronDown
                    className={`h-3.5 w-3.5 transition-transform duration-150 ${
                      showPeerCritiques ? 'rotate-180' : ''
                    }`}
                    strokeWidth={1.5}
                  />
                  <span>
                    {showPeerCritiques
                      ? isEn
                        ? 'Hide peer critique notes'
                        : 'Sembunyikan catatan koreksi'
                      : isEn
                        ? 'Show peer critique notes'
                        : 'Lihat catatan koreksi antar-analis'}
                  </span>
                </button>
                {showPeerCritiques && (
                  <div className="mt-2 space-y-2">
                    {council.peerReview.reviews
                      .filter((r) => r.status === 'done')
                      .map((rev) => (
                        <div
                          key={rev.reviewer}
                          style={{
                            backgroundColor: 'var(--bg-page)',
                            borderColor: 'var(--border-hairline)',
                          }}
                          className="rounded-lg border p-2.5 text-[12px]"
                        >
                          <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-[11px] font-medium text-[var(--text-primary)]">
                              {rev.reviewer}
                            </span>
                            {rev.ranking.length > 0 && (
                              <span className="font-mono text-[10px] text-[var(--text-muted)]">
                                #1 {rev.ranking[0]}
                              </span>
                            )}
                          </div>
                          {rev.critique && (
                            <p className="leading-relaxed whitespace-pre-wrap text-[var(--text-secondary)]">
                              {rev.critique}
                            </p>
                          )}
                        </div>
                      ))}
                  </div>
                )}
              </div>
            )}
        </div>
      )}

      {/* Stage 2: Jury Probability Evaluation */}
      {council.juryStatus !== 'idle' && (
        <div
          style={{
            backgroundColor: 'var(--bg-card)',
            borderColor: 'var(--border-hairline)',
          }}
          className="rounded-xl border p-4"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[13px] font-medium text-[var(--text-primary)]">
              <Scale
                className="h-4 w-4 text-[var(--text-muted)]"
                strokeWidth={1.5}
              />
              <span>
                {isEn
                  ? '2. Jury Probability Evaluation'
                  : '2. Evaluasi Probabilitas Juri'}
              </span>
              <span className="font-mono text-[11px] text-[var(--text-muted)]">
                ({isEn ? 'LLM-judge estimate' : 'estimasi LLM-judge'})
              </span>
            </div>
            <span className="font-mono text-[11px] text-[var(--text-muted)]">
              {council.jury?.juri_aktif || council.juryModel}
            </span>
          </div>

          {council.juryStatus === 'running' && !council.jury && (
            <div className="py-2 font-mono text-[12px] text-[var(--text-muted)]">
              {isEn
                ? 'Evaluating consensus and risk distribution...'
                : 'Mengukur distribusi probabilitas dan konsensus...'}
            </div>
          )}

          {council.jury && (
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              {/* Model confidence bars */}
              <div>
                <div className="mb-2 text-[12px] font-medium text-[var(--text-secondary)]">
                  {isEn
                    ? 'Best Model Confidence Weight'
                    : 'Bobot Keyakinan Model Terbaik'}
                </div>
                <div className="space-y-2">
                  {sortedModels.map(([name, val]) => {
                    const pct = Math.max(0, Math.min(100, val * 100));
                    return (
                      <div key={name} className="space-y-1">
                        <div className="flex items-center justify-between text-[12px]">
                          <span className="truncate font-mono text-[var(--text-primary)]">
                            {name}
                          </span>
                          <span className="font-mono text-[var(--text-secondary)] tabular-nums">
                            {Math.round(pct)}%
                          </span>
                        </div>
                        <div
                          style={{ backgroundColor: 'var(--bg-raised)' }}
                          className="h-2 w-full overflow-hidden rounded-full"
                        >
                          <div
                            style={{
                              width: `${pct}%`,
                              backgroundColor: 'var(--accent)',
                            }}
                            className="h-full rounded-full transition-[width] duration-300"
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Risk distribution + Consensus/Confidence */}
              <div className="flex flex-col justify-between gap-4">
                <div>
                  <div className="mb-2 text-[12px] font-medium text-[var(--text-secondary)]">
                    {isEn
                      ? 'Solution Risk Distribution'
                      : 'Distribusi Risiko Solusi'}
                  </div>
                  <div className="space-y-2">
                    {riskEntries.map((item) => {
                      const raw = council.jury?.prob_risiko?.[item.key] ?? 0;
                      const pct = Math.max(0, Math.min(100, raw * 100));
                      return (
                        <div key={item.key} className="space-y-1">
                          <div className="flex items-center justify-between text-[12px]">
                            <span className="text-[var(--text-primary)]">
                              {item.label}
                            </span>
                            <span className="font-mono text-[var(--text-secondary)] tabular-nums">
                              {Math.round(pct)}%
                            </span>
                          </div>
                          <div
                            style={{ backgroundColor: 'var(--bg-raised)' }}
                            className="h-2 w-full overflow-hidden rounded-full"
                          >
                            <div
                              style={{
                                width: `${pct}%`,
                                backgroundColor: item.color,
                              }}
                              className="h-full rounded-full transition-[width] duration-300"
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Consensus & Confidence cards */}
                {(() => {
                  const showConsensus =
                    council.jury.skor_sepakat !== null &&
                    council.jury.skor_sepakat !== undefined &&
                    council.jury.sepakat_metode !== 'n/a';
                  return (
                    <div
                      className={`grid gap-3 ${
                        showConsensus ? 'grid-cols-2' : 'grid-cols-1'
                      }`}
                    >
                      {showConsensus && (
                        <div
                          style={{
                            backgroundColor: 'var(--bg-page)',
                            borderColor: 'var(--border-hairline)',
                          }}
                          className="rounded-lg border p-3"
                        >
                          <div className="text-[11px] text-[var(--text-muted)]">
                            {isEn ? 'Cross-Vendor Consensus' : 'Skor Konsensus'}
                          </div>
                          <div className="mt-1 font-mono text-[18px] font-medium text-[var(--text-primary)] tabular-nums">
                            {Math.round((council.jury.skor_sepakat ?? 0) * 100)}%
                          </div>
                        </div>
                      )}
                      <div
                        style={{
                          backgroundColor: 'var(--bg-page)',
                          borderColor: 'var(--border-hairline)',
                        }}
                        className="rounded-lg border p-3"
                      >
                        <div className="text-[11px] text-[var(--text-muted)]">
                          {council.jury.juri_aktif
                            .toLowerCase()
                            .includes('fallback')
                            ? isEn
                              ? 'Top weight'
                              : 'Bobot teratas'
                            : isEn
                            ? 'Jury Confidence'
                            : 'Decision Confidence'}
                        </div>
                        <div className="mt-1 font-mono text-[18px] font-medium text-[var(--accent)] tabular-nums">
                          {Math.round(council.jury.confidence * 100)}%
                        </div>
                      </div>
                    </div>
                  );
                })()}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Stage 3: Chair Synthesis Final Answer */}
      {council.synthesisStatus !== 'idle' && (
        <div
          style={{
            backgroundColor: 'var(--bg-card)',
            borderColor: 'var(--border-hairline)',
          }}
          className="rounded-xl border p-4"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[13px] font-medium text-[var(--text-primary)]">
              <Terminal
                className="h-4 w-4 text-[var(--text-muted)]"
                strokeWidth={1.5}
              />
              <span>
                {isEn
                  ? '3. Final Synthesis (Chair)'
                  : '3. Jawaban Final Gabungan (Ketua Sidang)'}
              </span>
            </div>
            <span className="font-mono text-[11px] text-[var(--text-muted)]">
              {council.synthesisModel || 'deepseek-v4.1-flash-1017'}
            </span>
          </div>

          {council.synthesisReasoning && (
            <ReasoningAccordion
              text={council.synthesisReasoning}
              label={reasoningLabel}
            />
          )}

          {synthesisContent ? (
            <MarkdownRenderer
              content={synthesisContent}
              isStreaming={council.synthesisStatus === 'streaming'}
              language={language}
            />
          ) : council.synthesisStatus === 'error' ? (
            <div className="py-1 font-mono text-[12px] text-red-400">
              {isEn
                ? 'Synthesis stopped or failed.'
                : 'Sintesis terhenti atau gagal.'}
            </div>
          ) : (
            <div className="py-1 font-mono text-[12px] text-[var(--text-muted)]">
              {isEn
                ? 'Synthesizing final answer...'
                : 'Menyusun sintesis jawaban final...'}
            </div>
          )}

          {council.savedFile && (
            <div
              style={{
                borderColor: 'var(--border-hairline)',
                color: 'var(--text-secondary)',
              }}
              className="mt-4 flex items-center gap-2 border-t pt-3 font-mono text-[12px]"
            >
              <FileCheck2
                className="h-4 w-4 shrink-0 text-[var(--accent)]"
                strokeWidth={1.5}
              />
              <span>
                {isEn ? 'Saved report:' : 'Laporan tersimpan:'}{' '}
                <strong className="font-medium text-[var(--text-primary)]">
                  {council.savedFile}
                </strong>
              </span>
            </div>
          )}
        </div>
      )}

      {council.error && (
        <div className="flex items-start gap-2 rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-[13px] text-red-400">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={1.5} />
          <span>{council.error}</span>
        </div>
      )}
    </div>
  );
}
