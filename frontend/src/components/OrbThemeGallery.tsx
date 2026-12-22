import { useState, useEffect, useCallback } from 'react';
import { Download, Share2, Heart, ExternalLink, Palette, Search } from 'lucide-react';
import {
  OrbTheme,
  deserializeTheme,
  applyOrbThemeToDocument,
  getThemeShareUrl,
} from '../lib/orbThemes';
import { useAppStore } from '../lib/store';

/** Community theme entry (stored as static JSON files or fetched from API). */
export interface CommunityTheme extends OrbTheme {
  id: string;
  author: string;
  description: string;
  tags: string[];
  downloads: number;
  likes: number;
  createdAt: string; // ISO date
  previewUrl?: string; // Optional screenshot
}

/** Built-in community themes (can be replaced with GitHub-hosted JSON). */
const BUILTIN_COMMUNITY_THEMES: CommunityTheme[] = [
  {
    id: 'ultron-red',
    name: 'ultron-red',
    label: 'Ultron Red',
    primary: '#ff1a1a',
    secondary: '#cc0000',
    accent: '#ff6600',
    bgPrimary: '#0a0000',
    bgSecondary: '#120000',
    author: 'Ultron Team',
    description: 'The classic Ultron look — deep crimson core with amber energy.',
    tags: ['official', 'classic', 'red'],
    downloads: 10000,
    likes: 2500,
    createdAt: '2024-01-01T00:00:00Z',
  },
  {
    id: 'ultron-blue',
    name: 'ultron-blue',
    label: 'Ultron Blue',
    primary: '#0066ff',
    secondary: '#0044cc',
    accent: '#0099ff',
    bgPrimary: '#05051a',
    bgSecondary: '#0a0a25',
    author: 'Ultron Team',
    description: 'Cool blue variant — calm, focused, and precise.',
    tags: ['official', 'blue', 'calm'],
    downloads: 8500,
    likes: 1800,
    createdAt: '2024-01-15T00:00:00Z',
  },
  {
    id: 'ultron-green',
    name: 'ultron-green',
    label: 'Ultron Green',
    primary: '#00ff88',
    secondary: '#00cc66',
    accent: '#66ff33',
    bgPrimary: '#0a1a0d',
    bgSecondary: '#122515',
    author: 'Ultron Team',
    description: 'Vibrant green — growth, energy, and terminal aesthetics.',
    tags: ['official', 'green', 'matrix'],
    downloads: 7200,
    likes: 1500,
    createdAt: '2024-02-01T00:00:00Z',
  },
  {
    id: 'neon-purple',
    name: 'custom',
    label: 'Neon Purple',
    primary: '#bc13fe',
    secondary: '#8b00cc',
    accent: '#ff00ff',
    bgPrimary: '#1a0026',
    bgSecondary: '#2d003d',
    author: 'Community',
    description: 'Cyberpunk purple with magenta accents.',
    tags: ['community', 'purple', 'cyberpunk', 'neon'],
    downloads: 3400,
    likes: 890,
    createdAt: '2024-03-10T00:00:00Z',
  },
  {
    id: 'sunset-orange',
    name: 'custom',
    label: 'Sunset Orange',
    primary: '#ff6b00',
    secondary: '#cc4400',
    accent: '#ffaa00',
    bgPrimary: '#261300',
    bgSecondary: '#3d1e00',
    author: 'Community',
    description: 'Warm sunset gradient — cozy and energetic.',
    tags: ['community', 'orange', 'warm', 'sunset'],
    downloads: 2800,
    likes: 720,
    createdAt: '2024-03-20T00:00:00Z',
  },
  {
    id: 'ocean-teal',
    name: 'custom',
    label: 'Ocean Teal',
    primary: '#00d4aa',
    secondary: '#009977',
    accent: '#00ffff',
    bgPrimary: '#001a15',
    bgSecondary: '#002d26',
    author: 'Community',
    description: 'Deep ocean teal with cyan highlights.',
    tags: ['community', 'teal', 'ocean', 'cool'],
    downloads: 2100,
    likes: 580,
    createdAt: '2024-04-01T00:00:00Z',
  },
  {
    id: 'gold-amber',
    name: 'custom',
    label: 'Gold Amber',
    primary: '#ffaa00',
    secondary: '#cc8800',
    accent: '#ffcc00',
    bgPrimary: '#1a1000',
    bgSecondary: '#2d1e00',
    author: 'Community',
    description: 'Rich gold — premium and warm.',
    tags: ['community', 'gold', 'amber', 'premium'],
    downloads: 1900,
    likes: 520,
    createdAt: '2024-04-15T00:00:00Z',
  },
  {
    id: 'monochrome-white',
    name: 'custom',
    label: 'Monochrome White',
    primary: '#ffffff',
    secondary: '#cccccc',
    accent: '#999999',
    bgPrimary: '#0a0a0a',
    bgSecondary: '#121212',
    author: 'Community',
    description: 'Clean white — minimal, sharp, high contrast.',
    tags: ['community', 'white', 'minimal', 'monochrome'],
    downloads: 1500,
    likes: 410,
    createdAt: '2024-05-01T00:00:00Z',
  },
  {
    id: 'blood-moon',
    name: 'custom',
    label: 'Blood Moon',
    primary: '#8b0000',
    secondary: '#5c0000',
    accent: '#ff3300',
    bgPrimary: '#1a0000',
    bgSecondary: '#2d0000',
    author: 'Community',
    description: 'Dark crimson — ominous and powerful.',
    tags: ['community', 'dark', 'red', 'horror'],
    downloads: 1200,
    likes: 380,
    createdAt: '2024-05-15T00:00:00Z',
  },
];

