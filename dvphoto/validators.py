"""
DV Photo validation module.
Uses OpenCV for face detection (Haar cascades) since MediaPipe is not available on this platform.
"""
import io
import cv2
import numpy as np
from PIL import Image
from django.conf import settings


def validate_dv_photo(file_bytes: bytes) -> dict:
    """
    Validate a photo against DV photo requirements.
    
    Returns:
      {
        "ok": bool,
        "errors": [list of human-readable error strings],
        "metrics": {optional numeric diagnostics}
      }
    """
    errors = []
    metrics = {}
    
    # Get validation constants
    constants = settings.DV_PHOTO_CONSTANTS
    required_width = constants["REQUIRED_WIDTH"]
    required_height = constants["REQUIRED_HEIGHT"]
    max_file_size_kb = constants["MAX_FILE_SIZE_KB"]
    head_ratio_min = constants["HEAD_RATIO_MIN"]
    head_ratio_max = constants["HEAD_RATIO_MAX"]
    bg_variance_threshold = constants["BACKGROUND_VARIANCE_THRESHOLD"]
    blur_threshold = constants["BLUR_THRESHOLD"]
    corner_sample = constants["CORNER_SAMPLE_PERCENT"]
    
    # Check file size
    file_size_kb = len(file_bytes) / 1024
    metrics["file_size_kb"] = round(file_size_kb, 2)
    if file_size_kb > max_file_size_kb:
        errors.append(f"File size ({metrics['file_size_kb']} KB) exceeds maximum ({max_file_size_kb} KB)")
    
    # Try to open image with Pillow
    try:
        img = Image.open(io.BytesIO(file_bytes))
    except Exception as e:
        return {
            "ok": False,
            "errors": [f"Invalid image file: {str(e)}"],
            "metrics": metrics
        }
    
    # Check format is JPEG
    if img.format not in ["JPEG", "JPG"]:
        errors.append(f"Image must be JPEG format (got {img.format})")
    
    # Check dimensions
    width, height = img.size
    metrics["width"] = width
    metrics["height"] = height
    
    if width != height:
        errors.append(f"Image must be square (got {width}x{height})")
    
    if width != required_width or height != required_height:
        errors.append(f"Image must be exactly {required_width}x{required_height} pixels (got {width}x{height})")
    
    # Convert to RGB numpy array for OpenCV processing
    if img.mode != "RGB":
        img = img.convert("RGB")
    
    img_array = np.array(img)
    
    # Face detection using OpenCV Haar Cascades
    gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
    
    # Load Haar cascade for face detection
    face_cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    face_cascade = cv2.CascadeClassifier(face_cascade_path)
    
    # Detect faces
    faces = face_cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(30, 30)
    )
    
    num_faces = len(faces)
    metrics["faces_detected"] = num_faces
    
    if num_faces == 0:
        errors.append("No face detected")
    elif num_faces > 1:
        errors.append(f"Exactly one face must be visible (detected {num_faces})")
    
    # Head ratio check (only if exactly one face found)
    if num_faces == 1:
        x, y, w, h = faces[0]
        face_height = h
        head_ratio = face_height / height
        metrics["head_ratio"] = round(head_ratio, 3)
        
        if head_ratio < head_ratio_min or head_ratio > head_ratio_max:
            errors.append(
                f"Head size ratio ({metrics['head_ratio']:.1%}) must be between "
                f"{head_ratio_min:.0%} and {head_ratio_max:.0%}"
            )
    
    # Background plainness check (sample corners)
    corner_size = int(height * corner_sample)
    
    # Extract four corners
    top_left = img_array[:corner_size, :corner_size]
    top_right = img_array[:corner_size, -corner_size:]
    bottom_left = img_array[-corner_size:, :corner_size]
    bottom_right = img_array[-corner_size:, -corner_size:]
    
    # Combine all corner samples
    corners = np.concatenate([
        top_left.reshape(-1, 3),
        top_right.reshape(-1, 3),
        bottom_left.reshape(-1, 3),
        bottom_right.reshape(-1, 3)
    ])
    
    # Calculate variance per channel and average
    variances = np.var(corners, axis=0)
    avg_variance = np.mean(variances)
    metrics["background_variance"] = round(float(avg_variance), 2)
    
    if avg_variance > bg_variance_threshold:
        errors.append(
            f"Background not plain white/off-white (variance: {metrics['background_variance']})"
        )
    
    # Blur detection using Laplacian variance
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    blur_score = laplacian.var()
    metrics["blur_score"] = round(float(blur_score), 2)
    
    if blur_score < blur_threshold:
        errors.append(f"Photo is blurry (score: {metrics['blur_score']})")
    
    # Return result
    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "metrics": metrics
    }

