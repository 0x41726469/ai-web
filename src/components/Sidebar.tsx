import gsap from 'gsap';
import {
  Check,
  MessageSquare,
  PanelLeftClose,
  Pencil,
  Pin,
  Plus,
  Search,
  SlidersHorizontal,
  Trash2,
  X,
} from 'lucide-react';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { getTranslations } from '../i18n/translations';
import type { ApiSettings, Conversation } from '../types/chat';

interface SidebarProps {
  isPinned: boolean;
  isHoverOpen: boolean;
  isMobileOpen: boolean;
  onHoverEnter: () => void;
  onHoverLeave: () => void;
  onTogglePin: () => void;
  onCloseMobile: () => void;
  conversations: Conversation[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNewChat: () => void;
  onDelete: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onOpenSettings: () => void;
  settings: ApiSettings;
}

type GroupKey = 'today' | 'yesterday' | 'last7Days' | 'older';

function getGroupKey(timestamp: number): GroupKey {
  const now = new Date();
  const startOfToday = new Date(
    now.getFullYear(),
    now.getMonth(),
    now.getDate()
  ).getTime();
  const startOfYesterday = startOfToday - 86_400_000;
  const sevenDaysAgo = startOfToday - 7 * 86_400_000;

  if (timestamp >= startOfToday) return 'today';
  if (timestamp >= startOfYesterday) return 'yesterday';
  if (timestamp >= sevenDaysAgo) return 'last7Days';
  return 'older';
}

export function Sidebar({
  isPinned,
  isHoverOpen,
  isMobileOpen,
  onHoverEnter,
  onHoverLeave,
  onTogglePin,
  onCloseMobile,
  conversations,
  activeId,
  onSelect,
  onNewChat,
  onDelete,
  onRename,
  onOpenSettings,
  settings,
}: SidebarProps) {
  const [query, setQuery] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  useEffect(() => {
    const trimmed = query.trim();
    const timer = setTimeout(() => {
      setDebouncedQuery(trimmed);
    }, trimmed ? 180 : 0);
    return () => clearTimeout(timer);
  }, [query]);
  const [isDesktop, setIsDesktop] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 768 : true
  );

  const floatingRef = useRef<HTMLElement>(null);
  const hasMountedRef = useRef(false);
  const t = getTranslations(settings.language).sidebar;

