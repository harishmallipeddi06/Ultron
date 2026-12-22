/**
 * Skill Registry — Manages skill discovery, installation, and marketplace browsing.
 *
 * Handles:
 * - Loading installed skills from the skills directory
 * - Browsing available skill packages
 * - Installing skills with validation
 * - Auto-testing synthesized skills
 * - Version management and rollback
 */

import { SkillPackage } from "./skill-package";
import { Skill } from "./sources/data";
import { install_skill, uninstall_skill, list_installed_skills } from "./registry";
import { synthesize_skill } from "./synthesis";
import { discover_patterns } from "./discovery";
import { search_memories } from "../memory/vector_store";
import { add_memory } from "../memory/vector_store";
import { run } from "../server/assistant_tools";
import { useAppStore } from "../lib/store";
import { toast } from "../components/ui/sonner";
import type { SkillPackage as SkillPackageSchema } from "../skills/skill-package";

/**
 * Skill category for marketplace filtering
 */
export type SkillCategory =
  | "productivity"
  | "automation"
  | "development"
  | "analysis"
  | "creative"
  | "system"
  | "custom";

/**
 * Skill installation result
 */
export interface SkillInstallResult {
  success: boolean;
  skillName?: string;
  error?: string;
  warnings?: string[];
  skill?: Skill;
}

/**
 * Skill marketplace listing item
 */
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
}

/**
 * Skill search and filter options
 */
export interface SkillSearchOptions {
  query?: string;
  category?: SkillCategory;
  minConfidence?: number;
  minFrequency?: number;
  sortBy?: "confidence" | "frequency" | "installCount" | "name";
  sortDesc?: boolean;
}

/**
 * Pagination for marketplace listings
 */
export interface SkillPagination {
  page: number;
  limit: number;
  total: number;
  hasMore: boolean;
}

/**
 * Browse skills from the marketplace (installed + discovered)
 */
export async function browseSkills(options: SkillSearchOptions = {}): Promise<{
  skills: SkillListing[];
  pagination: SkillPagination;
}> {
  const {
    query,
    category,
    minConfidence = 0,
    minFrequency = 0,
    sortBy = "confidence",
    sortDesc = true
  } = options;

  // Get installed skills
  const installed = await list_installed_skills();

  // Get discovered patterns that could become skills
  const patterns = await discover_patterns(hours_back: 168, min_frequency: 3);

  // Convert patterns to marketplace listings
  const discoveredListings = patterns
    .filter(p => p.confidence >= minConfidence && p.frequency >= minFrequency)
    .map(pattern => ({
      id: `discovered-${pattern.name}`,
      name: pattern.name,
      version: "0.1.0",
      description: pattern.description || `Auto-discovered skill: ${pattern.name}`,
      category: "productivity" as SkillCategory,
      author: "auto-discovered",
      triggerPhrases: pattern.trigger_phrases || [],
      confidence: pattern.confidence,
      frequency: pattern.frequency,
      estimatedSavings: {
        dollarSavings: pattern.estimated_dollar_savings ?? 0,
        energyWhSavings: pattern.estimated_energy_wh_savings ?? 0,
        tokenSavingsPct: Math.round(pattern.confidence * 100)
      },
      installCount: 0,
    }));

  // Convert installed skills to listings
  const installedListings = installed.map(skill => ({
    id: skill.name,
    name: skill.name,
    version: skill.version || "1.0.0",
    description: skill.description || `Installed skill: ${skill.name}`,
    category: "productivity" as SkillCategory,
    author: skill.author,
    triggerPhrases: skill.trigger_phrases || [],
    confidence: skill.confidence ?? 1.0,
    frequency: skill.frequency ?? 1.0,
    estimatedSavings: skill.estimated_savings ?? {
      dollarSavings: 0,
      energyWhSavings: 0,
      tokenSavingsPct: 0
    },
    installCount: 1,
    previewImage: skill.preview_image,
  }));

  // Combine and sort
  const allSkills = [...installedListings, ...discoveredListings];

  // Filter out duplicates (installed takes priority)
  const uniqueSkills = allSkills.filter(
    (skill, index, self) =>
      index === self.findIndex(s => s.name === skill.name)
  );

  // Sort
  const sortedSkills = uniqueSkills.sort((a, b) => {
    let aVal: number, bVal: number;

    switch (sortBy) {
      case "confidence":
        aVal = a.confidence; bVal = b.confidence; break;
      case "frequency":
        aVal = a.frequency; bVal = b.frequency; break;
      case "installCount":
        aVal = a.installCount; bVal = b.installCount; break;
      case "name":
        aVal = a.name.localeCompare(b.name); break;
      default:
        aVal = a.confidence; bVal = b.confidence; break;
    }

    return sortDesc ? bVal - aVal : aVal - bVal;
  });

  // Apply pagination (simple client-side for now)
  const page = options.page ?? 1;
  const limit = options.limit ?? 20;
  const start = (page - 1) * limit;
  const end = start + limit;
  const pagedSkills = sortedSkills.slice(start, end);

  const pagination: SkillPagination = {
    page,
    limit,
    total: sortedSkills.length,
    hasMore: end < sortedSkills.length,
  };

  return {
    skills: pagedSkills,
    pagination,
  };
}

/**
 * Install a skill from a package
 */
