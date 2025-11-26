"""
Standards engine for loading and evaluating photo standards.
"""
import os
import yaml
from pathlib import Path
from django.conf import settings
from .validators_v2 import validate_photo_with_features


def get_standards_dir() -> Path:
    """Get the standards directory path."""
    if hasattr(settings, 'STANDARDS_DIR'):
        return Path(settings.STANDARDS_DIR)
    # Default to standards/ in project root
    return Path(settings.BASE_DIR) / "standards"


def list_standards() -> list:
    """
    List all available standards.
    
    Returns:
        List of dicts with basic info about each standard:
        [{"code": "dv", "name": "US Diversity Visa", "description": "..."}]
    """
    standards_dir = get_standards_dir()
    
    if not standards_dir.exists():
        return []
    
    standards = []
    
    for yaml_file in standards_dir.glob("*.yaml"):
        try:
            with open(yaml_file, 'r') as f:
                data = yaml.safe_load(f)
                
                standards.append({
                    "code": data.get("code", yaml_file.stem),
                    "name": data.get("name", yaml_file.stem),
                    "description": data.get("description", "")
                })
        except Exception as e:
            print(f"Error loading {yaml_file}: {e}")
            continue
    
    return sorted(standards, key=lambda x: x["code"])


def load_standard(name: str) -> dict:
    """
    Load a standard configuration by name/code.
    
    Args:
        name: Standard code (e.g., "dv", "us_passport")
    
    Returns:
        Dict with standard configuration
    
    Raises:
        FileNotFoundError: If standard doesn't exist
        yaml.YAMLError: If YAML is invalid
    """
    standards_dir = get_standards_dir()
    standard_file = standards_dir / f"{name}.yaml"
    
    if not standard_file.exists():
        raise FileNotFoundError(f"Standard '{name}' not found")
    
    with open(standard_file, 'r') as f:
        data = yaml.safe_load(f)
    
    return data


def get_standard_requirements(name: str) -> dict:
    """
    Get just the requirements section of a standard.
    
    Args:
        name: Standard code
    
    Returns:
        Dict with requirements only
    """
    standard = load_standard(name)
    return standard.get("requirements", {})


def evaluate(features: dict, standard: dict) -> dict:
    """
    Evaluate extracted features against a standard.
    This is a higher-level wrapper that works with standard dict.
    
    Args:
        features: Feature dict from extract_features()
        standard: Standard dict with requirements
    
    Returns:
        {
            "ok": bool,
            "errors": [...],
            "warnings": [...],
            "metrics": {...},
            "standard_used": str
        }
    """
    # Note: This function is for compatibility
    # The actual evaluation logic is in validators_v2.validate_photo_with_features
    # This is just a wrapper that formats the standard properly
    
    requirements = standard.get("requirements", {})
    standard_code = standard.get("code", "unknown")
    
    # We need the image bytes to run validation, but we already have features
    # So this is a simplified version that checks features against requirements
    # For full validation, use validate_with_standard()
    
    result = {
        "ok": True,
        "errors": [],
        "warnings": [],
        "metrics": {},
        "standard_used": standard_code
    }
    
    # Simple feature-based checks
    if "face" in requirements:
        face_req = requirements["face"]
        face_count = features.get("face_count", 0)
        
        if "count" in face_req and face_count != face_req["count"]:
            result["ok"] = False
            if face_count == 0:
                result["errors"].append("No face detected")
            else:
                result["errors"].append(f"Wrong number of faces (expected {face_req['count']}, got {face_count})")
    
    if "blur" in requirements and "blur_score" in features:
        blur_req = requirements["blur"]
        blur_score = features.get("blur_score", 0)
        
        if "score_min" in blur_req and blur_score < blur_req["score_min"]:
            result["ok"] = False
            result["errors"].append(f"Image too blurry (score: {blur_score})")
    
    return result


def validate_with_standard(image_bytes: bytes, standard_name: str = "dv") -> dict:
    """
    Validate an image against a named standard.
    
    Args:
        image_bytes: Image file bytes
        standard_name: Name/code of standard to use
    
    Returns:
        {
            "ok": bool,
            "errors": [...],
            "warnings": [...],
            "metrics": {...},
            "standard_used": str
        }
    """
    # Load standard
    try:
        standard = load_standard(standard_name)
    except FileNotFoundError:
        return {
            "ok": False,
            "errors": [f"Standard '{standard_name}' not found"],
            "warnings": [],
            "metrics": {},
            "standard_used": standard_name
        }
    
    # Get requirements
    requirements = standard.get("requirements", {})
    
    # Validate using feature-based validator
    result = validate_photo_with_features(image_bytes, requirements)
    
    # Add standard name to result
    result["standard_used"] = standard.get("code", standard_name)
    
    return result


def get_default_standard() -> str:
    """Get the default standard name."""
    if hasattr(settings, 'DEFAULT_STANDARD'):
        return settings.DEFAULT_STANDARD
    return "dv"

