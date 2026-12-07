import gsap from 'gsap';
import { Code2, FileText, Lightbulb, TableProperties } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { getTranslations } from '../i18n/translations';
import type { LanguageOption } from '../types/chat';

interface WelcomeScreenProps {
  language: LanguageOption;
  onSelectPrompt: (prompt: string) => void;
}

const CARD_ICONS = [Code2, TableProperties, Lightbulb, FileText] as const;

export function WelcomeScreen({ language, onSelectPrompt }: WelcomeScreenProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const t = getTranslations(language).welcome;

  useEffect(() => {
    const ctx = gsap.context(() => {
      gsap.fromTo(
        '.welcome-stagger',
        { y: 18, opacity: 0 },
        {
          y: 0,
          opacity: 1,
          duration: 0.55,
          stagger: 0.07,
          delay: 0.06,
          ease: 'power3.out',
        }
      );
    }, containerRef);

    return () => ctx.revert();
  }, []);

  return (
    <div
      ref={containerRef}
      className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-start justify-center px-4 py-6 sm:px-6 sm:py-12"
    >
      <div className="welcome-stagger mb-2 font-mono text-[12px] text-[var(--text-muted)]">
        {t.eyebrow}
      </div>

      <h1 className="welcome-stagger text-[24px] leading-[1.2] font-medium tracking-[-0.015em] text-[var(--text-primary)] sm:text-[32px]">
        {t.title}
      </h1>
      <p className="welcome-stagger mt-2 max-w-lg text-[14px] leading-6 text-[var(--text-secondary)]">
        {t.subtitle}
      </p>

      <div className="mt-6 grid w-full grid-cols-1 gap-2.5 sm:mt-8 sm:grid-cols-2 sm:gap-3">
        {t.cards.map((item, idx) => {
          const Icon = CARD_ICONS[idx] ?? Code2;
          return (
            <button
              key={item.title}
              type="button"
              onClick={() => onSelectPrompt(item.prompt)}
              style={{
                backgroundColor: 'var(--bg-card)',
                borderColor: 'var(--border-hairline)',
              }}
              className="welcome-stagger group flex items-start gap-3 rounded-xl border p-4 text-left transition-colors duration-150 hover:border-[var(--border-strong)] hover:bg-[var(--bg-raised)]"
            >
              <div
                style={{
                  backgroundColor: 'var(--bg-raised)',
                  borderColor: 'var(--border-hairline)',
                }}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border text-[var(--text-muted)] transition-colors duration-150 group-hover:text-[var(--text-primary)]"
              >
                <Icon className="h-4 w-4" strokeWidth={1.5} />
              </div>
              <div className="min-w-0">
                <div className="text-[14px] font-medium text-[var(--text-primary)]">
                  {item.title}
                </div>
                <div className="mt-1 text-[13px] leading-5 text-[var(--text-secondary)]">
                  {item.subtitle}
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