export async function installSkillFromPackage(
  packageData: SkillPackageSchema,
  options: {
    autoApprove?: boolean;
    notify?: boolean
  } = {}
): Promise<SkillInstallResult> {
  const { autoApprove = false, notify = true } = options;
  const { name, version, description, tools, run, ...metadata } = packageData;

  try {
    // Validate the package schema
    if (!name || !version || !tools?.length || !run) {
      throw new Error("Invalid skill package: missing required fields");
    }

    // Check if skill already installed
    const alreadyInstalled = await is_skill_installed(name);
    if (alreadyInstalled) {
      if (notify) {
        toast({
          title: "Skill Already Installed",
          description: `Skill "${name}" version ${version} is already installed.`,
          variant: "destructive",
        });
      }
      return { success: false, error: `Skill "${name}" already installed` };
    }

    // Synthesize the skill from the package
    const skillPath = await synthesize_skill({
      name,
      description,
      trigger_phrases: metadata.triggerPhrases || [],
      sequence: tools.map(tool => ({ tool })),
      confidence: metadata.confidence ?? 0.5,
      frequency: metadata.frequency ?? 0,
      workflow: "sequential",
      requires_approval: !autoApprove,
    });

    if (!skillPath) {
      throw new Error("Skill synthesis failed");
    }

    // Auto-test the synthesized skill
    const testResult = await testSynthesizedSkill(skillPath);
    if (!testResult) {
      if (notify) {
        toast({
          title: "Skill Test Failed",
          description: `The synthesized skill "${name}" failed its tests. Review the generated test file.`,
          variant: "destructive",
        });
      }
      // Clean up - remove partially created skill
      await uninstall_skill(name);
      return { success: false, error: "Skill tests failed" };
    }

    // Install the skill
    const installResult = await install_skill(name);

    if (notify) {
      // Record installation in memory
      await add_memory(
        content Skill installed: ${name} v${version}`,
        kind: "system",
        importance: 0.8,
        metadata: {
          type: "skill_install",
          name,
          version,
          auto: autoApprove,
        }
      );

      toast({
        title: "Skill Installed",
        description: `Skill "${name}" v${version} installed successfully.`,
      });
    }

    return {
      success: true,
      skillName: name,
      skill: await get_skill_by_name(name)
    };

  } catch (error: any) {
    console.error("Skill installation error:", error);

    if (notify) {
      toast({
        title: "Skill Installation Failed",
        description: error.message || "Unknown error during skill installation",
        variant: "destructive",
      });
    }

    return {
      success: false,
      error: error.message || "Unknown installation error"
    };
  }
}

/**
 * Test a synthesized skill by running its tests
 */
async function testSynthesizedSkill(skillPath: string): Promise<boolean> {
  try {
    // Run pytest on the skill's test file
    const result = await run({
      command: `python -m pytest "${skillPath}" -v --tb=short`,
      cwd: "C:/Users/Harish Mallipeddi/OpenUltron",
      timeout: 120000, // 2 minutes
    });

    return result.exit_code === 0;
  } catch (error) {
    console.error("Skill test error:", error);
    return false;
  }
}

/**
 * Uninstall a skill
 */
export async function uninstallSkill(name: string): Promise<boolean> {
  try {
    await uninstall_skill(name);

    // Remove from memory
    await add_memory(
      content `Uninstalled skill: ${name}`,
      kind: "system",
      importance: 0.5,
      metadata: { type: "skill_uninstall", name }
    );

    return true;
  } catch (error) {
    console.error("Skill uninstall error:", error);
    return false;
  }
}

/**
 * Get a specific installed skill by name
 */
async function get_skill_by_name(name: string): Promise<Skill | null> {
  const installed = await list_installed_skills();
  return installed.find((s: Skill) => s.name === name) || null;
}

/**
 * Check if a skill is already installed
 */
async function is_skill_installed(name: string): Promise<boolean> {
  const installed = await list_installed_skills();
  return installed.some((s: Skill) => s.name === name);
}

/**
 * Export skill as marketplace package for sharing
 */
export function exportSkillPackage(skillName: string): Promise<SkillPackageSchema | null> {
  return new Promise((resolve) => {
    // In a full implementation, this would package the skill files
    // For now, return null as placeholder
    resolve(null);
  });
}

/**
 * Import skill package from uploaded file
 */
export async function importSkillPackage(
  file: File,
  options: { autoApprove?: boolean }
): Promise<SkillInstallResult> {
  try {
    const text = await file.text();
    const packageData: SkillPackageSchema = JSON.parse(text);

    // Validate required fields
    if (!packageData.name || !packageData.version || !packageData.tools?.length || !packageData.run) {
      throw new Error("Invalid skill package: missing required fields (name, version, tools, run)");
    }

    return await installSkillFromPackage(packageData, { autoApprove: options.autoApprove });
  } catch (error: any) {
    console.error("Skill package import error:", error);
    return {
      success: false,
      error: error.message || "Failed to import skill package",
    };
  }
}

/**
 * Get featured skills for marketplace highlight
 */
export async function getFeaturedSkills(): Promise<SkillListing[]> {
  const { skills } = await browseSkills({
    minConfidence: 0.8,
    limit: 5,
    sortBy: "confidence",
  });
  return skills;
}

/**
 * Get skills by category
 */
export async function getSkillsByCategory(
  category: SkillCategory,
  options: { page?: number; limit?: number } = {}
): Promise<{ skills: SkillListing[]; pagination: SkillPagination }> {
  return await browseSkills({ ...options, category });
}

export { browseSkills, installSkillFromPackage, uninstallSkill, exportSkillPackage, importSkillPackage, getFeaturedSkills, getSkillsByCategory };