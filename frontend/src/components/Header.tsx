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
import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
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
  isAdmin?: boolean;
  dynamicModels?: ModelOption[];
  byokKeys?: Record<string, string>;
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
  isAdmin = false,
  dynamicModels,
  byokKeys,
  onToggleMockMode,
  onOpenUsage,
}: HeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [panelStyle, setPanelStyle] = useState<{
    top: number;
    left: number;
    width: number;
    listMaxHeight: number;
  } | null>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuPanelRef = useRef<HTMLDivElement>(null);

  const t = getTranslations(settings.language).header;

  const smartDefaults = DEFAULT_MODELS.filter((m) => m.group === 'smart');
  const combinedModels =
    dynamicModels && dynamicModels.length > 0
      ? [...smartDefaults, ...dynamicModels]
      : DEFAULT_MODELS;

  const visibleModels = combinedModels.filter(
    (m) =>
      !m.adminOnly ||
      isAdmin ||
      Boolean(m.providerId && byokKeys?.[m.providerId]?.trim())
  );
  const selectedModel: ModelOption =
    visibleModels.find((m) => m.id === selectedModelId) ?? visibleModels[0];

  const computePanelStyle = useCallback(() => {
    const btn = triggerRef.current;
    if (!btn) return null;
    const rect = btn.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const margin = 8;
    const desiredWidth = vw >= 640 ? 400 : 344;
    const width = Math.min(desiredWidth, vw - margin * 2);
    const left = Math.max(margin, Math.min(rect.left, vw - width - margin));
    const top = rect.bottom + 8;
    const availableHeight = Math.max(200, vh - top - 16);
    const listMaxHeight = Math.min(
      Math.round(vh * 0.7),
      Math.max(120, availableHeight - 86)
    );
    return { top, left, width, listMaxHeight };
  }, []);

  const handleToggleMenu = () => {
    if (menuOpen) {
      setMenuOpen(false);
      return;
    }
    setPanelStyle(computePanelStyle());
    setMenuOpen(true);
  };

  useEffect(() => {
    if (!menuOpen) return;
    const updateOnViewportChange = () => {
      const next = computePanelStyle();
      if (next) setPanelStyle(next);
    };
    const handleClickOutside = (event: MouseEvent) => {
      const target = event.target as Node;
      const inTrigger = dropdownRef.current?.contains(target) ?? false;
      const inPanel = menuPanelRef.current?.contains(target) ?? false;
      if (!inTrigger && !inPanel) {
        setMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMenuOpen(false);
        triggerRef.current?.focus();
      }
    };
    window.addEventListener('resize', updateOnViewportChange);
    window.addEventListener('scroll', updateOnViewportChange, true);
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('resize', updateOnViewportChange);
      window.removeEventListener('scroll', updateOnViewportChange, true);
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [menuOpen, computePanelStyle]);

  useEffect(() => {
    if (menuOpen && menuPanelRef.current) {
      gsap.fromTo(
        menuPanelRef.current,
        { y: -6, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.18, ease: 'power3.out' }
      );
    }
  }, [menuOpen]);

  const smartModels = visibleModels.filter((m) => m.group === 'smart');
  const fastModels = visibleModels.filter((m) => m.group === 'fast');
  const reasoningModels = visibleModels.filter((m) => m.group === 'reasoning');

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
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <Check
            className={`h-3.5 w-3.5 shrink-0 text-[var(--accent)] transition-opacity ${
              active ? 'opacity-100' : 'opacity-0'
            }`}
            strokeWidth={1.75}
          />
          <div className="min-w-0 flex-1">
            <div className="flex min-w-0 items-center gap-1.5">
              <span className="truncate text-[13px] font-medium text-[var(--text-primary)]">
                {model.name}
              </span>
              <span className="shrink-0 whitespace-nowrap text-[11px] text-[var(--text-muted)]">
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
          className="shrink-0 whitespace-nowrap rounded border px-1.5 py-0.5 font-mono text-[10px]"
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
            ref={triggerRef}
            type="button"
            aria-expanded={menuOpen}
            aria-haspopup="listbox"
            onClick={handleToggleMenu}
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

          {menuOpen &&
            panelStyle &&
            createPortal(
              <div
                ref={menuPanelRef}
                style={{
                  position: 'fixed',
                  top: panelStyle.top,
                  left: panelStyle.left,
                  width: panelStyle.width,
                  backgroundColor: 'var(--bg-card)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="z-50 overflow-hidden rounded-xl border shadow-[0_12px_32px_rgba(0,0,0,0.3)]"
              >
                <div className="px-3.5 pt-2.5 pb-1 text-[11px] font-medium text-[var(--text-muted)]">
                  Model
                </div>

                <div
                  style={{ maxHeight: panelStyle.listMaxHeight }}
                  className="overflow-y-auto px-1.5 pb-1.5"
                >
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
              </div>,
              document.body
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
