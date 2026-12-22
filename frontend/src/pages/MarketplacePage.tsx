import { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Palette,
  Code,
  Archive,
  CloudDownload,
  CloudUpload,
  Trash,
  Check,
  AlertCircle,
  Loader2,
  Settings,
  Zap,
  Activity,
  Heart,
  Star,
  Info,
  Shield,
  Search,
  Filter,
  Package,
  RefreshCw,
  Trash2,
  Eye,
  ExternalLink,
  AlertTriangle,
  BadgeCheck,
  BadgeX,
} from 'lucide-react';
import { useAppStore } from '../lib/store';
import {
  browseSkills,
  getFeaturedSkills,
  getSkillsByCategory,
  SkillListing,
  installSkill,
  uninstallSkill,
  importSkillPackage,
  verifySkillPackage,
  exportSkillPackage,
  getInstalledSkills,
  checkDependencies,
  SkillCategory,
} from '../lib/skills/registry';
import { authHeaders } from '../lib/api';

interface SkillFilterOptions {
  query: string;
  category: string | 'all';
  minConfidence: number;
  minFrequency: number;
  trustTier: SkillListing['trustTier'] | 'all';
  sortBy: SkillSearchOptions['sortBy'];
  sortDesc: boolean;
}

interface SkillSearchOptions {
  query?: string;
  category?: SkillCategory;
  minConfidence?: number;
  minFrequency?: number;
  sortBy?: 'confidence' | 'frequency' | 'installCount' | 'name';
  sortDesc?: boolean;
  page?: number;
  limit?: number;
  trustTier?: SkillListing['trustTier'];
}

