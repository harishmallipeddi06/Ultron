/**
 * Orb Theme System — JSON theme schema, presets, validation, and utilities.
 * Used by both the HUD (NeuralOrb via hueAngle) and desktop orb widgets.
 */

export type OrbThemeName = 'ultron-red' | 'ultron-blue' | 'ultron-green' | 'custom';

export interface OrbTheme {
  name: OrbThemeName;
  label: string;
  primary: string;      // Main orb color (used for hue shift in NeuralOrb)
  secondary: string;    // Secondary color (rims, glows)
  accent: string;       // Accent color (energy swirl, highlights)
  bgPrimary?: string;   // Optional: HUD background primary
  bgSecondary?: string; // Optional: HUD background secondary
}

/** Built-in theme presets. */
export const ORB_THEME_PRESETS: Record<Exclude<OrbThemeName, 'custom'>, OrbTheme> = {
  'ultron-red': {
    name: 'ultron-red',
    label: 'Ultron Red',
    primary: '#ff1a1a',
    secondary: '#cc0000',
    accent: '#ff6600',
    bgPrimary: '#0a0000',
    bgSecondary: '#120000',
  },
  'ultron-blue': {
    name: 'ultron-blue',
    label: 'Ultron Blue',
    primary: '#0066ff',
    secondary: '#0044cc',
    accent: '#0099ff',
    bgPrimary: '#05051a',
    bgSecondary: '#0a0a25',
  },
  'ultron-green': {
    name: 'ultron-green',
    label: 'Ultron Green',
    primary: '#00ff88',
    secondary: '#00cc66',
    accent: '#66ff33',
    bgPrimary: '#0a1a0d',
    bgSecondary: '#122515',
  },
};

/** Default custom theme values. */
export const DEFAULT_CUSTOM_THEME: OrbTheme = {
  name: 'custom',
  label: 'Custom',
  primary: '#ff1a1a',
  secondary: '#cc0000',
  accent: '#ff6600',
  bgPrimary: '#0a0000',
  bgSecondary: '#120000',
};

/** All available theme options for UI selectors. */
export const ORB_THEME_OPTIONS: OrbTheme[] = [
  ORB_THEME_PRESETS['ultron-red'],
  ORB_THEME_PRESETS['ultron-blue'],
  ORB_THEME_PRESETS['ultron-green'],
  DEFAULT_CUSTOM_THEME,
];

/** Get theme by name, falling back to Ultron Red. */
export function getOrbTheme(name: OrbThemeName, custom?: Partial<OrbTheme>): OrbTheme {
  if (name === 'custom') {
    return { ...DEFAULT_CUSTOM_THEME, ...custom, name: 'custom', label: 'Custom' };
  }
  return ORB_THEME_PRESETS[name] ?? ORB_THEME_PRESETS['ultron-red'];
}

/** Validate a hex color string (#rrggbb or #rgb). */
export function isValidHexColor(color: string): boolean {
  return /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(color);
}

/** Validate a complete theme object. */
export function validateOrbTheme(theme: Partial<OrbTheme>): string[] {
  const errors: string[] = [];
  if (!theme.primary || !isValidHexColor(theme.primary)) {
    errors.push('Primary color must be a valid hex color (e.g., #ff1a1a)');
  }
  if (!theme.secondary || !isValidHexColor(theme.secondary)) {
    errors.push('Secondary color must be a valid hex color');
  }
  if (!theme.accent || !isValidHexColor(theme.accent)) {
    errors.push('Accent color must be a valid hex color');
  }
  if (theme.bgPrimary && !isValidHexColor(theme.bgPrimary)) {
    errors.push('Background primary must be a valid hex color');
  }
  if (theme.bgSecondary && !isValidHexColor(theme.bgSecondary)) {
    errors.push('Background secondary must be a valid hex color');
  }
  return errors;
}

/** Convert theme to CSS custom properties for HUD theming. */
export function themeToCssVars(theme: OrbTheme): Record<string, string> {
  return {
    '--orb-primary': theme.primary,
    '--orb-secondary': theme.secondary,
    '--orb-accent': theme.accent,
    '--orb-bg-primary': theme.bgPrimary ?? '#0a0000',
    '--orb-bg-secondary': theme.bgSecondary ?? '#120000',
  };
}

/** Apply theme to document root (for HUD live preview). */
export function applyOrbThemeToDocument(theme: OrbTheme): void {
  const vars = themeToCssVars(theme);
  const root = document.documentElement;
  for (const [key, value] of Object.entries(vars)) {
    root.style.setProperty(key, value);
  }
}

/** Get the primary color for NeuralOrb hue shifting. */
export function getOrbPrimaryColor(themeName: OrbThemeName, customPrimary?: string): string {
  if (themeName === 'custom') return customPrimary ?? DEFAULT_CUSTOM_THEME.primary;
  return ORB_THEME_PRESETS[themeName].primary;
}

/** Theme schema for JSON serialization (community gallery, import/export). */
export const ORB_THEME_SCHEMA = {
  type: 'object',
  properties: {
    name: { type: 'string', enum: ['ultron-red', 'ultron-blue', 'ultron-green', 'custom'] },
    label: { type: 'string' },
    primary: { type: 'string', pattern: '^#[0-9a-f]{6}$' },
    secondary: { type: 'string', pattern: '^#[0-9a-f]{6}$' },
    accent: { type: 'string', pattern: '^#[0-9a-f]{6}$' },
    bgPrimary: { type: 'string', pattern: '^#[0-9a-f]{6}$' },
    bgSecondary: { type: 'string', pattern: '^#[0-9a-f]{6}$' },
  },
  required: ['name', 'label', 'primary', 'secondary', 'accent'],
  additionalProperties: false,
} as const;

/** Serialize theme for storage/sharing. */
export function serializeTheme(theme: OrbTheme): string {
  return JSON.stringify(theme, null, 2);
}

/** Deserialize and validate theme from JSON. */
export function deserializeTheme(json: string): OrbTheme | null {
  try {
    const parsed = JSON.parse(json);
    const errors = validateOrbTheme(parsed);
    if (errors.length > 0) {
      console.warn('[orbThemes] Invalid theme:', errors);
      return null;
    }
    return parsed as OrbTheme;
  } catch (e) {
    console.warn('[orbThemes] Failed to parse theme:', e);
    return null;
  }
}

/** Generate a shareable theme URL (for community gallery). */
export function getThemeShareUrl(theme: OrbTheme): string {
  const params = new URLSearchParams();
  params.set('theme', serializeTheme(theme));
  return `${window.location.origin}/ultron?${params.toString()}`;
}

/** Parse theme from URL query params. */
export function getThemeFromUrl(): OrbTheme | null {
  const params = new URLSearchParams(window.location.search);
  const themeParam = params.get('theme');
  if (themeParam) return deserializeTheme(themeParam);
  return null;
}