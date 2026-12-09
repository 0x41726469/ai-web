export const RECOMMENDED_FONTS = [
  'Lexend Deca',
  'Inter',
  'Plus Jakarta Sans',
  'Geist',
  'Space Grotesk',
  'JetBrains Mono',
  'Fira Code',
] as const;

const FONTS_CACHE_KEY = 'novachat_google_fonts_cache_v1';
const SELECTED_FONT_KEY = 'novachat_selected_font_v1';
const DYNAMIC_LINK_ID = 'dynamic-google-font';
const MONO_LINK_ID = 'dynamic-google-mono-font';
const MONO_FONT_HREF =
  'https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&display=swap';
const DEFAULT_FONT = 'Lexend Deca';
const SAFE_FONT_NAME_RE = /^[A-Za-z0-9 _-]{1,64}$/;

const LEGACY_FONT_MAP: Record<string, string> = {
  'lexend-deca': 'Lexend Deca',
  'ibm-plex-sans': 'IBM Plex Sans',
  inter: 'Inter',
  'space-grotesk': 'Space Grotesk',
};

export function normalizeFontName(raw?: string): string {
  if (!raw || !raw.trim()) return DEFAULT_FONT;
  const trimmed = raw.trim();
  const mapped = LEGACY_FONT_MAP[trimmed] ?? trimmed;
  return SAFE_FONT_NAME_RE.test(mapped) ? mapped : DEFAULT_FONT;
}

export function getSavedFont(): string {
  try {
    const saved = localStorage.getItem(SELECTED_FONT_KEY);
    return normalizeFontName(saved ?? undefined);
  } catch {
    return 'Lexend Deca';
  }
}

function ensureAsyncStylesheet(id: string, href: string): void {
  let linkEl = document.getElementById(id) as HTMLLinkElement | null;
  if (!linkEl) {
    linkEl = document.createElement('link');
    linkEl.id = id;
    linkEl.rel = 'stylesheet';
    document.head.appendChild(linkEl);
  }
  if (linkEl.href !== href) {
    linkEl.href = href;
  }
}

export function applyGoogleFont(fontNameRaw: string): void {
  const fontName = normalizeFontName(fontNameRaw);
  const encoded = encodeURIComponent(fontName).replace(/%20/g, '+');
  const href = `https://fonts.googleapis.com/css2?family=${encoded}:wght@400;500;600;700&display=swap`;

  ensureAsyncStylesheet(DYNAMIC_LINK_ID, href);
  ensureAsyncStylesheet(MONO_LINK_ID, MONO_FONT_HREF);

  const stack = `'${fontName}', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif`;
  document.documentElement.style.setProperty('--font-sans', stack);
  document.body.style.fontFamily = stack;

  try {
    localStorage.setItem(SELECTED_FONT_KEY, fontName);
  } catch {
    // Ignore storage errors
  }
}

interface FontsourceEntry {
  id: string;
  family: string;
}

let inFlightCatalog: Promise<string[]> | null = null;

export async function fetchGoogleFontsCatalog(): Promise<string[]> {
  try {
    const cachedRaw = localStorage.getItem(FONTS_CACHE_KEY);
    if (cachedRaw) {
      const cached = JSON.parse(cachedRaw) as {
        ts: number;
        families: string[];
      };
      if (
        Array.isArray(cached.families) &&
        cached.families.length > 0 &&
        Date.now() - cached.ts < 7 * 86_400_000
      ) {
        return cached.families;
      }
    }
  } catch {
    // Ignore cache parse error
  }

  if (inFlightCatalog) {
    return inFlightCatalog;
  }

  inFlightCatalog = (async () => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 8000);
    try {
      const res = await fetch('https://api.fontsource.org/v1/fonts', {
        signal: controller.signal,
      });
      if (!res.ok) {
        throw new Error(`Fontsource API error (${res.status})`);
      }
      const items = (await res.json()) as FontsourceEntry[];
      const families = Array.from(
        new Set(
          items
            .map((item) => item.family?.trim())
            .filter(
              (f): f is string => Boolean(f) && SAFE_FONT_NAME_RE.test(f)
            )
        )
      ).sort((a, b) => a.localeCompare(b));

      try {
        localStorage.setItem(
          FONTS_CACHE_KEY,
          JSON.stringify({ ts: Date.now(), families })
        );
      } catch {
        // Ignore storage quota errors
      }
      return families;
    } finally {
      window.clearTimeout(timer);
      inFlightCatalog = null;
    }
  })();

  return inFlightCatalog;
}
