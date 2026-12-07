import { Check, Copy } from 'lucide-react';
import { memo, useState, type ReactNode } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { getTranslations } from '../i18n/translations';
import type { LanguageOption } from '../types/chat';

interface CodeBlockProps {
  language?: string;
  uiLanguage: LanguageOption;
  children: string;
}

function CodeBlock({ language, uiLanguage, children }: CodeBlockProps) {
  const [copied, setCopied] = useState(false);
  const t = getTranslations(uiLanguage).markdown;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(children);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard fallback ignored
    }
  };

  return (
    <div
      style={{
        backgroundColor: 'var(--bg-sidebar)',
        borderColor: 'var(--border-hairline)',
      }}
      className="my-4 overflow-hidden rounded-xl border"
    >
      <div
        style={{
          backgroundColor: 'var(--bg-card)',
          borderColor: 'var(--border-hairline)',
        }}
        className="flex h-9 items-center justify-between border-b px-3 text-[12px] text-[var(--text-muted)]"
      >
        <span className="font-mono lowercase">{language || 'text'}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[12px] font-medium text-[var(--text-secondary)] transition-colors duration-150 hover:bg-[var(--bg-raised)] hover:text-[var(--text-primary)]"
        >
          {copied ? (
            <>
              <Check className="h-4 w-4 text-[var(--accent)]" strokeWidth={1.5} />
              <span className="text-[var(--accent)]">{t.copied}</span>
            </>
          ) : (
            <>
              <Copy className="h-4 w-4" strokeWidth={1.5} />
              <span>{t.copy}</span>
            </>
          )}
        </button>
      </div>
      <pre className="overflow-x-auto p-4 text-[13px] leading-6 text-[var(--text-primary)]">
        <code>{children}</code>
      </pre>
    </div>
  );
}

interface MarkdownRendererProps {
  content: string;
  isStreaming?: boolean;
  language?: LanguageOption;
}

export const MarkdownRenderer = memo(function MarkdownRenderer({
  content,
  isStreaming,
  language = 'id',
}: MarkdownRendererProps) {
  return (
    <div
      className={`break-words text-[14px] leading-6 text-[var(--text-primary)] sm:text-[15px] sm:leading-7 ${
        isStreaming ? 'streaming-caret' : ''
      }`}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }: { children?: ReactNode }) => (
            <h1 className="mt-6 mb-3 text-[20px] leading-7 font-medium tracking-[-0.01em] text-[var(--text-primary)]">
              {children}
            </h1>
          ),
          h2: ({ children }: { children?: ReactNode }) => (
            <h2 className="mt-5 mb-2 text-[17px] leading-6 font-medium text-[var(--text-primary)]">
              {children}
            </h2>
          ),
          h3: ({ children }: { children?: ReactNode }) => (
            <h3 className="mt-4 mb-2 text-[15px] leading-6 font-medium text-[var(--text-primary)]">
              {children}
            </h3>
          ),
          p: ({ children }: { children?: ReactNode }) => (
            <p className="mb-3 last:mb-0">{children}</p>
          ),
          ul: ({ children }: { children?: ReactNode }) => (
            <ul className="mb-3 ml-5 list-disc space-y-1.5 last:mb-0">{children}</ul>
          ),
          ol: ({ children }: { children?: ReactNode }) => (
            <ol className="mb-3 ml-5 list-decimal space-y-1.5 last:mb-0">{children}</ol>
          ),
          li: ({ children }: { children?: ReactNode }) => (
            <li className="pl-1">{children}</li>
          ),
          blockquote: ({ children }: { children?: ReactNode }) => (
            <blockquote
              style={{
                borderColor: 'var(--accent)',
                backgroundColor: 'var(--bg-card)',
                color: 'var(--text-secondary)',
              }}
              className="my-3 rounded-r-lg border-l-2 py-2 pr-4 pl-4"
            >
              {children}
            </blockquote>
          ),
          a: ({ href, children }: { href?: string; children?: ReactNode }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-[var(--accent)] underline underline-offset-2"
            >
              {children}
            </a>
          ),
          img: ({ src, alt }: { src?: string; alt?: string }) => {
            const label = `[gambar diblokir: ${alt || 'tanpa alt'}]`;
            const isSafeHttp =
              typeof src === 'string' && /^https?:\/\//i.test(src);
            if (isSafeHttp) {
              return (
                <a
                  href={src}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-block font-mono text-[12px] text-[var(--accent)] underline underline-offset-2"
                >
                  {label}
                </a>
              );
            }
            return (
              <span className="font-mono text-[12px] text-[var(--text-muted)]">
                {label}
              </span>
            );
          },
          table: ({ children }: { children?: ReactNode }) => (
            <div
              style={{ borderColor: 'var(--border-hairline)' }}
              className="my-4 overflow-x-auto rounded-xl border"
            >
              <table className="w-full border-collapse text-left text-[13px] tabular-nums">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }: { children?: ReactNode }) => (
            <thead
              style={{
                backgroundColor: 'var(--bg-card)',
                color: 'var(--text-secondary)',
              }}
              className="text-[12px] font-medium"
            >
              {children}
            </thead>
          ),
          th: ({ children }: { children?: ReactNode }) => (
            <th
              style={{ borderColor: 'var(--border-hairline)' }}
              className="border-b px-4 py-2.5 font-medium"
            >
              {children}
            </th>
          ),
          td: ({ children }: { children?: ReactNode }) => (
            <td
              style={{ borderColor: 'var(--border-hairline)' }}
              className="border-b px-4 py-2.5 text-[var(--text-primary)]"
            >
              {children}
            </td>
          ),
          code: ({
            className,
            children,
          }: {
            className?: string;
            children?: ReactNode;
          }) => {
            const match = /language-(\w+)/.exec(className || '');
            const raw = String(children ?? '').replace(/\n$/, '');
            const isBlock = Boolean(match) || raw.includes('\n');

            if (isBlock) {
              return (
                <CodeBlock language={match?.[1]} uiLanguage={language}>
                  {raw}
                </CodeBlock>
              );
            }

            return (
              <code
                style={{
                  backgroundColor: 'var(--bg-raised)',
                  color: 'var(--text-primary)',
                }}
                className="rounded px-1.5 py-0.5 font-mono text-[13px]"
              >
                {children}
              </code>
            );
          },
          pre: ({ children }: { children?: ReactNode }) => <>{children}</>,
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
});