interface OrbThemeGalleryProps {
  /** Callback when a theme is applied */
  onApplyTheme?: (theme: OrbTheme) => void;
  /** Show only official themes */
  officialOnly?: boolean;
  /** Compact grid mode */
  compact?: boolean;
}

export function OrbThemeGallery({
  onApplyTheme,
  officialOnly = false,
  compact = false,
}: OrbThemeGalleryProps) {
  const settings = useAppStore((s) => s.settings);
  const updateSettings = useAppStore((s) => s.updateSettings);

  const [themes, setThemes] = useState<CommunityTheme[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedTag, setSelectedTag] = useState<string | null>(null);
  const [likedThemes, setLikedThemes] = useState<Set<string>>(() => {
    try {
      const stored = localStorage.getItem('ultron-liked-themes');
      return stored ? new Set(JSON.parse(stored)) : new Set();
    } catch {
      return new Set();
    }
  });

  // Load themes on mount
  useEffect(() => {
    const loadThemes = async () => {
      setLoading(true);
      try {
        // Try to fetch from GitHub Pages (community themes repo)
        const response = await fetch(
          'https://raw.githubusercontent.com/harishmallipeddi06/ultron-themes/main/themes.json',
          { cache: 'no-cache' }
        );
        if (response.ok) {
          const data = await response.json();
          setThemes(data);
        } else {
          throw new Error('Failed to fetch');
        }
      } catch {
        // Fallback to built-in themes
        setThemes(BUILTIN_COMMUNITY_THEMES);
      } finally {
        setLoading(false);
      }
    };
    loadThemes();
  }, []);

  // Filter themes
  const filteredThemes = themes.filter((theme) => {
    if (officialOnly && !theme.tags.includes('official')) return false;
    if (searchQuery) {
      const q = searchQuery.toLowerCase();
      if (
        !theme.label.toLowerCase().includes(q) &&
        !theme.author.toLowerCase().includes(q) &&
        !theme.description.toLowerCase().includes(q) &&
        !theme.tags.some((t) => t.toLowerCase().includes(q))
      ) {
        return false;
      }
    }
    if (selectedTag && !theme.tags.includes(selectedTag)) return false;
    return true;
  });

  // Get all unique tags
  const allTags = Array.from(
    new Set(themes.flatMap((t) => t.tags))
  ).sort();

  const handleApply = useCallback((theme: CommunityTheme) => {
    const orbTheme: OrbTheme = {
      name: theme.name,
      label: theme.label,
      primary: theme.primary,
      secondary: theme.secondary,
      accent: theme.accent,
      bgPrimary: theme.bgPrimary,
      bgSecondary: theme.bgSecondary,
    };
    applyOrbThemeToDocument(orbTheme);
    updateSettings({
      orbTheme: theme.name === 'custom' ? 'custom' : theme.name as any,
      orbCustomPrimary: theme.primary,
      orbCustomSecondary: theme.secondary,
      orbCustomAccent: theme.accent,
    });
    onApplyTheme?.(orbTheme);
  }, [updateSettings, onApplyTheme]);

  const handleLike = useCallback((themeId: string) => {
    const next = new Set(likedThemes);
    if (next.has(themeId)) {
      next.delete(themeId);
    } else {
      next.add(themeId);
    }
    setLikedThemes(next);
    localStorage.setItem('ultron-liked-themes', JSON.stringify([...next]));
  }, [likedThemes]);

  const handleDownload = useCallback((theme: CommunityTheme) => {
    const orbTheme: OrbTheme = {
      name: theme.name,
      label: theme.label,
      primary: theme.primary,
      secondary: theme.secondary,
      accent: theme.accent,
      bgPrimary: theme.bgPrimary,
      bgSecondary: theme.bgSecondary,
    };
    const json = JSON.stringify(orbTheme, null, 2);
    const blob = new Blob([json], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `ultron-theme-${theme.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }, []);

  const handleShare = useCallback((theme: CommunityTheme) => {
    const orbTheme: OrbTheme = {
      name: theme.name,
      label: theme.label,
      primary: theme.primary,
      secondary: theme.secondary,
      accent: theme.accent,
      bgPrimary: theme.bgPrimary,
      bgSecondary: theme.bgSecondary,
    };
    const shareUrl = getThemeShareUrl(orbTheme);
    navigator.clipboard.writeText(shareUrl);
    alert('Share link copied to clipboard!');
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-8" style={{ color: 'var(--color-text-secondary)' }}>
        <div className="animate-spin rounded-full h-6 w-6 border-2 border-current border-t-transparent" />
        <span className="ml-2 text-sm">Loading themes…</span>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Search and filter */}
      <div className="flex gap-2" style={{ flexWrap: 'wrap' }}>
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-xs" style={{ color: 'var(--color-text-tertiary)' }} />
          <input
            type="text"
            placeholder="Search themes…"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-8 pr-3 py-1.5 rounded-lg text-sm outline-none"
            style={{
              background: 'var(--color-bg)',
              border: '1px solid var(--color-border)',
              color: 'var(--color-text)',
            }}
          />
        </div>
        <div className="flex gap-1" style={{ flexWrap: 'wrap' }}>
          <button
            onClick={() => setSelectedTag(null)}
            className={`px-2 py-1 rounded text-xs transition-colors ${!selectedTag ? 'bg-accent text-white' : ''}`}
            style={{
              background: !selectedTag ? 'var(--color-accent)' : 'var(--color-bg-secondary)',
              color: !selectedTag ? 'white' : 'var(--color-text)',
              border: '1px solid var(--color-border)',
            }}
          >
            All
          </button>
          {allTags.map((tag) => (
            <button
              key={tag}
              onClick={() => setSelectedTag(tag)}
              className={`px-2 py-1 rounded text-xs transition-colors ${selectedTag === tag ? 'bg-accent text-white' : ''}`}
              style={{
                background: selectedTag === tag ? 'var(--color-accent)' : 'var(--color-bg-secondary)',
                color: selectedTag === tag ? 'white' : 'var(--color-text)',
                border: '1px solid var(--color-border)',
              }}
            >
              {tag}
            </button>
          ))}
        </div>
      </div>

      {/* Theme grid */}
      <div
        className="grid gap-3"
        style={{
          gridTemplateColumns: compact
            ? 'repeat(auto-fill, minmax(140px, 1fr))'
            : 'repeat(auto-fill, minmax(200px, 1fr))',
        }}
      >
        {filteredThemes.map((theme) => (
          <ThemeCard
            key={theme.id}
            theme={theme}
            isActive={
              (settings.orbTheme === theme.name && settings.orbTheme !== 'custom') ||
              (settings.orbTheme === 'custom' &&
                settings.orbCustomPrimary === theme.primary &&
                settings.orbCustomSecondary === theme.secondary)
            }
            isLiked={likedThemes.has(theme.id)}
            onApply={handleApply}
            onLike={handleLike}
            onDownload={handleDownload}
            onShare={handleShare}
            compact={compact}
          />
        ))}
      </div>

      {filteredThemes.length === 0 && (
        <div className="text-center py-8" style={{ color: 'var(--color-text-tertiary)' }}>
          <Palette size={32} className="mx-auto mb-2" style={{ opacity: 0.5 }} />
          <p>No themes match your search.</p>
        </div>
      )}

      {/* Attribution */}
      <p className="text-xs text-center" style={{ color: 'var(--color-text-tertiary)' }}>
        Themes hosted on{' '}
        <a
          href="https://github.com/harishmallipeddi06/ultron-themes"
          target="_blank"
          rel="noopener noreferrer"
          style={{ color: 'var(--color-accent)' }}
        >
          GitHub
        </a>{' '}
        — Submit your theme via PR!
      </p>
    </div>
  );
}

interface ThemeCardProps {
  theme: CommunityTheme;
  isActive: boolean;
  isLiked: boolean;
  onApply: (theme: CommunityTheme) => void;
  onLike: (id: string) => void;
  onDownload: (theme: CommunityTheme) => void;
  onShare: (theme: CommunityTheme) => void;
  compact: boolean;
}

function ThemeCard({
  theme,
  isActive,
  isLiked,
  onApply,
  onLike,
  onDownload,
  onShare,
  compact,
}: ThemeCardProps) {
  const gradient = `linear-gradient(135deg, ${theme.primary} 0%, ${theme.secondary} 50%, ${theme.accent} 100%)`;

  return (
    <button
      onClick={() => onApply(theme)}
      className={`relative p-3 rounded-xl transition-all overflow-hidden ${
        isActive ? 'ring-2' : ''
      }`}
      style={{
        background: 'var(--color-surface)',
        border: `2px solid ${isActive ? theme.primary : 'var(--color-border)'}`,
        cursor: 'pointer',
      }}
    >
      {/* Preview orb */}
      <div
        className="mx-auto mb-3 rounded-full"
        style={{
          width: compact ? '60px' : '80px',
          height: compact ? '60px' : '80px',
          background: gradient,
          boxShadow: `0 0 20px ${theme.primary}80, inset 0 -10px 20px rgba(0,0,0,0.3)`,
        }}
      />

      {!compact && (
        <>
          <div className="text-center mb-2">
            <h4 className="text-sm font-medium truncate" style={{ color: 'var(--color-text)' }}>
              {theme.label}
            </h4>
            <p className="text-xs truncate" style={{ color: 'var(--color-text-tertiary)' }}>
              by {theme.author}
            </p>
          </div>

          <div className="flex flex-wrap gap-1 justify-center mb-2">
            {theme.tags.slice(0, 3).map((tag) => (
              <span
                key={tag}
                className="px-1.5 py-0.5 rounded text-[10px]"
                style={{
                  background: 'var(--color-bg)',
                  color: 'var(--color-text-secondary)',
                  border: '1px solid var(--color-border)',
                }}
              >
                {tag}
              </span>
            ))}
          </div>

          <div className="flex items-center justify-between text-[10px]" style={{ color: 'var(--color-text-tertiary)' }}>
            <span>
              <Heart className="inline" size={10} style={{ verticalAlign: 'middle' }} />
              {theme.likes.toLocaleString()}
            </span>
            <span>
              <Download className="inline" size={10} style={{ verticalAlign: 'middle' }} />
              {theme.downloads.toLocaleString()}
            </span>
          </div>
        </>
      )}

      {/* Actions */}
      <div className="flex items-center justify-center gap-1 opacity-0 transition-opacity" style={{ opacity: compact ? 1 : 0 }}>
        <button
          onClick={(e) => { e.stopPropagation(); onLike(theme.id); }}
          className="p-1.5 rounded hover:bg-white/10"
          style={{ color: isLiked ? 'var(--color-error)' : 'var(--color-text-secondary)' }}
        >
          <Heart size={14} className={isLiked ? 'fill-current' : ''} />
        </button>
        <button
          onClick={(e) => { e.stopPropagation(); onDownload(theme); }}
          className="p-1.5 rounded hover:bg-white/10"
          style={{ color: 'var(--color-text-secondary)' }}
        >
          <Download size={14} />
        </button>
        <button
          onClick={(e) => { e.stopPropagation(); onShare(theme); }}
          className="p-1.5 rounded hover:bg-white/10"
          style={{ color: 'var(--color-text-secondary)' }}
        >
          <Share2 size={14} />
        </button>
      </div>

      {/* Active indicator */}
      {isActive && (
        <div className="absolute top-2 right-2" style={{ color: theme.primary }}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
            <polyline points="20 6 9 17 4 12" />
          </svg>
        </div>
      )}
    </button>
  );
}