export function MarketplacePage() {
  const updateSettings = useAppStore((s) => s.updateSettings);
  const settings = useAppStore((s) => s.settings);

  // State for filtering
  const [query, setQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<'all' | SkillCategory>('all');
  const [minConfidence, setMinConfidence] = useState(0);
  const [minFrequency, setMinFrequency] = useState(0);
  const [selectedTrustTier, setSelectedTrustTier] = useState<'all' | SkillListing['trustTier']>('all');
  const [sortBy, setSortBy] = useState<SkillSearchOptions['sortBy']>('confidence');
  const [sortDesc, setSortDesc] = useState(true);
  const [page, setPage] = useState(1);
  const [isImporting, setIsImporting] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [showImportDialog, setShowImportDialog] = useState(false);
  const [showSkillDetail, setShowSkillDetail] = useState<SkillListing | null>(null);
  const [installingSkills, setInstallingSkills] = useState<Set<string>>(new Set());
  const [verifyingFile, setVerifyingFile] = useState<File | null>(null);
  const [verificationResult, setVerificationResult] = useState<{
    valid: boolean;
    trustTier: string;
    verified: boolean;
    signatureValid: boolean;
    warnings: string[];
  } | null>(null);

  // Fetch skills based on filters
  const skillsData = useCallback(async () => {
    const { skills, pagination } = await browseSkills({
      query,
      category: selectedCategory === 'all' ? undefined : selectedCategory,
      minConfidence,
      minFrequency,
      sortBy,
      sortDesc,
      page,
      limit: 20,
      trustTier: selectedTrustTier === 'all' ? undefined : selectedTrustTier,
    });
    return { skills, pagination };
  }, [query, selectedCategory, minConfidence, minFrequency, sortBy, sortDesc, page, selectedTrustTier]);

  // Load skills data
  const [skillsList, setSkillsList] = useState<SkillListing[]>([]);
  const [pagination, setPagination] = useState<{ page: number; total: number; hasMore: boolean }>({ page: 1, total: 0, hasMore: false });
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    skillsData().then(({ skills, pagination: p }) => {
      if (mounted) {
        setSkillsList(skills);
        setPagination({ page, total: p.total, hasMore: p.hasMore });
        setLoading(false);
      }
    }).catch(() => {
      if (mounted) setLoading(false);
    });
    return () => { mounted = false; };
  }, [skillsData]);

  // Category options
  const categoryOptions: { value: 'all' | SkillCategory; label: string }[] = [
    { value: 'all', label: 'All Categories' },
    { value: 'productivity', label: 'Productivity' },
    { value: 'automation', label: 'Automation' },
    { value: 'development', label: 'Development' },
    { value: 'analysis', label: 'Analysis' },
    { value: 'creative', label: 'Creative' },
    { value: 'system', label: 'System' },
    { value: 'custom', label: 'Custom' },
  ];

  const trustTierOptions = [
    { value: 'all' as const, label: 'All Trust Levels', icon: Shield },
    { value: 'bundled' as const, label: 'Bundled (Official)', icon: BadgeCheck },
    { value: 'indexed' as const, label: 'Indexed (Verified)', icon: Shield },
    { value: 'workspace' as const, label: 'Workspace (Local)', icon: Package },
    { value: 'unreviewed' as const, label: 'Unreviewed', icon: AlertTriangle },
  ];

  // Handle import file selection
  const handleImport = async (file: File) => {
    setIsImporting(true);
    try {
      const result = await importSkillPackage(file, { autoApprove: false });
      if (result.success) {
        // Refresh skills list
        await skillsData();
        setShowImportDialog(false);
        setImportFile(null);
      } else {
        alert(`Installation Failed: ${result.error || 'Unknown error'}`);
      }
    } catch (error: any) {
      alert(`Installation Failed: ${error.message || 'Unknown error'}`);
    } finally {
      setIsImporting(false);
      setImportFile(null);
    }
  };

  // Handle file verification
  const handleVerify = async (file: File) => {
    setVerifyingFile(file);
    setVerificationResult(null);
    try {
      const result = await verifySkillPackage(file);
      setVerificationResult(result);
    } catch (error: any) {
      setVerificationResult({
        valid: false,
        trustTier: 'unreviewed',
        verified: false,
        signatureValid: false,
        warnings: [error.message || 'Verification failed'],
      });
    }
  };

  // Handle install from marketplace
  const handleInstall = async (skillName: string) => {
    setInstallingSkills(prev => new Set(prev).add(skillName));
    try {
      const result = await installSkill(skillName);
      if (result.success) {
        await skillsData();
        alert(`Skill "${skillName}" installed successfully!`);
      } else {
        alert(`Installation Failed: ${result.error || 'Unknown error'}`);
        if (result.warnings?.length) {
          console.warn('Install warnings:', result.warnings);
        }
      }
    } catch (error: any) {
      alert(`Installation Failed: ${error.message || 'Unknown error'}`);
    } finally {
      setInstallingSkills(prev => {
        const next = new Set(prev);
        next.delete(skillName);
        return next;
      });
    }
  };

  // Handle uninstall
  const handleUninstall = async (skillName: string) => {
    if (!confirm(`Uninstall skill "${skillName}"?`)) return;
    try {
      await uninstallSkill(skillName);
      await skillsData();
      alert(`Skill "${skillName}" uninstalled.`);
    } catch (error: any) {
      alert(`Uninstall Failed: ${error.message || 'Unknown error'}`);
    }
  };

  // Handle file drop
  const onDrop = useCallback((acceptedFiles: File[]) => {
    if (acceptedFiles.length > 0) {
      setImportFile(acceptedFiles[0]);
      handleVerify(acceptedFiles[0]);
    }
  }, []);

  // Handle file change
  const onChange = useCallback((file: File | null) => {
    if (file) {
      setImportFile(file);
      handleVerify(file);
    }
  }, []);

  // Open skill detail modal
  const openSkillDetail = (listing: SkillListing) => {
    setShowSkillDetail(listing);
  };

  // Pagination handlers
  const handlePageChange = (newPage: number) => {
    setPage(newPage);
  };

  // Trust tier badge component
  const TrustTierBadge = ({ tier, verified }: { tier: SkillListing['trustTier']; verified: boolean }) => {
    const tierInfo = trustTierOptions.find(t => t.value === tier) || trustTierOptions[0];
    const Icon = tierInfo.icon;
    return (
      <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium ${
        tier === 'bundled' ? 'bg-green-500/20 text-green-400' :
        tier === 'indexed' ? 'bg-blue-500/20 text-blue-400' :
        tier === 'workspace' ? 'bg-purple-500/20 text-purple-400' :
        'bg-yellow-500/20 text-yellow-400'
      }`}>
        <Icon size={10} />
        {verified && <BadgeCheck size={10} className="text-green-400" />}
        {!verified && tier !== 'unreviewed' && <BadgeX size={10} className="text-yellow-400" />}
        {tierInfo.label}
      </span>
    );
  };

  // Skill card component
  const SkillCard = ({ listing }: { listing: SkillListing }) => {
    const isInstalling = installingSkills.has(listing.name);

    return (
      <div key={listing.id} className="p-4 border rounded-lg hover:border-primary transition-colors group">
        <div className="flex items-start gap-3">
          <div className="flex-shrink-0">
            <div className="h-12 w-12 rounded-md flex items-center justify-center" style={{ background: 'var(--color-bg-tertiary)' }}>
              <Info size={24} style={{ color: 'var(--color-accent)' }} />
            </div>
          </div>
          <div className="flex-1 min-w-0">
            <div className="flex items-start justify-between gap-2">
              <h3 className="font-medium line-clamp-2">{listing.name}</h3>
              <TrustTierBadge tier={listing.trustTier} verified={listing.verified} />
            </div>
            <p className="text-sm mt-1 line-clamp-3" style={{ color: 'var(--color-text-secondary)' }}>{listing.description}</p>
            <div className="flex flex-wrap gap-1 mt-2">
              {listing.triggerPhrases.slice(0, 3).map((phrase) => (
                <span key={phrase} className="px-1.5 py-0.5 text-[10px] rounded" style={{ background: 'var(--color-bg-tertiary)', color: 'var(--color-text-tertiary)' }}>
                  "{phrase}"
                </span>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-3 pt-3 border-t" style={{ borderColor: 'var(--color-border-subtle)' }}>
          <div className="flex items-center justify-between gap-2 text-xs" style={{ color: 'var(--color-text-tertiary)' }}>
            <span className="flex items-center gap-1">
              <Package size={10} /> v{listing.version}
            </span>
            <span className="flex items-center gap-1">
              <Star size={10} /> {listing.installCount} installs
            </span>
            <span className="flex items-center gap-1">
              <Activity size={10} /> {Math.round(listing.confidence * 100)}%
            </span>
          </div>

          {/* Dependencies warning */}
          {listing.dependencies.length > 0 && (
            <div className="mt-2 flex items-center gap-1 text-xs" style={{ color: 'var(--color-warning)' }}>
              <AlertTriangle size={10} />
              <span>Dependencies: {listing.dependencies.join(', ')}</span>
            </div>
          )}

          {/* Install/Uninstall button */}
          <div className="mt-3 flex gap-2">
            <button
              className={`flex-1 btn btn-sm ${installingSkills.has(listing.name) ? 'btn-ghost' : 'btn-primary'}`}
              onClick={() => openSkillDetail(listing)}
              disabled={isInstalling}
              style={{
                background: 'var(--color-accent)',
                color: 'white',
                borderColor: 'var(--color-accent)',
              }}
            >
              {isInstalling ? (
                <>
                  <Loader2 size={14} className="animate-spin mr-1" />
                  Installing...
                </>
              ) : listing.installCount > 0 ? (
                <>
                  <Check size={14} className="mr-1" />
                  Installed
                </>
              ) : (
                <>
                  <CloudDownload size={14} className="mr-1" />
                  Install
                </>
              )}
            </button>
            {listing.installCount > 0 && (
              <button
                className="btn btn-sm btn-ghost"
                onClick={() => handleUninstall(listing.name)}
                disabled={isInstalling}
                style={{ color: 'var(--color-error)', borderColor: 'var(--color-error)' }}
              >
                <Trash2 size={14} />
              </button>
            )}
          </div>
        </div>
      </div>
    );
  };

  // Skill Detail Modal
  const SkillDetailModal = () => {
    if (!showSkillDetail) return null;
    const skill = showSkillDetail;

    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.7)' }}>
        <div className="w-full max-w-2xl max-h-[80vh] overflow-y-auto rounded-2xl" style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
          {/* Header */}
          <div className="p-4 border-b flex items-start justify-between" style={{ borderColor: 'var(--color-border)' }}>
            <div className="flex items-center gap-3">
              <div className="h-14 w-14 rounded-lg flex items-center justify-center" style={{ background: 'var(--color-accent-subtle)' }}>
                <Info size={28} style={{ color: 'var(--color-accent)' }} />
              </div>
              <div>
                <h2 className="text-xl font-bold">{skill.name}</h2>
                <div className="flex items-center gap-2 mt-1">
                  <TrustTierBadge tier={skill.trustTier} verified={skill.verified} />
                  <span className="text-sm px-2 py-0.5 rounded" style={{ background: 'var(--color-bg-tertiary)', color: 'var(--color-text-secondary)' }}>
                    v{skill.version}
                  </span>
                  <span className="text-sm px-2 py-0.5 rounded" style={{ background: 'var(--color-bg-tertiary)', color: 'var(--color-text-secondary)' }}>
                    {skill.category}
                  </span>
                </div>
              </div>
            </div>
            <button
              onClick={() => setShowSkillDetail(null)}
              className="p-2 rounded-lg hover:bg-white/5 transition-colors"
              style={{ color: 'var(--color-text-secondary)' }}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>

          {/* Content */}
          <div className="p-4 space-y-4">
            <div>
              <h3 className="font-medium mb-2">Description</h3>
              <p style={{ color: 'var(--color-text-secondary)' }}>{skill.description}</p>
            </div>

            {skill.author && (
              <div>
                <h3 className="font-medium mb-2">Author</h3>
                <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>{skill.author}</p>
              </div>
            )}

            {skill.triggerPhrases.length > 0 && (
              <div>
                <h3 className="font-medium mb-2">Trigger Phrases</h3>
                <div className="flex flex-wrap gap-1">
                  {skill.triggerPhrases.map((phrase) => (
                    <span key={phrase} className="px-2 py-1 text-sm rounded" style={{ background: 'var(--color-bg-tertiary)', color: 'var(--color-text)' }}>
                      "{phrase}"
                    </span>
                  ))}
                </div>
              </div>
            )}

            {skill.dependencies.length > 0 && (
              <div>
                <h3 className="font-medium mb-2 flex items-center gap-1" style={{ color: 'var(--color-warning)' }}>
                  <AlertTriangle size={16} /> Dependencies
                </h3>
                <div className="flex flex-wrap gap-1">
                  {skill.dependencies.map((dep) => (
                    <span key={dep} className="px-2 py-1 text-sm rounded" style={{ background: 'rgba(234,88,12,0.1)', color: 'var(--color-warning)', border: '1px solid var(--color-warning)' }}>
                      {dep}
                    </span>
                  ))}
                </div>
                <button
                  className="mt-2 btn btn-sm btn-ghost"
                  onClick={() => handleInstall(skill.name)}
                  disabled={installingSkills.has(skill.name)}
                >
                  Install Dependencies First
                </button>
              </div>
            )}

            <div className="grid grid-cols-3 gap-4 pt-4 border-t" style={{ borderColor: 'var(--color-border-subtle)' }}>
              <div className="text-center">
                <div className="text-2xl font-bold" style={{ color: 'var(--color-accent)' }}>{Math.round(skill.confidence * 100)}%</div>
                <div className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>Confidence</div>
              </div>
              <div className="text-center">
                <div className="text-2xl font-bold" style={{ color: 'var(--color-accent)' }}>{skill.frequency}</div>
                <div className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>Frequency</div>
              </div>
              <div className="text-center">
                <div className="text-2xl font-bold" style={{ color: 'var(--color-accent)' }}>{skill.installCount}</div>
                <div className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>Installs</div>
              </div>
            </div>

            <div className="flex gap-2 pt-4">
              <button
                className="flex-1 btn btn-primary"
                onClick={() => handleInstall(skill.name)}
                disabled={installingSkills.has(skill.name)}
              >
                {installingSkills.has(skill.name) ? (
                  <>
                    <Loader2 size={16} className="animate-spin mr-2" />
                    Installing...
                  </>
                ) : skill.installCount > 0 ? (
                  <>
                    <Check size={16} className="mr-2" />
                    Already Installed
                  </>
                ) : (
                  <>
                    <CloudDownload size={16} className="mr-2" />
                    Install Skill
                  </>
                )}
              </button>
              {skill.installCount > 0 && (
                <button
                  className="btn btn-ghost"
                  onClick={() => handleUninstall(skill.name)}
                  disabled={installingSkills.has(skill.name)}
                  style={{ color: 'var(--color-error)', borderColor: 'var(--color-error)' }}
                >
                  <Trash2 size={16} className="mr-2" />
                  Uninstall
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    );
  };

  // Import Section
  const ImportSection = () => (
    <div className="card rounded-xl p-6" style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-xl font-bold">Import Skill Package</h2>
        {verificationResult && (
          <TrustTierBadge tier={verificationResult.trustTier as any} verified={verificationResult.verified} />
        )}
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); e.currentTarget.style.borderColor = 'var(--color-accent)'; }}
        onDragLeave={(e) => { e.currentTarget.style.borderColor = '#330808'; }}
        onDrop={(e) => { e.preventDefault(); e.currentTarget.style.borderColor = '#330808'; onDrop(Array.from(e.dataTransfer.files)); }}
        className="relative cursor-pointer transition-colors"
        style={{
          border: '2px dashed #330808',
          borderRadius: '12px',
          padding: '32px',
          textAlign: 'center',
          marginBottom: '16px',
        }}
      >
        <input
          type="file"
          accept=".json,.zip"
          onChange={(e) => { if (e.target.files?.[0]) onChange(e.target.files[0]); }}
          className="absolute inset-0 opacity-0 cursor-pointer"
        />
        {verificationResult && !verificationResult.valid && (
          <div className="mb-4 p-3 rounded text-sm" style={{ background: 'rgba(220,38,38,0.1)', border: '1px solid var(--color-error)', color: 'var(--color-error)' }}>
            <div className="flex items-center gap-2 mb-2">
              <AlertTriangle size={16} />
              <span className="font-medium">Package Verification Failed</span>
            </div>
            <ul className="list-disc list-inside space-y-1">
              {verificationResult.warnings.map((w, i) => <li key={i}>{w}</li>)}
            </ul>
          </div>
        )}
        {verificationResult && verificationResult.valid && (
          <div className="mb-4 p-3 rounded text-sm" style={{ background: 'rgba(34,197,94,0.1)', border: '1px solid var(--color-success)', color: 'var(--color-success)' }}>
            <div className="flex items-center gap-2">
              <BadgeCheck size={16} />
              <span className="font-medium">Package Verified Successfully</span>
            </div>
            {verificationResult.signatureValid && (
              <span className="ml-2 text-xs" style={{ color: 'var(--color-success)' }}>
                ✓ Cosign signature valid
              </span>
            )}
          </div>
        )}
        {importFile && !verificationResult && (
          <div className="mb-4 p-3 rounded text-sm" style={{ background: 'var(--color-bg-tertiary)', color: 'var(--color-text)' }}>
            <p>File selected: {importFile.name}</p>
            <button onClick={() => setImportFile(null)} className="text-sm underline mt-1">Change file</button>
          </div>
        )}
        {!importFile && !verificationResult && (
          <>
            <Loader2 size={24} className="mx-auto mb-2 opacity-50" />
            <p>Drag & drop a skill package here</p>
            <p className="text-xs text-muted mt-2">Supported formats: .json (skill package)</p>
          </>
        )}
      </div>

      {verificationResult && importFile && (
        <div className="flex gap-2">
          <button
            className="btn btn-primary"
            onClick={() => handleImport(importFile!)}
            disabled={isImporting || !verificationResult.valid}
          >
            {isImporting ? (
              <>
                <Loader2 size={16} className="animate-spin mr-2" />
                Importing...
              </>
            ) : (
              <>
                <CloudDownload size={16} className="mr-2" />
                Import & Install
              </>
            )}
          </button>
          <button
            className="btn btn-ghost"
            onClick={() => setImportFile(null)}
          >
            Cancel
          </button>
        </div>
      )}

      <p className="text-muted text-sm mt-4">
        Skill packages follow the ULTRON skill format with name, version, description, tools, and run function.
        Packages signed with cosign/sigstore will be automatically verified.
      </p>
    </div>
  );

  // Empty state
  const EmptyState = () => (
    <div className="flex flex-col items-center justify-center h-64 text-center" style={{ color: 'var(--color-text-tertiary)' }}>
      <Package size={48} className="mb-4 opacity-50" />
      <h3 className="text-lg font-medium mb-2" style={{ color: 'var(--color-text)' }}>No Skills Found</h3>
      <p>No skills match your current filters. Try adjusting the search criteria.</p>
      <button
        className="btn btn-primary mt-4"
        onClick={() => setShowImportDialog(true)}
      >
        <CloudUpload size={16} className="mr-2" />
        Import Skill Package
      </button>
    </div>
  );

  // No results state
  const NoResults = () => (
    <div className="flex flex-col items-center justify-center py-8 text-center" style={{ color: 'var(--color-text-tertiary)' }}>
      <Search size={48} className="mb-4 opacity-50" />
      <h3 className="text-lg font-medium mb-2" style={{ color: 'var(--color-text)' }}>No Matching Skills</h3>
      <p>No skills match your current search and filter criteria.</p>
    </div>
  );

  return (
    <div className="p-6">
      {/* Header */}
      <header className="mb-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold mb-2">Plugin Marketplace</h1>
            <p className="text-muted">Browse, verify, and install ULTRON skills as signed packages</p>
          </div>
          <button
            className="btn btn-primary"
            onClick={() => setShowImportDialog(true)}
          >
            <CloudUpload size={16} className="mr-2" />
            Import Package
          </button>
        </div>
      </header>

      {/* Filters */}
      <div className="card rounded-xl p-4 mb-6" style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
        <form className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <div className="sm:col-span-2 lg:col-span-3">
            <label className="block text-sm font-medium mb-1">Search:</label>
            <div className="relative">
              <Search size={18} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--color-text-tertiary)' }} />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search skills by name, description, or trigger..."
                className="input input-bordered w-full pl-10"
                style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border)', color: 'var(--color-text)' }}
              />
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Category:</label>
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value as 'all' | SkillCategory)}
              className="select select-bordered w-full"
              style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border)', color: 'var(--color-text)' }}
            >
              {categoryOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Trust Level:</label>
            <select
              value={selectedTrustTier}
              onChange={(e) => setSelectedTrustTier(e.target.value as 'all' | SkillListing['trustTier'])}
              className="select select-bordered w-full"
              style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border)', color: 'var(--color-text)' }}
            >
              {trustTierOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Min Confidence: {minConfidence.toFixed(1)}</label>
            <input
              type="range"
              min="0" max="1" step="0.1" value={minConfidence}
              onChange={(e) => setMinConfidence(parseFloat(e.target.value))}
              className="range range-primary w-full"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Sort By:</label>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as SkillSearchOptions['sortBy'])}
              className="select select-bordered w-full"
              style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border)', color: 'var(--color-text)' }}
            >
              <option value="confidence">Confidence</option>
              <option value="installCount">Installs</option>
              <option value="frequency">Frequency</option>
              <option value="name">Name</option>
            </select>
          </div>
          <div className="flex items-end">
            <button
              type="button"
              onClick={() => skillsData()}
              className="btn btn-primary w-full"
              disabled={loading}
            >
              <RefreshCw size={16} className={loading ? 'animate-spin mr-2' : 'mr-2'} />
              Refresh
            </button>
          </div>
        </form>
      </div>

      {/* Skills Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 mb-8">
        {loading && (
          <div className="col-span-full flex items-center justify-center py-12">
            <Loader2 size={32} className="animate-spin" style={{ color: 'var(--color-accent)' }} />
          </div>
        )}
        {!loading && skillsList.length === 0 && <EmptyState />}
        {!loading && skillsList.length > 0 && pagination.total === 0 && <NoResults />}
        {skillsList.map((listing) => (
          <SkillCard key={listing.id} listing={listing} />
        ))}
      </div>

      {/* Pagination */}
      {pagination.total > 20 && (
        <div className="mt-6 flex justify-center mb-8">
          <nav aria-label="Skills pagination">
            <ul className="flex items-center gap-1">
              <li>
                <button
                  onClick={() => page > 1 && setPage(page - 1)}
                  className={`btn btn-sm ${page <= 1 ? 'btn-ghost opacity-50' : 'btn-ghost'}`}
                  disabled={page <= 1}
                >
                  Previous
                </button>
              </li>
              {Array.from({ length: Math.min(5, Math.ceil(pagination.total / 20)) }, (_, i) => {
                const pageNum = i + 1;
                const showPage = page <= 3 ? pageNum : Math.max(page - 1, Math.min(pageNum, Math.ceil(pagination.total / 20) - 1));
                return (
                  <li key={showPage}>
                    <button
                      onClick={() => setPage(showPage)}
                      className={`btn btn-sm ${page === showPage ? 'btn-primary' : 'btn-ghost'}`}
                    >
                      {showPage}
                    </button>
                  </li>
                );
              })}
              <li>
                <button
                  onClick={() => pagination.hasMore && setPage(page + 1)}
                  className={`btn btn-sm ${!pagination.hasMore ? 'btn-ghost opacity-50' : 'btn-ghost'}`}
                  disabled={!pagination.hasMore}
                >
                  Next
                </button>
              </li>
            </ul>
          </nav>
        </div>
      )}

      {/* Import Section */}
      {showImportDialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.7)' }}>
          <div className="w-full max-w-md rounded-2xl" style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
            <div className="p-4 border-b flex items-center justify-between" style={{ borderColor: 'var(--color-border)' }}>
              <h2 className="text-lg font-bold">Import Skill Package</h2>
              <button
                onClick={() => { setShowImportDialog(false); setImportFile(null); setVerificationResult(null); }}
                className="p-2 rounded-lg hover:bg-white/5"
                style={{ color: 'var(--color-text-secondary)' }}
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>
            <ImportSection />
          </div>
        </div>
      )}

      {/* Skill Detail Modal */}
      <SkillDetailModal />
    </div>
  );
}