  useEffect(() => {
    const onResize = () => setIsDesktop(window.innerWidth >= 768);
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  const showFloating = isDesktop ? !isPinned && isHoverOpen : isMobileOpen;

  useLayoutEffect(() => {
    const el = floatingRef.current;
    if (!el) return;

    if (isDesktop && isPinned) {
      hasMountedRef.current = true;
      gsap.set(el, { clearProps: 'transform,opacity,visibility' });
      return;
    }

    if (!hasMountedRef.current) {
      hasMountedRef.current = true;
      if (!showFloating) {
        gsap.set(el, { x: -264, autoAlpha: 0 });
        return;
      }
    }

    if (showFloating) {
      gsap.killTweensOf(el);
      gsap.fromTo(
        el,
        { x: -264, autoAlpha: 0 },
        {
          x: 0,
          autoAlpha: 1,
          duration: 0.32,
          ease: 'power3.out',
        }
      );
    } else {
      gsap.killTweensOf(el);
      gsap.to(el, {
        x: -264,
        autoAlpha: 0,
        duration: 0.24,
        ease: 'power2.inOut',
      });
    }
  }, [showFloating, isDesktop, isPinned]);

  const grouped = useMemo(() => {
    const q = debouncedQuery.toLowerCase();
    const filtered = conversations.filter((c) => {
      if (!q) return true;
      return (
        c.title.toLowerCase().includes(q) ||
        c.messages.some((m) => m.content.toLowerCase().includes(q))
      );
    });

    const order: GroupKey[] = ['today', 'yesterday', 'last7Days', 'older'];
    const buckets: Record<GroupKey, Conversation[]> = {
      today: [],
      yesterday: [],
      last7Days: [],
      older: [],
    };

    for (const conv of filtered) {
      buckets[getGroupKey(conv.updatedAt)].push(conv);
    }

    return order
      .map((key) => ({ key, label: t[key], items: buckets[key] }))
      .filter((g) => g.items.length > 0);
  }, [conversations, debouncedQuery, t]);

  const startEditing = (conv: Conversation) => {
    setEditingId(conv.id);
    setEditTitle(conv.title);
  };

  const commitEdit = () => {
    if (editingId && editTitle.trim()) {
      onRename(editingId, editTitle.trim());
    }
    setEditingId(null);
  };

  const isLiveApi = !settings.mockMode;

  const providerLabel = 'NetCore Engine';

  const isInlinePinned = isDesktop && isPinned;

  return (
    <>
      {/* Desktop invisible left-edge hover trigger when unpinned */}
      {isDesktop && !isPinned && (
        <div
          onMouseEnter={onHoverEnter}
          aria-hidden="true"
          className="fixed inset-y-0 left-0 z-30 w-5 cursor-e-resize"
        />
      )}

      {/* Mobile backdrop */}
      {!isDesktop && isMobileOpen && (
        <div
          onClick={onCloseMobile}
          className="fixed inset-0 z-30 bg-black/50 transition-opacity duration-200"
        />
      )}

      <aside
        ref={floatingRef}
        onMouseEnter={() => {
          if (isDesktop && !isPinned) onHoverEnter();
        }}
        onMouseLeave={() => {
          if (isDesktop && !isPinned) onHoverLeave();
        }}
        style={{
          backgroundColor: 'var(--bg-sidebar)',
          borderColor: 'var(--border-hairline)',
        }}
        className={
          isInlinePinned
            ? 'relative z-20 flex h-full w-[264px] shrink-0 flex-col border-r'
            : 'fixed inset-y-0 left-0 z-40 flex h-full w-[264px] flex-col border-r shadow-[0_12px_32px_rgba(0,0,0,0.22)]'
        }
      >
        {/* Top bar */}
        <div className="flex h-14 items-center justify-between gap-2 px-4">
          <button
            type="button"
            onClick={onNewChat}
            style={{
              backgroundColor: 'var(--bg-card)',
              borderColor: 'var(--border-hairline)',
              color: 'var(--text-primary)',
            }}
            className="flex h-9 flex-1 items-center justify-between rounded-lg border px-3 text-[13px] font-medium transition-colors duration-150 hover:bg-[var(--bg-raised)]"
          >
            <span className="flex items-center gap-2">
              <Plus className="h-4 w-4 text-[var(--text-muted)]" strokeWidth={1.5} />
              <span>{t.newChat}</span>
            </span>
            <kbd className="kbd-cap">Ctrl K</kbd>
          </button>

          <button
            type="button"
            onClick={isDesktop ? onTogglePin : onCloseMobile}
            title={
              isDesktop
                ? isPinned
                  ? t.unpinSidebar
                  : t.pinSidebar
                : t.closeSidebar
            }
            className="flex h-9 w-9 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
          >
            {isDesktop ? (
              isPinned ? (
                <PanelLeftClose className="h-4 w-4" strokeWidth={1.5} />
              ) : (
                <Pin className="h-4 w-4" strokeWidth={1.5} />
              )
            ) : (
              <X className="h-4 w-4" strokeWidth={1.5} />
            )}
          </button>
        </div>

        {/* Search input */}
        <div className="px-4 pb-2">
          <div className="relative flex items-center">
            <Search
              className="pointer-events-none absolute left-3 h-4 w-4 text-[var(--text-muted)]"
              strokeWidth={1.5}
            />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t.searchPlaceholder}
              style={{
                backgroundColor: 'var(--bg-card)',
                borderColor: 'var(--border-hairline)',
                color: 'var(--text-primary)',
              }}
              className="h-9 w-full rounded-lg border pr-8 pl-9 text-[13px] placeholder-[var(--text-muted)] outline-none transition-colors duration-150 focus:border-[var(--border-strong)]"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery('')}
                className="absolute right-2.5 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                <X className="h-4 w-4" strokeWidth={1.5} />
              </button>
            )}
          </div>
        </div>

        {/* Conversation list */}
        <div className="flex-1 overflow-y-auto px-3 pb-4">
          {grouped.length === 0 ? (
            <div className="px-3 py-8 text-center text-[13px] text-[var(--text-muted)]">
              {query ? t.noMatches : t.noHistory}
            </div>
          ) : (
            grouped.map((group) => (
              <div key={group.key}>
                <div className="mt-6 mb-2 px-2 text-[12px] font-normal text-[var(--text-muted)]">
                  {group.label}
                </div>
                <div className="space-y-0.5">
                  {group.items.map((conv) => {
                    const isActive = conv.id === activeId;
                    const isEditing = editingId === conv.id;

                    return (
                      <div
                        key={conv.id}
                        style={
                          isActive
                            ? {
                                backgroundColor: 'var(--bg-raised)',
                                color: 'var(--text-primary)',
                              }
                            : undefined
                        }
                        className={`group relative flex h-9 items-center rounded-lg transition-colors duration-150 ${
                          isActive
                            ? 'font-medium'
                            : 'text-[var(--text-secondary)] hover:bg-[var(--bg-raised)]/60 hover:text-[var(--text-primary)]'
                        }`}
                      >
                        {isEditing ? (
                          <div className="flex w-full items-center gap-1 px-2">
                            <input
                              type="text"
                              autoFocus
                              value={editTitle}
                              onChange={(e) => setEditTitle(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') commitEdit();
                                if (e.key === 'Escape') setEditingId(null);
                              }}
                              onBlur={commitEdit}
                              style={{
                                backgroundColor: 'var(--bg-card)',
                                borderColor: 'var(--accent)',
                                color: 'var(--text-primary)',
                              }}
                              className="h-7 w-full rounded border px-2 text-[13px] outline-none"
                            />
                            <button
                              type="button"
                              onClick={commitEdit}
                              className="p-1 text-[var(--accent)]"
                            >
                              <Check className="h-4 w-4" strokeWidth={1.5} />
                            </button>
                          </div>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => onSelect(conv.id)}
                              className="flex h-full min-w-0 flex-1 items-center gap-2 px-2.5 text-left text-[13px]"
                            >
                              <MessageSquare
                                className="h-4 w-4 shrink-0 text-[var(--text-muted)]"
                                strokeWidth={1.5}
                              />
                              <span className="truncate">{conv.title}</span>
                            </button>
                            <div
                              className={`flex items-center gap-0.5 pr-1.5 transition-opacity duration-150 ${
                                isActive || confirmDeleteId === conv.id
                                  ? 'opacity-100'
                                  : 'opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 [@media(hover:none)]:opacity-100'
                              }`}
                            >
                              {confirmDeleteId === conv.id ? (
                                <>
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      setConfirmDeleteId(null);
                                      onDelete(conv.id);
                                    }}
                                    title={
                                      settings.language === 'en'
                                        ? 'Confirm delete'
                                        : 'Konfirmasi hapus'
                                    }
                                    className="rounded p-1 text-red-500 transition-colors duration-150 hover:bg-red-500/10"
                                  >
                                    <Check className="h-4 w-4" strokeWidth={1.5} />
                                  </button>
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      setConfirmDeleteId(null);
                                    }}
                                    title={
                                      settings.language === 'en' ? 'Cancel' : 'Batal'
                                    }
                                    className="rounded p-1 text-[var(--text-muted)] transition-colors duration-150 hover:text-[var(--text-primary)]"
                                  >
                                    <X className="h-4 w-4" strokeWidth={1.5} />
                                  </button>
                                </>
                              ) : (
                                <>
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      setConfirmDeleteId(null);
                                      startEditing(conv);
                                    }}
                                    title={t.renameTitle}
                                    className="rounded p-1 text-[var(--text-muted)] transition-colors duration-150 hover:text-[var(--text-primary)]"
                                  >
                                    <Pencil className="h-4 w-4" strokeWidth={1.5} />
                                  </button>
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      setConfirmDeleteId(conv.id);
                                    }}
                                    title={t.deleteChat}
                                    className="rounded p-1 text-[var(--text-muted)] transition-colors duration-150 hover:text-red-500"
                                  >
                                    <Trash2 className="h-4 w-4" strokeWidth={1.5} />
                                  </button>
                                </>
                              )}
                            </div>
                          </>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>

        {/* Bottom settings & provider status */}
        <div
          style={{ borderColor: 'var(--border-hairline)' }}
          className="border-t p-3"
        >
          <button
            type="button"
            onClick={onOpenSettings}
            className="flex h-11 w-full items-center justify-between rounded-lg px-2.5 text-left transition-colors duration-150 hover:bg-[var(--bg-raised)]"
          >
            <div className="flex items-center gap-2.5">
              <div
                style={{
                  backgroundColor: 'var(--bg-card)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="flex h-8 w-8 items-center justify-center rounded-lg border text-[var(--text-secondary)]"
              >
                <SlidersHorizontal className="h-4 w-4" strokeWidth={1.5} />
              </div>
              <div>
                <div className="text-[13px] font-medium text-[var(--text-primary)]">
                  {t.aiSettings}
                </div>
                <div className="flex items-center gap-1.5 text-[12px] text-[var(--text-muted)]">
                  <span
                    className="inline-block h-1.5 w-1.5 rounded-full"
                    style={{
                      backgroundColor: isLiveApi
                        ? 'var(--accent)'
                        : 'var(--text-muted)',
                    }}
                  />
                  <span className="font-mono">{providerLabel}</span>
                </div>
              </div>
            </div>
          </button>
        </div>
      </aside>
    </>
  );
}
