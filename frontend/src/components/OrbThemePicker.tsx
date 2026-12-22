import { useState, useCallback, useEffect } from 'react';
import { Palette, SlidersHorizontal, Save, Share2, Trash2, Plus, X } from 'lucide-react';
import { useAppStore } from '../lib/store';
import {
  OrbTheme,
  OrbThemeName,
  ORB_THEME_PRESETS,
  ORB_THEME_OPTIONS,
  DEFAULT_CUSTOM_THEME,
  getOrbTheme,
  validateOrbTheme,
  applyOrbThemeToDocument,
  serializeTheme,
  deserializeTheme,
  getThemeShareUrl,
} from '../lib/orbThemes';

interface OrbThemePickerProps {
  /** Called when theme changes (for external sync) */
  onThemeChange?: (theme: OrbTheme) => void;
  /** Compact mode for inline usage */
  compact?: boolean;
  /** Show save/share/delete actions */
  showActions?: boolean;
}

export function OrbThemePicker({
  onThemeChange,
  compact = false,
  showActions = true,
}: OrbThemePickerProps) {
  const settings = useAppStore((s) => s.settings);
  const updateSettings = useAppStore((s) => s.updateSettings);

  const [activeTheme, setActiveTheme] = useState<OrbThemeName>(settings.orbTheme);
  const [customTheme, setCustomTheme] = useState<OrbTheme>({
    ...DEFAULT_CUSTOM_THEME,
    primary: settings.orbCustomPrimary,
    secondary: settings.orbCustomSecondary,
    accent: settings.orbCustomAccent,
  });
  const [showCustomEditor, setShowCustomEditor] = useState(false);
  const [savedThemes, setSavedThemes] = useState<OrbTheme[]>(() => {
    try {
      const stored = localStorage.getItem('ultron-saved-orb-themes');
      return stored ? JSON.parse(stored) : [];
    } catch {
      return [];
    }
  });
  const [importDialog, setImportDialog] = useState(false);
  const [importError, setImportError] = useState('');

  // Sync with store on mount
  useEffect(() => {
    setActiveTheme(settings.orbTheme);
    if (settings.orbTheme === 'custom') {
      setCustomTheme({
        ...DEFAULT_CUSTOM_THEME,
        primary: settings.orbCustomPrimary,
        secondary: settings.orbCustomSecondary,
        accent: settings.orbCustomAccent,
      });
    }
  }, [settings.orbTheme, settings.orbCustomPrimary, settings.orbCustomSecondary, settings.orbCustomAccent]);

  // Apply theme to document for live preview
  useEffect(() => {
    const theme = activeTheme === 'custom' ? customTheme : getOrbTheme(activeTheme);
    applyOrbThemeToDocument(theme);
    onThemeChange?.(theme);
  }, [activeTheme, customTheme, onThemeChange]);

  const handlePresetSelect = useCallback((name: OrbThemeName) => {
    setActiveTheme(name);
    if (name !== 'custom') {
      const theme = ORB_THEME_PRESETS[name];
      updateSettings({
        orbTheme: name,
        orbCustomPrimary: theme.primary,
        orbCustomSecondary: theme.secondary,
        orbCustomAccent: theme.accent,
      });
      setShowCustomEditor(false);
    } else {
      setShowCustomEditor(true);
    }
  }, [updateSettings]);

  const handleCustomColorChange = useCallback((color: string, field: 'primary' | 'secondary' | 'accent') => {
    const next = { ...customTheme, [field]: color };
    setCustomTheme(next);
    // Live preview without saving
    applyOrbThemeToDocument(next);
    onThemeChange?.(next);
  }, [customTheme, onThemeChange]);

  const saveCustomTheme = useCallback(() => {
    const errors = validateOrbTheme(customTheme);
    if (errors.length > 0) {
      alert(errors.join('\n'));
      return;
    }
    updateSettings({
      orbTheme: 'custom',
      orbCustomPrimary: customTheme.primary,
      orbCustomSecondary: customTheme.secondary,
      orbCustomAccent: customTheme.accent,
    });
    setShowCustomEditor(false);
  }, [customTheme, updateSettings]);

  const saveAsPreset = useCallback(() => {
    const errors = validateOrbTheme(customTheme);
    if (errors.length > 0) {
      alert(errors.join('\n'));
      return;
    }
    const name = prompt('Name for this theme:', 'My Theme');
    if (!name) return;
    const theme: OrbTheme = { ...customTheme, name: 'custom', label: name };
    const next = [...savedThemes, theme];
    setSavedThemes(next);
    localStorage.setItem('ultron-saved-orb-themes', JSON.stringify(next));
  }, [customTheme, savedThemes]);

  const deleteSavedTheme = useCallback((index: number) => {
    const next = savedThemes.filter((_, i) => i !== index);
    setSavedThemes(next);
    localStorage.setItem('ultron-saved-orb-themes', JSON.stringify(next));
  }, [savedThemes]);

  const applySavedTheme = useCallback((theme: OrbTheme) => {
    setCustomTheme({ ...DEFAULT_CUSTOM_THEME, ...theme });
    setActiveTheme('custom');
    setShowCustomEditor(true);
    updateSettings({
      orbTheme: 'custom',
      orbCustomPrimary: theme.primary,
      orbCustomSecondary: theme.secondary,
      orbCustomAccent: theme.accent,
    });
  }, [updateSettings]);

  const exportTheme = useCallback(() => {
    const theme = activeTheme === 'custom' ? customTheme : getOrbTheme(activeTheme);
    const json = serializeTheme(theme);
    navigator.clipboard.writeText(json);
    alert('Theme JSON copied to clipboard!');
  }, [activeTheme, customTheme]);

  const shareTheme = useCallback(() => {
    const theme = activeTheme === 'custom' ? customTheme : getOrbTheme(activeTheme);
    const url = getThemeShareUrl(theme);
    navigator.clipboard.writeText(url);
    alert('Shareable link copied to clipboard!');
  }, [activeTheme, customTheme]);

  const handleImport = useCallback((json: string) => {
    const theme = deserializeTheme(json);
    if (!theme) {
      setImportError('Invalid theme format. Check the JSON structure.');
      return;
    }
    setCustomTheme({ ...DEFAULT_CUSTOM_THEME, ...theme });
    setActiveTheme('custom');
    setShowCustomEditor(true);
    updateSettings({
      orbTheme: 'custom',
      orbCustomPrimary: theme.primary,
      orbCustomSecondary: theme.secondary,
      orbCustomAccent: theme.accent,
    });
    setImportDialog(false);
    setImportError('');
  }, [updateSettings]);

  const renderColorPicker = (label: string, value: string, field: 'primary' | 'secondary' | 'accent') => (
    <div className="flex items-center gap-2" style={{ marginBottom: '0.5rem' }}>
      <label className="text-xs" style={{ color: 'var(--color-text-secondary)', minWidth: '70px' }}>
        {label}
      </label>
      <input
        type="color"
        value={value}
        onChange={(e) => handleCustomColorChange(e.target.value, field)}
        className="w-8 h-8 rounded border cursor-pointer"
        style={{
          background: 'var(--color-bg)',
          border: '1px solid var(--color-border)',
        }}
      />
      <input
        type="text"
        value={value}
        onChange={(e) => {
          if (e.target.value.startsWith('#') && e.target.value.length === 7) {
            handleCustomColorChange(e.target.value, field);
          }
        }}
        className="text-xs flex-1 px-2 py-1 rounded outline-none"
        style={{
          background: 'var(--color-bg)',
          border: '1px solid var(--color-border)',
          color: 'var(--color-text)',
        }}
        placeholder="#rrggbb"
      />
    </div>
  );

  if (compact) {
    return (
      <div className="flex items-center gap-1" style={{ flexWrap: 'wrap' }}>
        {ORB_THEME_OPTIONS.map((theme) => (
          <button
            key={theme.name}
            onClick={() => handlePresetSelect(theme.name)}
            className={`p-1.5 rounded transition-colors ${
              activeTheme === theme.name ? 'ring-2' : ''
            }`}
            style={{
              background: activeTheme === theme.name ? 'var(--color-accent)' : 'transparent',
              border: `2px solid ${theme.primary}`,
              borderRadius: '50%',
              width: '28px',
              height: '28px',
            }}
            aria-label={theme.label}
            aria-pressed={activeTheme === theme.name}
          >
            {theme.name === 'custom' && <Palette size={14} style={{ color: theme.primary }} />}
          </button>
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-4" style={{ maxWidth: '400px' }}>
      {/* Preset themes */}
      <div>
        <h4 className="text-sm font-medium mb-2" style={{ color: 'var(--color-text)' }}>
          Presets
        </h4>
        <div className="flex gap-2" style={{ flexWrap: 'wrap' }}>
          {ORB_THEME_OPTIONS.map((theme) => (
            <button
              key={theme.name}
              onClick={() => handlePresetSelect(theme.name)}
              className={`flex items-center gap-2 px-3 py-2 rounded-lg transition-all ${
                activeTheme === theme.name ? 'ring-2' : ''
              }`}
              style={{
                background: activeTheme === theme.name ? 'var(--color-accent-subtle)' : 'var(--color-bg)',
                border: `2px solid ${activeTheme === theme.name ? theme.primary : 'var(--color-border)'}`,
                color: 'var(--color-text)',
              }}
              aria-pressed={activeTheme === theme.name}
            >
              <span
                className="w-4 h-4 rounded-full"
                style={{ background: theme.primary }}
              />
              <span className="text-sm">{theme.label}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Custom theme editor */}
      {showCustomEditor && (
        <div className="p-3 rounded-lg border" style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg)' }}>
          <h4 className="text-sm font-medium mb-3 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <SlidersHorizontal size={14} /> Custom Theme
            <button
              onClick={() => setShowCustomEditor(false)}
              className="ml-auto text-xs text-muted hover:text-text"
              style={{ color: 'var(--color-text-tertiary)' }}
            >
              <X size={14} />
            </button>
          </h4>
          <div className="space-y-2">
            {renderColorPicker('Primary', customTheme.primary, 'primary')}
            {renderColorPicker('Secondary', customTheme.secondary, 'secondary')}
            {renderColorPicker('Accent', customTheme.accent, 'accent')}
          </div>
          <div className="flex gap-2 mt-3">
            <button
              onClick={saveCustomTheme}
              className="flex-1 px-3 py-1.5 rounded text-sm font-medium"
              style={{
                background: 'var(--color-accent)',
                color: 'white',
                border: 'none',
              }}
            >
              <Save size={12} className="inline mr-1" /> Apply
            </button>
            {showActions && (
              <button
                onClick={saveAsPreset}
                className="px-3 py-1.5 rounded text-sm"
                style={{
                  background: 'var(--color-bg-secondary)',
                  color: 'var(--color-text)',
                  border: '1px solid var(--color-border)',
                }}
              >
                <Plus size={12} className="inline mr-1" /> Save
              </button>
            )}
          </div>
        </div>
      )}

      {/* Saved custom themes */}
      {savedThemes.length > 0 && (
        <div>
          <h4 className="text-sm font-medium mb-2" style={{ color: 'var(--color-text)' }}>
            Saved Themes
          </h4>
          <div className="space-y-1">
            {savedThemes.map((theme, index) => (
              <button
                key={index}
                onClick={() => applySavedTheme(theme)}
                className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-left transition-colors"
                style={{
                  background: 'var(--color-bg)',
                  border: `1px solid ${theme.primary}`,
                  color: 'var(--color-text)',
                }}
              >
                <span className="w-4 h-4 rounded-full" style={{ background: theme.primary }} />
                <span className="text-sm flex-1">{theme.label}</span>
                <button
                  onClick={(e) => { e.stopPropagation(); deleteSavedTheme(index); }}
                  className="text-xs p-1 rounded hover:bg-red-500/20"
                  style={{ color: 'var(--color-text-tertiary)' }}
                >
                  <Trash2 size={12} />
                </button>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Actions */}
      {showActions && (
        <div className="flex gap-2 pt-2 border-t" style={{ borderColor: 'var(--color-border)' }}>
          <button
            onClick={() => setImportDialog(true)}
            className="flex-1 px-3 py-1.5 rounded text-sm"
            style={{
              background: 'var(--color-bg-secondary)',
              color: 'var(--color-text)',
              border: '1px solid var(--color-border)',
            }}
          >
            Import JSON
          </button>
          <button
            onClick={exportTheme}
            className="flex-1 px-3 py-1.5 rounded text-sm"
            style={{
              background: 'var(--color-bg-secondary)',
              color: 'var(--color-text)',
              border: '1px solid var(--color-border)',
            }}
          >
            <Share2 size={12} className="inline mr-1" /> Export
          </button>
          <button
            onClick={shareTheme}
            className="flex-1 px-3 py-1.5 rounded text-sm"
            style={{
              background: 'var(--color-bg-secondary)',
              color: 'var(--color-text)',
              border: '1px solid var(--color-border)',
            }}
          >
            Share Link
          </button>
        </div>
      )}

      {/* Import dialog */}
      {importDialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center" onClick={() => setImportDialog(false)}>
          <div className="absolute inset-0 bg-black/50" />
          <div className="relative p-4 rounded-xl w-full max-w-md" style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
            <h4 className="text-sm font-medium mb-3" style={{ color: 'var(--color-text)' }}>
              Import Theme JSON
            </h4>
            <textarea
              placeholder='Paste theme JSON here...'
              className="w-full h-32 px-3 py-2 rounded text-sm outline-none resize-none"
              style={{
                background: 'var(--color-bg)',
                border: '1px solid var(--color-border)',
                color: 'var(--color-text)',
              }}
              onChange={(e) => handleImport(e.target.value)}
            />
            {importError && (
              <p className="text-xs mt-2" style={{ color: 'var(--color-error)' }}>{importError}</p>
            )}
            <div className="flex gap-2 mt-3 justify-end">
              <button
                onClick={() => setImportDialog(false)}
                className="px-3 py-1.5 rounded text-sm"
                style={{
                  background: 'var(--color-bg-secondary)',
                  color: 'var(--color-text)',
                  border: '1px solid var(--color-border)',
                }}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}