import gsap from 'gsap';
import {
  Check,
  ChevronDown,
  ChevronRight,
  Moon,
  PanelLeftOpen,
  SquarePen,
  Sun,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { getTranslations } from '../i18n/translations';
import { DEFAULT_MODELS, type ApiSettings, type ModelOption } from '../types/chat';

interface HeaderProps {
  isSidebarPinned: boolean;
  onToggleSidebar: () => void;
  onHoverSidebarOpen: () => void;
  selectedModelId: string;
  onSelectModel: (id: string) => void;
  onNewChat: () => void;
  isDark: boolean;
  onToggleTheme: () => void;
  settings: ApiSettings;
  onToggleMockMode: () => void;
  onOpenUsage: () => void;
}

export function Header({
  isSidebarPinned,
  onToggleSidebar,
  onHoverSidebarOpen,
  selectedModelId,
  onSelectModel,
  onNewChat,
  isDark,
  onToggleTheme,
  settings,
  onToggleMockMode,
  onOpenUsage,
}: HeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const menuPanelRef = useRef<HTMLDivElement>(null);

  const t = getTranslations(settings.language).header;

  const selectedModel: ModelOption =
    DEFAULT_MODELS.find((m) => m.id === selectedModelId) ?? DEFAULT_MODELS[0];

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    if (menuOpen && menuPanelRef.current) {
      gsap.fromTo(
        menuPanelRef.current,
        { y: -6, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.18, ease: 'power3.out' }
      );
    }
  }, [menuOpen]);

  const smartModels = DEFAULT_MODELS.filter((m) => m.group === 'smart');
  const fastModels = DEFAULT_MODELS.filter((m) => m.group === 'fast');
  const reasoningModels = DEFAULT_MODELS.filter((m) => m.group === 'reasoning');

  const renderModelRow = (model: ModelOption) => {
    const active = model.id === selectedModel.id;
    return (
      <button
        key={model.id}
        type="button"
        onClick={() => {
          onSelectModel(model.id);
          setMenuOpen(false);
        }}
        style={active ? { backgroundColor: 'var(--bg-raised)' } : undefined}
        className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left transition-colors duration-150 hover:bg-[var(--bg-raised)]/60"
      >
        <div className="flex min-w-0 items-center gap-2">
          <Check
            className={`h-3.5 w-3.5 shrink-0 text-[var(--accent)] transition-opacity ${
              active ? 'opacity-100' : 'opacity-0'
            }`}
            strokeWidth={1.75}
          />
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="truncate text-[13px] font-medium text-[var(--text-primary)]">
                {model.name}
              </span>
              <span className="text-[11px] text-[var(--text-muted)]">
                {model.sub}
              </span>
            </div>
          </div>
        </div>

        <span
          style={{
            backgroundColor: 'var(--bg-page)',
            borderColor: 'var(--border-hairline)',
            color: 'var(--text-secondary)',
          }}
          className="shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px]"
        >
          {model.badge}
        </span>
      </button>
    );
  };

  const isLiveApi = !settings.mockMode;

  return (
    <header
      style={{
        borderColor: 'var(--border-hairline)',
        backgroundColor: 'var(--bg-page)',
      }}
      className="sticky top-0 z-20 flex h-14 shrink-0 items-center justify-between border-b px-4"
    >
      <div className="flex items-center gap-1">
        {!isSidebarPinned && (
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={onToggleSidebar}
              onMouseEnter={onHoverSidebarOpen}
              title={t.openSidebar}
              className="flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
            >
              <PanelLeftOpen className="h-4 w-4" strokeWidth={1.5} />
            </button>
            <button
              type="button"
              onClick={onNewChat}
              title={t.newChat}
              className="flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
            >
              <SquarePen className="h-4 w-4" strokeWidth={1.5} />
            </button>
          </div>
        )}

        {isSidebarPinned && (
          <button
            type="button"
            onClick={onToggleSidebar}
            title={t.openSidebar}
            className="flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)] md:hidden"
          >
            <PanelLeftOpen className="h-4 w-4" strokeWidth={1.5} />
          </button>
        )}

        {/* Model Switcher Dropdown */}
        <div className="relative" ref={dropdownRef}>
          <button
            type="button"
            onClick={() => setMenuOpen((o) => !o)}
            className="flex h-9 items-center gap-2 rounded-lg px-2.5 text-[14px] font-medium text-[var(--text-primary)] transition-colors duration-150 hover:bg-[var(--bg-raised)]"
          >
            <span>{selectedModel.name}</span>
            <span className="font-mono text-[12px] text-[var(--text-muted)]">
              {selectedModel.sub}
            </span>
            <ChevronDown
              className={`h-4 w-4 text-[var(--text-muted)] transition-transform duration-150 ${
                menuOpen ? 'rotate-180' : ''
              }`}
              strokeWidth={1.5}
            />
          </button>

          {menuOpen && (
            <div
              ref={menuPanelRef}
              style={{
                backgroundColor: 'var(--bg-card)',
                borderColor: 'var(--border-hairline)',
              }}
              className="absolute top-full left-0 mt-2 w-80 overflow-hidden rounded-xl border shadow-[0_12px_32px_rgba(0,0,0,0.3)] sm:w-96"
            >
              <div className="px-3.5 pt-2.5 pb-1 text-[11px] font-medium text-[var(--text-muted)]">
                Model
              </div>

              <div className="max-h-[70vh] overflow-y-auto px-1.5 pb-1.5">
                {/* Category 1: Smart Mode */}
                <div className="px-2.5 pt-1.5 pb-1 text-[11px] font-medium text-[var(--text-muted)]">
                  Smart Mode
                </div>
                <div className="space-y-0.5">
                  {smartModels.map(renderModelRow)}
                </div>

                {/* Thin Divider */}
                <div
                  style={{ borderColor: 'var(--border-hairline)' }}
                  className="my-1.5 border-t"
                />

                {/* Category 2: Fast & Coding */}
                <div className="px-2.5 pt-1 pb-1 text-[11px] font-medium text-[var(--text-muted)]">
                  Fast & Coding
                </div>
                <div className="space-y-0.5">
                  {fastModels.map(renderModelRow)}
                </div>

                {/* Thin Divider */}
                <div
                  style={{ borderColor: 'var(--border-hairline)' }}
                  className="my-1.5 border-t"
                />

                {/* Category 3: Reasoning & Vision */}
                <div className="px-2.5 pt-1 pb-1 text-[11px] font-medium text-[var(--text-muted)]">
                  Reasoning & Vision
                </div>
                <div className="space-y-0.5">
                  {reasoningModels.map(renderModelRow)}
                </div>
              </div>

              {/* Thin Divider + View Usage */}
              <div
                style={{ borderColor: 'var(--border-hairline)' }}
                className="border-t p-1.5"
              >
                <button
                  type="button"
                  onClick={() => {
                    setMenuOpen(false);
                    onOpenUsage();
                  }}
                  className="flex h-8 w-full items-center justify-between rounded-lg px-2.5 text-[12px] font-medium text-[var(--text-secondary)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
                >
                  <span>View Usage</span>
                  <ChevronRight className="h-3.5 w-3.5" strokeWidth={1.5} />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Right status + MOCK_MODE toggle + theme toggle */}
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onToggleMockMode}
          title="Toggle MOCK_MODE (0 Token vs Live API)"
          style={{
            backgroundColor: settings.mockMode
              ? 'var(--accent-soft)'
              : 'var(--bg-card)',
            borderColor: settings.mockMode
              ? 'var(--accent)'
              : 'var(--border-hairline)',
            color: settings.mockMode
              ? 'var(--accent)'
              : 'var(--text-secondary)',
          }}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 font-mono text-[11px] font-medium transition-colors duration-150 hover:opacity-90"
        >
          <span
            className="inline-block h-1.5 w-1.5 rounded-full"
            style={{
              backgroundColor: settings.mockMode
                ? 'var(--accent)'
                : '#ef4444',
            }}
          />
          <span>{settings.mockMode ? 'MOCK_MODE=True' : 'LIVE API'}</span>
        </button>

        <div className="hidden items-center gap-1.5 text-[12px] text-[var(--text-muted)] sm:flex">
          <span
            className="inline-block h-1.5 w-1.5 rounded-full"
            style={{
              backgroundColor: isLiveApi ? 'var(--accent)' : 'var(--text-muted)',
            }}
          />
          <span className="font-mono">
            {selectedModel.name} · {selectedModel.providerLabel}
          </span>
        </div>

        <button
          type="button"
          onClick={onToggleTheme}
          title={isDark ? t.lightTheme : t.darkTheme}
          className="flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
        >
          {isDark ? (
            <Sun className="h-4 w-4" strokeWidth={1.5} />
          ) : (
            <Moon className="h-4 w-4" strokeWidth={1.5} />
          )}
        </button>
      </div>
    </header>
  );
}
