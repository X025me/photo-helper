"""
Enhanced validation module using feature extractor.
Provides backward-compatible validation with advanced feature checking.
"""
from django.conf import settings
from .feature_extractor import extract_features, estimate_head_ratio


def validate_photo_with_features(file_bytes: bytes, standard_requirements: dict = None) -> dict:
    """
    Validate a photo using extracted features and standard requirements.
    
    Args:
        file_bytes: Image file as bytes
        standard_requirements: Dict with validation thresholds (uses DV defaults if None)
    
    Returns:
        {
            "ok": bool,
            "errors": [list of errors],
            "warnings": [list of warnings],
            "metrics": {feature values},
            "features": {full feature dict}
        }
    """
    
    # Use DV constants as default
    if standard_requirements is None:
        constants = settings.DV_PHOTO_CONSTANTS
        standard_requirements = {
            "format": "JPEG",
            "dimensions": {
                "width": constants["REQUIRED_WIDTH"],
                "height": constants["REQUIRED_HEIGHT"],
                "square": True
            },
            "file_size_kb_max": constants["MAX_FILE_SIZE_KB"],
            "face": {
                "count": 1,
                "head_ratio_min": constants["HEAD_RATIO_MIN"],
                "head_ratio_max": constants["HEAD_RATIO_MAX"]
            },
            "background": {
                "plainness_max": constants["BACKGROUND_VARIANCE_THRESHOLD"]
            },
            "blur": {
                "score_min": constants["BLUR_THRESHOLD"]
            }
        }
    
    errors = []
    warnings = []
    
    # Extract all features
    features = extract_features(file_bytes)
    
    # Check for extraction errors
    if "error" in features.get("metadata", {}):
        return {
            "ok": False,
            "errors": [features["metadata"]["error"]],
            "warnings": [],
            "metrics": {},
            "features": features
        }
    
    metadata = features["metadata"]
    
    # Validate format
    if "format" in standard_requirements:
        required_format = standard_requirements["format"]
        if metadata.get("format") not in [required_format, required_format.upper()]:
            errors.append(f"Image must be {required_format} format (got {metadata.get('format')})")
    
    # Validate dimensions
    if "dimensions" in standard_requirements:
        dim_req = standard_requirements["dimensions"]
        
        if "width" in dim_req and metadata.get("width") != dim_req["width"]:
            errors.append(f"Image width must be {dim_req['width']}px (got {metadata.get('width')}px)")
        
        if "height" in dim_req and metadata.get("height") != dim_req["height"]:
            errors.append(f"Image height must be {dim_req['height']}px (got {metadata.get('height')}px)")
        
        if dim_req.get("square") and not metadata.get("is_square"):
            errors.append(f"Image must be square (got {metadata.get('width')}x{metadata.get('height')})")
    
    # Validate file size
    if "file_size_kb_max" in standard_requirements:
        max_size = standard_requirements["file_size_kb_max"]
        actual_size = metadata.get("file_size_kb", 0)
        if actual_size > max_size:
            errors.append(f"File size ({actual_size} KB) exceeds maximum ({max_size} KB)")
    
    # Validate face
    if "face" in standard_requirements:
        face_req = standard_requirements["face"]
        face_count = features.get("face_count", 0)
        
        if "count" in face_req:
            required_count = face_req["count"]
            if face_count == 0:
                errors.append("No face detected")
            elif face_count > required_count:
                errors.append(f"Exactly {required_count} face must be visible (detected {face_count})")
        
        # Check head ratio if exactly one face
        if face_count == 1 and ("head_ratio_min" in face_req or "head_ratio_max" in face_req):
            head_ratio = estimate_head_ratio(features)
            
            head_ratio_min = face_req.get("head_ratio_min", 0)
            head_ratio_max = face_req.get("head_ratio_max", 1)
            
            if head_ratio < head_ratio_min or head_ratio > head_ratio_max:
                errors.append(
                    f"Head size ratio ({head_ratio:.1%}) must be between "
                    f"{head_ratio_min:.0%} and {head_ratio_max:.0%}"
                )
    
    # Validate pose (if requirements specified)
    if "pose" in standard_requirements and features.get("face_count") == 1:
        pose_req = standard_requirements["pose"]
        pose = features.get("pose", {})
        
        if "yaw_max_degrees" in pose_req:
            yaw = abs(pose.get("yaw", 0))
            if yaw > pose_req["yaw_max_degrees"]:
                errors.append(f"Head turned too much left/right ({yaw:.1f}° > {pose_req['yaw_max_degrees']}°)")
        
        if "pitch_max_degrees" in pose_req:
            pitch = abs(pose.get("pitch", 0))
            if pitch > pose_req["pitch_max_degrees"]:
                errors.append(f"Head tilted too much up/down ({pitch:.1f}° > {pose_req['pitch_max_degrees']}°)")
        
        if "roll_max_degrees" in pose_req:
            roll = abs(pose.get("roll", 0))
            if roll > pose_req["roll_max_degrees"]:
                warnings.append(f"Head may be tilted sideways ({roll:.1f}°)")
    
    # Validate expression (if requirements specified)
    if "expression" in standard_requirements and features.get("face_count") == 1:
        expr_req = standard_requirements["expression"]
        
        if "mouth_open_max" in expr_req:
            mouth_open = features.get("mouth_open", 0)
            if mouth_open > expr_req["mouth_open_max"]:
                errors.append(f"Mouth should be closed (openness: {mouth_open:.2f})")
        
        if "smile_max" in expr_req:
            smile = features.get("smile", 0)
            if smile > expr_req["smile_max"]:
                errors.append(f"Neutral expression required (smile detected: {smile:.2f})")
    
    # Validate eyes (if requirements specified)
    if "eyes" in standard_requirements and features.get("face_count") == 1:
        eye_req = standard_requirements["eyes"]
        
        if "both_open_min" in eye_req:
            eye_openness = features.get("eye_openness", {}).get("average", 0)
            if eye_openness < eye_req["both_open_min"]:
                errors.append(f"Eyes must be open (openness: {eye_openness:.2f})")
    
    # Validate accessories (if requirements specified)
    if "accessories" in standard_requirements:
        acc_req = standard_requirements["accessories"]
        accessories = features.get("accessories", {})
        
        for item, rule in acc_req.items():
            if rule == "forbidden" and accessories.get(item, False):
                errors.append(f"{item.capitalize()} not allowed")
            elif rule == "required" and not accessories.get(item, False):
                errors.append(f"{item.capitalize()} required")
    
    # Validate background
    if "background" in standard_requirements:
        bg_req = standard_requirements["background"]
        bg_plainness = features.get("background_plainness", 0)
        
        if "plainness_max" in bg_req and bg_plainness > bg_req["plainness_max"]:
            errors.append(
                f"Background not plain enough (variance: {bg_plainness:.1f} > {bg_req['plainness_max']})"
            )
    
    # Validate blur
    if "blur" in standard_requirements:
        blur_req = standard_requirements["blur"]
        blur_score = features.get("blur_score", 0)
        
        if "score_min" in blur_req and blur_score < blur_req["score_min"]:
            errors.append(f"Photo is blurry (score: {blur_score:.1f} < {blur_req['score_min']})")
    
    # Build metrics summary
    metrics = {
        "file_size_kb": metadata.get("file_size_kb"),
        "width": metadata.get("width"),
        "height": metadata.get("height"),
        "faces_detected": features.get("face_count"),
        "background_variance": features.get("background_plainness"),
        "blur_score": features.get("blur_score")
    }
    
    if features.get("face_count") == 1:
        metrics["head_ratio"] = estimate_head_ratio(features)
        metrics["pose_yaw"] = features.get("pose", {}).get("yaw")
        metrics["pose_pitch"] = features.get("pose", {}).get("pitch")
        metrics["eye_openness"] = features.get("eye_openness", {}).get("average")
        metrics["mouth_open"] = features.get("mouth_open")
        metrics["smile"] = features.get("smile")
    
    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": metrics,
        "features": features
    }


def validate_dv_photo_v2(file_bytes: bytes) -> dict:
    """
    Validate a photo against DV photo requirements using feature extraction.
    Backward compatible with original validate_dv_photo function.
    
    Returns:
      {
        "ok": bool,
        "errors": [list of human-readable error strings],
        "metrics": {optional numeric diagnostics}
      }
    """
    result = validate_photo_with_features(file_bytes)
    
    # Return in original format (without warnings and features)
    return {
        "ok": result["ok"],
        "errors": result["errors"],
        "metrics": result["metrics"]
    }

