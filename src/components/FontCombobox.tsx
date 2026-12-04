import { Check, ChevronDown, Search, X } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import type { LanguageOption } from '../types/chat';
import {
  fetchGoogleFontsCatalog,
  normalizeFontName,
  RECOMMENDED_FONTS,
} from '../utils/fontLoader';

interface FontComboboxProps {
  value: string;
  onChange: (fontName: string) => void;
  language: LanguageOption;
}

const MAX_RENDERED_CATALOG = 100;

export function FontCombobox({ value, onChange, language }: FontComboboxProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [catalog, setCatalog] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);

  const selected = normalizeFontName(value);
  const isEn = language === 'en';

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  useEffect(() => {
    if (!open) return;
    setTimeout(() => searchInputRef.current?.focus(), 20);
  }, [open]);

  const loadCatalog = () => {
    if (catalog.length > 0 || loading) return;
    setLoading(true);
    setFetchError(null);
    fetchGoogleFontsCatalog()
      .then((list) => {
        setCatalog(list);
      })
      .catch((err) => {
        setFetchError(
          err instanceof Error ? err.message : 'Gagal memuat daftar font'
        );
      })
      .finally(() => {
        setLoading(false);
      });
  };

  const handleToggle = () => {
    const next = !open;
    setOpen(next);
    if (next) {
      loadCatalog();
    }
  };

  const q = query.trim().toLowerCase();

  const filteredRecommended = useMemo(
    () =>
      RECOMMENDED_FONTS.filter((f) =>
        q ? f.toLowerCase().includes(q) : true
      ),
    [q]
  );

  const recommendedSet = useMemo(
    () => new Set<string>(RECOMMENDED_FONTS),
    []
  );

  const filteredCatalog = useMemo(() => {
    const base = catalog.filter((f) => !recommendedSet.has(f));
    const matched = q
      ? base.filter((f) => f.toLowerCase().includes(q))
      : base;
    return {
      items: matched.slice(0, MAX_RENDERED_CATALOG),
      totalMatches: matched.length,
    };
  }, [catalog, q, recommendedSet]);

  const handleSelect = (fontName: string) => {
    onChange(fontName);
    setOpen(false);
    setQuery('');
  };

  return (
    <div className="relative" ref={containerRef}>
      <button
        type="button"
        id="settings-font"
        onClick={handleToggle}
        style={{
          backgroundColor: 'var(--bg-page)',
          borderColor: 'var(--border-hairline)',
          color: 'var(--text-primary)',
        }}
        className="flex h-9 w-full items-center justify-between gap-2 rounded-lg border px-3 text-left text-[13px] outline-none transition-colors duration-150 hover:border-[var(--border-strong)]"
      >
        <span className="truncate">{selected}</span>
        <ChevronDown
          className={`h-4 w-4 shrink-0 text-[var(--text-muted)] transition-transform duration-150 ${
            open ? 'rotate-180' : ''
          }`}
          strokeWidth={1.5}
        />
      </button>

      {open && (
        <div
          style={{
            backgroundColor: 'var(--bg-card)',
            borderColor: 'var(--border-hairline)',
          }}
          className="absolute top-full left-0 z-50 mt-1.5 w-full min-w-64 overflow-hidden rounded-xl border shadow-[0_12px_32px_rgba(0,0,0,0.35)]"
        >
          {/* Search input at top of dropdown */}
          <div
            style={{ borderColor: 'var(--border-hairline)' }}
            className="relative flex items-center border-b px-2.5 py-2"
          >
            <Search
              className="pointer-events-none h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]"
              strokeWidth={1.5}
            />
            <input
              ref={searchInputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={isEn ? 'Search Google Fonts...' : 'Cari Google Fonts...'}
              className="w-full bg-transparent px-2 text-[12px] text-[var(--text-primary)] placeholder-[var(--text-muted)] outline-none"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery('')}
                className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                <X className="h-3.5 w-3.5" strokeWidth={1.5} />
              </button>
            )}
          </div>

          {/* List (uses default UI font for zero lag) */}
          <div className="max-h-60 overflow-y-auto p-1.5">
            {filteredRecommended.length > 0 && (
              <div>
                <div className="px-2 py-1 text-[11px] font-medium text-[var(--text-muted)]">
                  Recommended
                </div>
                {filteredRecommended.map((font) => {
                  const active = font === selected;
                  return (
                    <button
                      key={`rec-${font}`}
                      type="button"
                      onClick={() => handleSelect(font)}
                      style={
                        active
                          ? { backgroundColor: 'var(--bg-raised)' }
                          : undefined
                      }
                      className="flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-left text-[12px] text-[var(--text-primary)] transition-colors duration-100 hover:bg-[var(--bg-raised)]/70"
                    >
                      <span className="truncate">{font}</span>
                      {active && (
                        <Check
                          className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]"
                          strokeWidth={1.75}
                        />
                      )}
                    </button>
                  );
                })}
              </div>
            )}

            {filteredRecommended.length > 0 &&
              (filteredCatalog.items.length > 0 || loading) && (
                <div
                  style={{ borderColor: 'var(--border-hairline)' }}
                  className="my-1.5 border-t"
                />
              )}

            {loading && (
              <div className="px-2 py-3 text-center font-mono text-[11px] text-[var(--text-muted)]">
                {isEn ? 'Loading Google Fonts...' : 'Memuat Google Fonts...'}
              </div>
            )}

            {fetchError && (
              <div className="px-2 py-2 text-[11px] text-red-400">
                {fetchError}
              </div>
            )}

            {!loading && filteredCatalog.items.length > 0 && (
              <div>
                <div className="flex items-center justify-between px-2 py-1 text-[11px] font-medium text-[var(--text-muted)]">
                  <span>All Google Fonts</span>
                  <span className="font-mono text-[10px]">
                    {catalog.length}
                  </span>
                </div>
                {filteredCatalog.items.map((font) => {
                  const active = font === selected;
                  return (
                    <button
                      key={font}
                      type="button"
                      onClick={() => handleSelect(font)}
                      style={
                        active
                          ? { backgroundColor: 'var(--bg-raised)' }
                          : undefined
                      }
                      className="flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-left text-[12px] text-[var(--text-secondary)] transition-colors duration-100 hover:bg-[var(--bg-raised)]/70 hover:text-[var(--text-primary)]"
                    >
                      <span className="truncate">{font}</span>
                      {active && (
                        <Check
                          className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]"
                          strokeWidth={1.75}
                        />
                      )}
                    </button>
                  );
                })}
                {filteredCatalog.totalMatches > MAX_RENDERED_CATALOG && (
                  <div className="px-2 py-1.5 text-center font-mono text-[10px] text-[var(--text-muted)]">
                    {isEn
                      ? `Type to filter (${filteredCatalog.totalMatches} matches)`
                      : `Ketik untuk menyaring (${filteredCatalog.totalMatches} hasil)`}
                  </div>
                )}
              </div>
            )}

            {!loading &&
              filteredRecommended.length === 0 &&
              filteredCatalog.items.length === 0 && (
                <div className="px-2 py-4 text-center text-[12px] text-[var(--text-muted)]">
                  {isEn ? 'No matching fonts' : 'Font tidak ditemukan'}
                </div>
              )}
          </div>
        </div>
      )}
    </div>
  );
}
