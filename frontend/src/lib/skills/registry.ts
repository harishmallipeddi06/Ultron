/**
 * Frontend Skill Registry — Marketplace browsing, installation, and management.
 * Communicates with backend API for skill operations.
 */

import { authHeaders } from '../api';

const API_BASE = '/v1/skills';

export type SkillCategory =
  | 'productivity'
  | 'automation'
  | 'development'
  | 'analysis'
  | 'creative'
  | 'system'
  | 'custom'
  | 'all';

export interface SkillManifest {
  name: string;
  version: string;
  description: string;
  author: string;
  steps: SkillStep[];
  required_capabilities: string[];
  signature: string;
  metadata: Record<string, unknown>;
  tags: string[];
  depends: string[];
  user_invocable: boolean;
  disable_model_invocation: boolean;
  markdown_content: string;
}

export interface SkillStep {
  tool_name: string;
  skill_name: string;
  arguments_template: string;
  output_key: string;
}

export interface SkillPackage {
  manifest: SkillManifest;
  code: string;
  signature: string;
  public_key?: string;
}

export interface SkillListing {
  id: string;
  name: string;
  version: string;
  description: string;
  category: SkillCategory;
  author?: string;
  triggerPhrases: string[];
  confidence: number;
  frequency: number;
  estimatedSavings: {
    dollarSavings: number;
    energyWhSavings: number;
    tokenSavingsPct: number;
  };
  installCount: number;
  previewImage?: string;
  trustTier: 'bundled' | 'indexed' | 'workspace' | 'unreviewed';
  verified: boolean;
  dependencies: string[];
}

export interface SkillSearchOptions {
  query?: string;
  category?: SkillCategory;
  minConfidence?: number;
  minFrequency?: number;
  sortBy?: 'confidence' | 'frequency' | 'installCount' | 'name';
  sortDesc?: boolean;
  page?: number;
  limit?: number;
  trustTier?: SkillListing['trustTier'] | 'all';
}

export interface SkillPagination {
  page: number;
  limit: number;
  total: number;
  hasMore: boolean;
}

export interface SkillInstallResult {
  success: boolean;
  skillName?: string;
  error?: string;
  warnings?: string[];
  skill?: SkillManifest;
}

export interface SkillVerificationResult {
  valid: boolean;
  trustTier: SkillListing['trustTier'];
  verified: boolean;
  signatureValid: boolean;
  warnings: string[];
}

/**
 * Browse skills from the marketplace
 */
export async function browseSkills(options: SkillSearchOptions = {}): Promise<{
  skills: SkillListing[];
  pagination: SkillPagination;
}> {
  const params = new URLSearchParams();

  if (options.query) params.set('query', options.query);
  if (options.category && options.category !== 'all') params.set('category', options.category);
  if (options.minConfidence) params.set('minConfidence', String(options.minConfidence));
  if (options.minFrequency) params.set('minFrequency', String(options.minFrequency));
  if (options.sortBy) params.set('sortBy', options.sortBy);
  if (options.sortDesc !== undefined) params.set('sortDesc', String(options.sortDesc));
  if (options.page) params.set('page', String(options.page));
  if (options.limit) params.set('limit', String(options.limit));
  if (options.trustTier && options.trustTier !== 'all') params.set('trustTier', options.trustTier);

  const response = await fetch(`${API_BASE}/marketplace?${params}`, {
    headers: authHeaders(),
  });

  if (!response.ok) {
    throw new Error(`Failed to browse skills: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Get featured skills for marketplace highlight
 */
export async function getFeaturedSkills(): Promise<SkillListing[]> {
  const response = await fetch(`${API_BASE}/marketplace/featured`, {
    headers: authHeaders(),
  });

  if (!response.ok) {
    throw new Error(`Failed to get featured skills: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Get skills by category
 */
export async function getSkillsByCategory(
  category: SkillCategory,
  options: { page?: number; limit?: number } = {}
): Promise<{ skills: SkillListing[]; pagination: SkillPagination }> {
  return browseSkills({ ...options, category });
}

/**
 * Get a specific skill's details
 */
export async function getSkillDetail(name: string): Promise<SkillListing | null> {
  const response = await fetch(`${API_BASE}/marketplace/${name}`, {
    headers: authHeaders(),
  });

  if (response.status === 404) return null;
  if (!response.ok) {
    throw new Error(`Failed to get skill: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Install a skill from the marketplace
 */
export async function installSkill(name: string, version?: string): Promise<SkillInstallResult> {
  const response = await fetch(`${API_BASE}/marketplace/${name}/install`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders(),
    },
    body: JSON.stringify({ version }),
  });

  return response.json();
}

/**
 * Uninstall a skill
 */
export async function uninstallSkill(name: string): Promise<boolean> {
  const response = await fetch(`${API_BASE}/marketplace/${name}/uninstall`, {
    method: 'DELETE',
    headers: authHeaders(),
  });

  if (!response.ok) {
    const result = await response.json();
    throw new Error(result.error || 'Failed to uninstall skill');
  }

  return true;
}

/**
 * Verify a skill package signature
 */
export async function verifySkillPackage(file: File): Promise<SkillVerificationResult> {
  const formData = new FormData();
  formData.append('package', file);

  const response = await fetch(`${API_BASE}/verify`, {
    method: 'POST',
    headers: authHeaders(),
    body: formData,
  });

  if (!response.ok) {
    throw new Error(`Failed to verify package: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Import a skill from a package file
 */
export async function importSkillPackage(
  file: File,
  options: { autoApprove?: boolean } = {}
): Promise<SkillInstallResult> {
  const formData = new FormData();
  formData.append('package', file);
  formData.append('autoApprove', String(options.autoApprove ?? false));

  const response = await fetch(`${API_BASE}/import`, {
    method: 'POST',
    headers: authHeaders(),
    body: formData,
  });

  return response.json();
}

/**
 * Export a skill as a marketplace package
 */
export async function exportSkillPackage(name: string): Promise<SkillPackage | null> {
  const response = await fetch(`${API_BASE}/marketplace/${name}/export`, {
    headers: authHeaders(),
  });

  if (response.status === 404) return null;
  if (!response.ok) {
    throw new Error(`Failed to export skill: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Get installed skills
 */
export async function getInstalledSkills(): Promise<SkillListing[]> {
  const response = await fetch(`${API_BASE}/installed`, {
    headers: authHeaders(),
  });

  if (!response.ok) {
    throw new Error(`Failed to get installed skills: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Check skill dependencies
 */
export async function checkDependencies(name: string): Promise<{
  satisfied: boolean;
  missing: string[];
  dependencies: string[];
}> {
  const response = await fetch(`${API_BASE}/${name}/dependencies`, {
    headers: authHeaders(),
  });

  if (!response.ok) {
    throw new Error(`Failed to check dependencies: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Search skills with full-text search
 */
export async function searchSkills(query: string, options: Partial<SkillSearchOptions> = {}): Promise<SkillListing[]> {
  const { skills } = await browseSkills({ ...options, query });
  return skills;
}