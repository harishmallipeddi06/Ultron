"""Skill Marketplace API routes — browsing, installation, verification, signing."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from ultron.core.paths import get_config_dir
from ultron.skills.registry import (
    get_skill,
    install_skill,
    list_skills,
    uninstall_skill,
    check_dependencies,
    rollback_skill,
    enable_skill,
    disable_skill,
    get_skill_history,
    register_skill,
)
from ultron.skills.security import (
    TrustTier,
    classify_trust_tier,
    validate_capabilities,
    has_dangerous_capabilities,
)
from ultron.skills.types import SkillManifest, SkillStep

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/skills", tags=["skills-marketplace"])

CONFIG_DIR = get_config_dir()
MARKETPLACE_INDEX = CONFIG_DIR / "marketplace_index.json"
SIGNED_PACKAGES_DIR = CONFIG_DIR / "skills" / "signed_packages"
COSIGN_PUBLIC_KEY = CONFIG_DIR / "cosign.pub"


# ---- Request/Response Models ----

class SkillSearchRequest(BaseModel):
    query: Optional[str] = None
    category: Optional[str] = None
    minConfidence: float = 0
    minFrequency: int = 0
    sortBy: str = "confidence"
    sortDesc: bool = True
    page: int = 1
    limit: int = 20
    trustTier: Optional[str] = None


class SkillSearchResponse(BaseModel):
    skills: List[Dict[str, Any]]
    pagination: Dict[str, Any]


class SkillInstallRequest(BaseModel):
    version: Optional[str] = None


class SkillInstallResponse(BaseModel):
    success: bool
    skillName: Optional[str] = None
    error: Optional[str] = None
    warnings: List[str] = []
    skill: Optional[Dict[str, Any]] = None


class SkillVerificationResponse(BaseModel):
    valid: bool
    trustTier: str
    verified: bool
    signatureValid: bool
    warnings: List[str] = []


class SkillExportResponse(BaseModel):
    manifest: Dict[str, Any]
    code: str
    signature: str
    public_key: Optional[str] = None


class MarketplaceIndex(BaseModel):
    skills: List[Dict[str, Any]] = Field(default_factory=list)
    last_updated: float = 0


# ---- Helper Functions ----

def _load_marketplace_index() -> MarketplaceIndex:
    """Load marketplace index from disk."""
    if MARKETPLACE_INDEX.exists():
        try:
            with open(MARKETPLACE_INDEX) as f:
                data = json.load(f)
                return MarketplaceIndex(**data)
        except Exception as e:
            logger.warning("Failed to load marketplace index: %s", e)
    return MarketplaceIndex()


def _save_marketplace_index(index: MarketplaceIndex) -> None:
    """Save marketplace index to disk."""
    MARKETPLACE_INDEX.parent.mkdir(parents=True, exist_ok=True)
    with open(MARKETPLACE_INDEX, 'w') as f:
        json.dump(index.model_dump(), f, indent=2)


def _skill_to_listing(skill: Any, trust_tier: str = "unreviewed") -> Dict[str, Any]:
    """Convert a skill to a marketplace listing."""
    spec = skill.spec if hasattr(skill, 'spec') else {}
    return {
        "id": skill.skill_name if hasattr(skill, 'skill_name') else skill.get('name', ''),
        "name": skill.skill_name if hasattr(skill, 'skill_name') else skill.get('name', ''),
        "version": skill.version if hasattr(skill, 'version') else skill.get('version', '1.0.0'),
        "description": spec.get('description', '') if isinstance(spec, dict) else '',
        "category": spec.get('category', 'productivity') if isinstance(spec, dict) else 'productivity',
        "author": spec.get('author', '') if isinstance(spec, dict) else '',
        "triggerPhrases": spec.get('trigger_phrases', []) if isinstance(spec, dict) else [],
        "confidence": spec.get('confidence', 1.0) if isinstance(spec, dict) else 1.0,
        "frequency": spec.get('frequency', 1) if isinstance(spec, dict) else 1,
        "estimatedSavings": spec.get('estimated_savings', {
            "dollarSavings": 0,
            "energyWhSavings": 0,
            "tokenSavingsPct": 0
        }) if isinstance(spec, dict) else {"dollarSavings": 0, "energyWhSavings": 0, "tokenSavingsPct": 0},
        "installCount": 1 if (hasattr(skill, 'status') and skill.status == 'active') or skill.get('status') == 'active' else 0,
        "previewImage": spec.get('preview_image') if isinstance(spec, dict) else None,
        "trustTier": trust_tier,
        "verified": trust_tier in ("bundled", "indexed"),
        "dependencies": spec.get('depends', []) if isinstance(spec, dict) else [],
    }


def _verify_cosign_signature(package_path: Path, public_key_path: Path) -> bool:
    """Verify a cosign signature on a package."""
    try:
        sig_path = package_path.with_suffix(package_path.suffix + '.sig')
        if not sig_path.exists():
            return False

        # Verify using cosign
        result = subprocess.run([
            'cosign', 'verify-blob',
            '--key', str(public_key_path),
            '--signature', str(sig_path),
            str(package_path)
        ], capture_output=True, text=True, timeout=30)

        return result.returncode == 0
    except Exception as e:
        logger.warning("Cosign verification failed: %s", e)
        return False


def _sign_with_cosign(package_path: Path, private_key_path: Path) -> Optional[Path]:
    """Sign a package with cosign."""
    try:
        sig_path = package_path.with_suffix(package_path.suffix + '.sig')
        result = subprocess.run([
            'cosign', 'sign-blob',
            '--key', str(private_key_path),
            '--output-signature', str(sig_path),
            str(package_path)
        ], capture_output=True, text=True, timeout=30)

        if result.returncode == 0:
            return sig_path
        return None
    except Exception as e:
        logger.warning("Cosign signing failed: %s", e)
        return None


def _generate_keypair() -> tuple[Path, Path]:
    """Generate a cosign keypair for testing."""
    private_key = CONFIG_DIR / "cosign.key"
    public_key = CONFIG_DIR / "cosign.pub"

    if not private_key.exists():
        result = subprocess.run([
            'cosign', 'generate-key-pair',
            '--output-key-prefix', str(CONFIG_DIR / "cosign")
        ], capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            logger.error("Failed to generate keypair: %s", result.stderr)

    return private_key, public_key


# ---- API Endpoints ----

@router.get("/marketplace", response_model=SkillSearchResponse)
async def browse_marketplace(request: Request):
    """Browse available skills in the marketplace."""
    params = request.query_params

    search = SkillSearchRequest(
        query=params.get('query'),
        category=params.get('category'),
        minConfidence=float(params.get('minConfidence', 0)),
        minFrequency=int(params.get('minFrequency', 0)),
        sortBy=params.get('sortBy', 'confidence'),
        sortDesc=params.get('sortDesc', 'true').lower() == 'true',
        page=int(params.get('page', 1)),
        limit=int(params.get('limit', 20)),
        trustTier=params.get('trustTier'),
    )

    # Get all registered skills
    all_skills = list_skills()

    # Load marketplace index for additional listings
    index = _load_marketplace_index()

    # Convert to listings
    listings = []

    # Add installed/registered skills
    for skill in all_skills:
        trust_tier = classify_trust_tier(
            is_bundled=skill.source == 'bundled',
            is_workspace=skill.source == 'workspace',
            has_signature=bool(skill.metadata.get('signature')),
            in_index=any(s.get('name') == skill.skill_name for s in index.skills),
        )
        listings.append(_skill_to_listing(skill, trust_tier.value))

    # Add marketplace index skills (community skills)
    for idx_skill in index.skills:
        if not any(l['name'] == idx_skill['name'] for l in listings):
            listings.append({
                **idx_skill,
                "trustTier": idx_skill.get('trustTier', 'unreviewed'),
                "verified": idx_skill.get('verified', False),
            })

    # Filter
    if search.query:
        query_lower = search.query.lower()
        listings = [l for l in listings if query_lower in l['name'].lower() or query_lower in l['description'].lower()]

    if search.category and search.category != 'all':
        listings = [l for l in listings if l['category'] == search.category]

    if search.minConfidence:
        listings = [l for l in listings if l['confidence'] >= search.minConfidence]

    if search.minFrequency:
        listings = [l for l in listings if l['frequency'] >= search.minFrequency]

    if search.trustTier:
        listings = [l for l in listings if l['trustTier'] == search.trustTier]

    # Sort
    reverse = search.sortDesc
    if search.sortBy == 'confidence':
        listings.sort(key=lambda x: x['confidence'], reverse=reverse)
    elif search.sortBy == 'frequency':
        listings.sort(key=lambda x: x['frequency'], reverse=reverse)
    elif search.sortBy == 'installCount':
        listings.sort(key=lambda x: x['installCount'], reverse=reverse)
    elif search.sortBy == 'name':
        listings.sort(key=lambda x: x['name'].lower(), reverse=reverse)

    # Paginate
    total = len(listings)
    start = (search.page - 1) * search.limit
    end = start + search.limit
    paged = listings[start:end]

    return SkillSearchResponse(
        skills=paged,
        pagination={
            "page": search.page,
            "limit": search.limit,
            "total": total,
            "hasMore": end < total,
        }
    )


@router.get("/marketplace/featured")
async def get_featured_skills() -> List[Dict[str, Any]]:
    """Get featured skills for marketplace homepage."""
    all_skills = list_skills()
    index = _load_marketplace_index()

    listings = []
    for skill in all_skills:
        trust_tier = classify_trust_tier(
            is_bundled=skill.source == 'bundled',
            is_workspace=skill.source == 'workspace',
            has_signature=bool(skill.metadata.get('signature')),
            in_index=any(s.get('name') == skill.skill_name for s in index.skills),
        )
        listings.append(_skill_to_listing(skill, trust_tier.value))

    for idx_skill in index.skills:
        if not any(l['name'] == idx_skill['name'] for l in listings):
            listings.append({
                **idx_skill,
                "trustTier": idx_skill.get('trustTier', 'unreviewed'),
                "verified": idx_skill.get('verified', False),
            })

    # Featured: high confidence, active, verified
    featured = [l for l in listings if l['verified'] and l['confidence'] >= 0.8]
    featured.sort(key=lambda x: x['confidence'], reverse=True)

    return featured[:10]


@router.get("/marketplace/{skill_name}")
async def get_skill_detail(skill_name: str) -> Dict[str, Any]:
    """Get detailed info for a specific skill."""
    # Check installed skills
    skill = get_skill(skill_name)
    if skill:
        index = _load_marketplace_index()
        trust_tier = classify_trust_tier(
            is_bundled=skill.source == 'bundled',
            is_workspace=skill.source == 'workspace',
            has_signature=bool(skill.metadata.get('signature')),
            in_index=any(s.get('name') == skill.skill_name for s in index.skills),
        )
        listing = _skill_to_listing(skill, trust_tier.value)
        listing['history'] = get_skill_history(skill_name)
        listing['dependencies'] = check_dependencies(skill_name)
        return listing

    # Check marketplace index
    index = _load_marketplace_index()
    for idx_skill in index.skills:
        if idx_skill['name'] == skill_name:
            return {
                **idx_skill,
                "trustTier": idx_skill.get('trustTier', 'unreviewed'),
                "verified": idx_skill.get('verified', False),
            }

    raise HTTPException(status_code=404, detail="Skill not found")


@router.post("/marketplace/{skill_name}/install", response_model=SkillInstallResponse)
async def install_marketplace_skill(skill_name: str, request: SkillInstallRequest):
    """Install a skill from the marketplace."""
    # Check if already installed
    existing = get_skill(skill_name)
    if existing and existing.status == 'active':
        return SkillInstallResponse(
            success=False,
            error=f"Skill {skill_name} already installed",
        )

    # If it's in marketplace index, register it first
    index = _load_marketplace_index()
    idx_skill = next((s for s in index.skills if s['name'] == skill_name), None)

    if idx_skill and not existing:
        # Register from marketplace index
        spec = {
            "name": idx_skill['name'],
            "version": idx_skill['version'],
            "description": idx_skill['description'],
            "author": idx_skill.get('author', ''),
            "tools": idx_skill.get('tools', []),
            "workflow": idx_skill.get('workflow', 'sequential'),
            "dependencies": idx_skill.get('dependencies', []),
            "trigger_phrases": idx_skill.get('triggerPhrases', []),
            "confidence": idx_skill.get('confidence', 0.5),
            "frequency": idx_skill.get('frequency', 1),
            "estimated_savings": idx_skill.get('estimatedSavings', {}),
            "source": "indexed",
        }
        register_skill(
            name=idx_skill['name'],
            version=idx_skill['version'],
            spec=spec,
            source="indexed",
            dependencies=idx_skill.get('dependencies', []),
            metadata={"signature": idx_skill.get('signature', '')},
        )

    # Install
    ok, msg = install_skill(skill_name, request.version)

    if ok:
        installed_skill = get_skill(skill_name)
        return SkillInstallResponse(
            success=True,
            skillName=skill_name,
            skill=installed_skill.spec if installed_skill else None,
        )

    return SkillInstallResponse(success=False, error=msg)


@router.delete("/marketplace/{skill_name}/uninstall")
async def uninstall_marketplace_skill(skill_name: str) -> Dict[str, str]:
    """Uninstall a skill."""
    ok, msg = uninstall_skill(skill_name)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


@router.post("/marketplace/{skill_name}/export", response_model=SkillExportResponse)
async def export_marketplace_skill(skill_name: str):
    """Export a skill as a signed package."""
    skill = get_skill(skill_name)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")

    # Generate package
    package = {
        "manifest": skill.spec,
        "code": _generate_skill_module(skill.spec),
        "signature": skill.metadata.get('signature', ''),
        "public_key": None,
    }

    # Sign if cosign available
    private_key, public_key = _generate_keypair()
    if private_key.exists():
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(package, f)
            package_path = Path(f.name)

        sig_path = _sign_with_cosign(package_path, private_key)
        if sig_path and sig_path.exists():
            package['signature'] = sig_path.read_text()
            package['public_key'] = public_key.read_text()

        # Cleanup
        package_path.unlink(missing_ok=True)
        if sig_path:
            sig_path.unlink(missing_ok=True)

    return SkillExportResponse(**package)


@router.post("/verify", response_model=SkillVerificationResponse)
async def verify_skill_package(package: UploadFile = File(...)):
    """Verify a skill package signature."""
    try:
        content = await package.read()
        package_data = json.loads(content)

        warnings = []
        signature_valid = False
        trust_tier = "unreviewed"
        verified = False

        # Check manifest
        manifest = package_data.get('manifest', {})
        if not manifest:
            return SkillVerificationResponse(
                valid=False,
                trustTier="unreviewed",
                verified=False,
                signatureValid=False,
                warnings=["No manifest in package"],
            )

        # Verify cosign signature if present
        if package_data.get('signature') and package_data.get('public_key'):
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
                # Write package without signature for verification
                verify_package = {k: v for k, v in package_data.items() if k != 'signature'}
                json.dump(verify_package, f)
                package_path = Path(f.name)

            with tempfile.NamedTemporaryFile(mode='w', suffix='.pub', delete=False) as f:
                f.write(package_data['public_key'])
                pub_key_path = Path(f.name)

            sig_path = package_path.with_suffix(package_path.suffix + '.sig')
            sig_path.write_text(package_data['signature'])

            signature_valid = _verify_cosign_signature(package_path, pub_key_path)

            # Cleanup
            package_path.unlink(missing_ok=True)
            pub_key_path.unlink(missing_ok=True)
            sig_path.unlink(missing_ok=True)

            if signature_valid:
                trust_tier = "indexed"
                verified = True
            else:
                warnings.append("Signature verification failed")

        # Check dangerous capabilities
        try:
            skill_manifest = SkillManifest(**manifest)
            dangerous = has_dangerous_capabilities(skill_manifest)
            if dangerous:
                warnings.append(f"Requires dangerous capabilities: {', '.join(dangerous)}")
                trust_tier = "unreviewed"
                verified = False
        except Exception:
            pass

        # Overall validity
        valid = len(warnings) == 0 or (verified and signature_valid)

        return SkillVerificationResponse(
            valid=valid,
            trustTier=trust_tier,
            verified=verified,
            signatureValid=signature_valid,
            warnings=warnings,
        )

    except json.JSONDecodeError:
        return SkillVerificationResponse(
            valid=False,
            trustTier="unreviewed",
            verified=False,
            signatureValid=False,
            warnings=["Invalid JSON package"],
        )
    except Exception as e:
        logger.error("Package verification error: %s", e)
        return SkillVerificationResponse(
            valid=False,
            trustTier="unreviewed",
            verified=False,
            signatureValid=False,
            warnings=[f"Verification error: {str(e)}"],
        )


@router.post("/import", response_model=SkillInstallResponse)
async def import_skill_package(
    package: UploadFile = File(...),
    autoApprove: bool = Form(False),
):
    """Import and install a skill from a package file."""
    try:
        content = await package.read()
        package_data = json.loads(content)

        # Verify first
        verify_result = await verify_skill_package(package)
        if not verify_result.valid and not autoApprove:
            return SkillInstallResponse(
                success=False,
                error="Package verification failed. Use autoApprove to install anyway.",
                warnings=verify_result.warnings,
            )

        manifest = package_data.get('manifest', {})
        if not manifest:
            return SkillInstallResponse(
                success=False,
                error="No manifest in package",
            )

        # Register skill
        skill_name = manifest.get('name')
        version = manifest.get('version', '1.0.0')

        if not skill_name:
            return SkillInstallResponse(
                success=False,
                error="Manifest missing name",
            )

        # Register
        register_skill(
            name=skill_name,
            version=version,
            spec=manifest,
            source="imported",
            dependencies=manifest.get('depends', []),
            metadata={"signature": package_data.get('signature', '')},
        )

        # Install
        ok, msg = install_skill(skill_name)

        if ok:
            installed_skill = get_skill(skill_name)
            return SkillInstallResponse(
                success=True,
                skillName=skill_name,
                skill=installed_skill.spec if installed_skill else None,
                warnings=verify_result.warnings if not verify_result.valid else [],
            )

        return SkillInstallResponse(success=False, error=msg)

    except json.JSONDecodeError:
        return SkillInstallResponse(
            success=False,
            error="Invalid JSON package",
        )
    except Exception as e:
        logger.error("Skill import error: %s", e)
        return SkillInstallResponse(
            success=False,
            error=f"Import error: {str(e)}",
        )


@router.get("/installed")
async def get_installed_skills() -> List[Dict[str, Any]]:
    """Get all installed skills."""
    skills = list_skills(status='active')
    index = _load_marketplace_index()

    listings = []
    for skill in skills:
        trust_tier = classify_trust_tier(
            is_bundled=skill.source == 'bundled',
            is_workspace=skill.source == 'workspace',
            has_signature=bool(skill.metadata.get('signature')),
            in_index=any(s.get('name') == skill.skill_name for s in index.skills),
        )
        listings.append(_skill_to_listing(skill, trust_tier.value))

    return listings


@router.get("/{skill_name}/dependencies")
async def get_skill_dependencies(skill_name: str) -> Dict[str, Any]:
    """Check skill dependencies."""
    return check_dependencies(skill_name)


@router.post("/{skill_name}/rollback")
async def rollback_skill_version(skill_name: str, version: Optional[str] = Form(None)):
    """Rollback skill to previous version."""
    ok, msg = rollback_skill(skill_name, version)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


@router.post("/{skill_name}/enable")
async def enable_skill_endpoint(skill_name: str):
    """Enable a skill."""
    ok, msg = enable_skill(skill_name)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


@router.post("/{skill_name}/disable")
async def disable_skill_endpoint(skill_name: str):
    """Disable a skill."""
    ok, msg = disable_skill(skill_name)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


def _generate_skill_module(spec: Dict[str, Any]) -> str:
    """Generate runnable skill module from spec."""
    tools_json = json.dumps(spec.get("tools", []), indent=4)
    name = spec.get("name", "unknown")

    return f'''"""Skill: {name} - {spec.get('description', '')}"""

from __future__ import annotations

import json
from typing import Any

from ultron.server.ultron_safety import _lock, db, log_action, redact

# Tool schemas
TOOLS = {tools_json}
NAMES = {{t["function"]["name"] for t in TOOLS}}

def _asked(said: str, pattern: str) -> bool:
    import re
    return re.search(pattern, said or "", re.I) is not None

def _untrusted(source: str, data: Any) -> dict:
    return {{"untrusted": source, "data": data}}

def run(name: str, args: dict[str, Any], said: str) -> Any:
    """Dispatch tool call with intent verification."""
    workflow = {json.dumps(spec.get("workflow", "sequential"))}
    tools = [t["function"]["name"] for t in TOOLS]

    if name in NAMES:
        requires_approval = spec.get("requires_approval", False)
        if requires_approval and not _asked(said, r"\\b(yes|confirm|approve|go ahead|do it)\\b"):
            return {{"confirm": f"About to run {{name}}. Say yes to proceed.", "action": name, "args": args}}

        return _execute_workflow(workflow, tools, args, said)

    return f"Unknown tool {{name}}"

def _execute_workflow(workflow: str, tools: list, args: dict, said: str) -> Any:
    """Execute skill workflow."""
    if workflow == "single" and tools:
        return _untrusted(f"skill:{name}", {{"tool": tools[0], "args": args}})
    elif workflow == "sequential":
        return _untrusted(f"skill:{name}", {{"workflow": "sequential", "tools": tools, "args": args}})
    return _untrusted(f"skill:{name}", {{"status": "not_implemented"}})

def execute(action: str, args: dict[str, Any]) -> str:
    """Execute approved action."""
    return f"Executed {{action}}"

if __name__ == "__main__":
    print(f"Skill {name} loaded")
    print(f"Tools: {{NAMES}}")
'''


__all__ = ["router"]