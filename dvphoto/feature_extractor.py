"""
Feature extraction module for facial analysis.
Uses OpenCV with fallback for MediaPipe (unavailable on Python 3.14+).
Includes solvePnP for accurate 3D pose estimation.
"""
import io
import cv2
import numpy as np
from PIL import Image


# 3D model points for solvePnP (standard facial model)
MODEL_POINTS_3D = np.array([
    (0.0, 0.0, 0.0),           # Nose tip
    (0.0, -330.0, -65.0),      # Chin
    (-225.0, 170.0, -135.0),   # Left eye left corner
    (225.0, 170.0, -135.0),    # Right eye right corner
    (-150.0, -150.0, -125.0),  # Left mouth corner
    (150.0, -150.0, -125.0)    # Right mouth corner
], dtype=np.float64)


def detect_expression(face_gray, face_color, mouths, face_w, face_h):
    """
    Detect facial expression (neutral, smiling, mouth open) using CV techniques.
    Simulates blendshape scores without MediaPipe.
    
    Args:
        face_gray: Grayscale face region
        face_color: Color face region
        mouths: Detected mouth regions
        face_w, face_h: Face dimensions
    
    Returns:
        Dict with mouth_open, smile, neutral scores (0-1)
    """
    scores = {
        "mouth_open": 0.0,
        "smile": 0.0,
        "neutral": 1.0
    }
    
    if len(mouths) == 0:
        return scores
    
    mouth = mouths[0]
    mx, my, mw, mh = mouth
    
    # Mouth aspect ratio for openness
    if mw > 0:
        mouth_aspect = mh / mw
        # Higher aspect ratio = more open
        scores["mouth_open"] = round(min(mouth_aspect * 0.8, 1.0), 3)
    
    # Smile detection using mouth width relative to face
    if face_w > 0:
        mouth_width_ratio = mw / face_w
        # Wider mouth relative to face = smile
        # Typical neutral: ~0.4-0.5, smile: 0.6+
        if mouth_width_ratio > 0.55:
            scores["smile"] = round(min((mouth_width_ratio - 0.4) * 2, 1.0), 3)
    
    # Detect smile using mouth region curvature
    if mouth[3] > 10:  # Sufficient height
        mouth_region = face_gray[my:my+mh, mx:mx+mw]
        if mouth_region.size > 0:
            # Check if mouth corners are higher than center (smile curve)
            left_col = mouth_region[:, :int(mw * 0.2)]
            right_col = mouth_region[:, int(mw * 0.8):]
            center_col = mouth_region[:, int(mw * 0.4):int(mw * 0.6)]
            
            if left_col.size > 0 and right_col.size > 0 and center_col.size > 0:
                # Find darkest row (mouth opening) in each region
                left_dark = np.argmin(np.mean(left_col, axis=1))
                right_dark = np.argmin(np.mean(right_col, axis=1))
                center_dark = np.argmin(np.mean(center_col, axis=1))
                
                # Smile if corners are higher (lower row index) than center
                smile_curve = (left_dark + right_dark) / 2 < center_dark - 2
                if smile_curve:
                    scores["smile"] = max(scores["smile"], 0.4)
    
    # Neutral score (inverse of expression)
    scores["neutral"] = round(1.0 - max(scores["mouth_open"], scores["smile"]), 3)
    
    return scores


def detect_accessories(face_color, face_gray, eyes, mouths, face_w, face_h):
    """
    Detect glasses, sunglasses, hat, and mask using computer vision heuristics.
    
    Args:
        face_color: Face region in color (RGB)
        face_gray: Face region in grayscale
        eyes: Detected eyes
        mouths: Detected mouths
        face_w, face_h: Face dimensions
    
    Returns:
        Dict with boolean flags for each accessory
    """
    accessories = {
        "glasses": False,
        "sunglasses": False,
        "hat": False,
        "mask": False
    }
    
    # Glasses detection - multiple methods
    if len(eyes) >= 1:
        # Method 1: Edge density in eye region (for frames)
        eye = eyes[0]
        eye_region = face_gray[eye[1]:eye[1]+eye[3], eye[0]:eye[0]+eye[2]]
        
        if eye_region.size > 0:
            # Detect edges
            edges = cv2.Canny(eye_region, 50, 150)
            edge_density = np.sum(edges > 0) / edges.size
            
            # High edge density suggests glasses frames
            if edge_density > 0.15:
                accessories["glasses"] = True
            
            # Method 2: Check brightness variance (dark glasses)
            mean_brightness = np.mean(eye_region)
            if mean_brightness < 60:  # Very dark eye region
                accessories["sunglasses"] = True
                accessories["glasses"] = False  # Sunglasses trumps regular glasses
    
    # Hat detection - check top of face for uniform dark region
    if face_h > 20:
        top_region = face_gray[:int(face_h * 0.15), :]
        if top_region.size > 0:
            # Calculate variance and brightness
            top_variance = np.var(top_region)
            top_brightness = np.mean(top_region)
            
            # Low variance + different brightness from face = potential hat
            if top_variance < 200 and abs(top_brightness - np.mean(face_gray)) > 30:
                accessories["hat"] = True
    
    # Mask detection - check lower face region
    if len(mouths) == 0 and face_h > 20:
        # No mouth detected could indicate mask
        lower_face = face_gray[int(face_h * 0.5):, :]
        if lower_face.size > 0:
            # Check for uniform region in lower face
            lower_variance = np.var(lower_face)
            # Low variance in lower face suggests mask
            if lower_variance < 300:
                accessories["mask"] = True
    
    return accessories


def estimate_pose_solvepnp(img_array, face_x, face_y, face_w, face_h, eyes, mouths):
    """
    Estimate 3D head pose (yaw, pitch, roll) using OpenCV solvePnP.
    
    Args:
        img_array: Image as numpy array
        face_x, face_y, face_w, face_h: Face bounding box
        eyes: Detected eyes [(x, y, w, h), ...]
        mouths: Detected mouths [(x, y, w, h), ...]
    
    Returns:
        Dict with yaw, pitch, roll in degrees, or None if insufficient landmarks
    """
    height, width = img_array.shape[:2]
    
    # Need at least 2 eyes and 1 mouth for reliable estimation
    if len(eyes) < 2 or len(mouths) < 1:
        return None
    
    # Estimate 2D image points from detected features
    # Sort eyes by x position (left, right)
    eyes_sorted = sorted(eyes, key=lambda e: e[0])
    left_eye = eyes_sorted[0]
    right_eye = eyes_sorted[-1]
    
    # Calculate feature centers
    nose_tip_x = face_x + face_w / 2
    nose_tip_y = face_y + face_h / 2
    
    chin_x = face_x + face_w / 2
    chin_y = face_y + face_h  # Bottom of face
    
    left_eye_x = left_eye[0] + left_eye[2] / 2
    left_eye_y = left_eye[1] + left_eye[3] / 2
    
    right_eye_x = right_eye[0] + right_eye[2] / 2
    right_eye_y = right_eye[1] + right_eye[3] / 2
    
    mouth = mouths[0]
    left_mouth_x = mouth[0]
    left_mouth_y = mouth[1] + mouth[3] / 2
    right_mouth_x = mouth[0] + mouth[2]
    right_mouth_y = mouth[1] + mouth[3] / 2
    
    # 2D image points (must match MODEL_POINTS_3D order)
    image_points = np.array([
        (nose_tip_x, nose_tip_y),      # Nose tip
        (chin_x, chin_y),               # Chin
        (left_eye_x, left_eye_y),       # Left eye corner
        (right_eye_x, right_eye_y),     # Right eye corner
        (left_mouth_x, left_mouth_y),   # Left mouth corner
        (right_mouth_x, right_mouth_y)  # Right mouth corner
    ], dtype=np.float64)
    
    # Camera internals (estimate focal length from image size)
    focal_length = width
    center = (width / 2, height / 2)
    camera_matrix = np.array([
        [focal_length, 0, center[0]],
        [0, focal_length, center[1]],
        [0, 0, 1]
    ], dtype=np.float64)
    
    # Assume no lens distortion
    dist_coeffs = np.zeros((4, 1))
    
    # Solve PnP
    try:
        success, rotation_vector, translation_vector = cv2.solvePnP(
            MODEL_POINTS_3D,
            image_points,
            camera_matrix,
            dist_coeffs,
            flags=cv2.SOLVEPNP_ITERATIVE
        )
        
        if not success:
            return None
        
        # Convert rotation vector to rotation matrix
        rotation_matrix, _ = cv2.Rodrigues(rotation_vector)
        
        # Extract Euler angles
        # Calculate yaw, pitch, roll from rotation matrix
        sy = np.sqrt(rotation_matrix[0, 0] ** 2 + rotation_matrix[1, 0] ** 2)
        
        singular = sy < 1e-6
        
        if not singular:
            pitch = np.arctan2(rotation_matrix[2, 1], rotation_matrix[2, 2])
            yaw = np.arctan2(-rotation_matrix[2, 0], sy)
            roll = np.arctan2(rotation_matrix[1, 0], rotation_matrix[0, 0])
        else:
            pitch = np.arctan2(-rotation_matrix[1, 2], rotation_matrix[1, 1])
            yaw = np.arctan2(-rotation_matrix[2, 0], sy)
            roll = 0
        
        # Convert to degrees
        return {
            "yaw": float(np.degrees(yaw)),
            "pitch": float(np.degrees(pitch)),
            "roll": float(np.degrees(roll))
        }
        
    except Exception as e:
        print(f"solvePnP error: {e}")
        return None


def extract_features(image_bytes: bytes) -> dict:
    """
    Extract comprehensive facial features from an image.
    
    Returns dict with:
        - metadata: format, dimensions, file size, is_square
        - face_count: number of faces detected
        - landmarks: facial landmark points (limited without MediaPipe)
        - pose: yaw, pitch, roll angles
        - eye_openness: eye aspect ratios
        - mouth_open: mouth opening score
        - smile: smile detection score
        - ear_visibility: ear visibility score
        - background_plainness: background uniformity score
        - blur_score: image sharpness score
        - accessories: detected accessories (glasses, hat, etc.)
    """
    
    features = {
        "metadata": {},
        "face_count": 0,
        "landmarks": None,
        "pose": {"yaw": 0, "pitch": 0, "roll": 0},
        "eye_openness": {"left": 0, "right": 0, "average": 0},
        "mouth_open": 0.0,
        "smile": 0.0,
        "ear_visibility": {"left": 0.5, "right": 0.5},
        "background_plainness": 0.0,
        "blur_score": 0.0,
        "accessories": {
            "glasses": False,
            "sunglasses": False,
            "hat": False,
            "mask": False
        }
    }
    
    # Extract metadata
    file_size_kb = len(image_bytes) / 1024
    features["metadata"]["file_size_kb"] = round(file_size_kb, 2)
    
    try:
        img = Image.open(io.BytesIO(image_bytes))
    except Exception as e:
        features["metadata"]["error"] = f"Invalid image: {str(e)}"
        return features
    
    # Image metadata
    features["metadata"]["format"] = img.format if img.format else "Unknown"
    features["metadata"]["width"] = img.size[0]
    features["metadata"]["height"] = img.size[1]
    features["metadata"]["is_square"] = (img.size[0] == img.size[1])
    
    # Convert to OpenCV format
    if img.mode != "RGB":
        img = img.convert("RGB")
    img_array = np.array(img)
    height, width = img_array.shape[:2]
    
    # Detect faces using OpenCV Haar Cascade
    gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
    face_cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    face_cascade = cv2.CascadeClassifier(face_cascade_path)
    
    faces = face_cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(30, 30)
    )
    
    features["face_count"] = len(faces)
    
    # If exactly one face, extract detailed features
    if len(faces) == 1:
        x, y, w, h = faces[0]
        face_region = gray[y:y+h, x:x+w]
        face_color = img_array[y:y+h, x:x+w]
        
        # Estimate landmarks using eye/mouth cascades
        eye_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + 'haarcascade_eye.xml'
        )
        mouth_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + 'haarcascade_smile.xml'
        )
        
        eyes = eye_cascade.detectMultiScale(face_region, 1.1, 5)
        mouths = mouth_cascade.detectMultiScale(face_region, 1.8, 20)
        
        # Store basic landmark data
        features["landmarks"] = {
            "face_box": {"x": int(x), "y": int(y), "w": int(w), "h": int(h)},
            "eyes": [{"x": int(ex+x), "y": int(ey+y), "w": int(ew), "h": int(eh)} 
                     for ex, ey, ew, eh in eyes],
            "mouths": [{"x": int(mx+x), "y": int(my+y), "w": int(mw), "h": int(mh)} 
                      for mx, my, mw, mh in mouths]
        }
        
        # Enhanced pose estimation using solvePnP
        pose_angles = estimate_pose_solvepnp(img_array, x, y, w, h, eyes, mouths)
        if pose_angles:
            features["pose"]["yaw"] = round(pose_angles["yaw"], 2)
            features["pose"]["pitch"] = round(pose_angles["pitch"], 2)
            features["pose"]["roll"] = round(pose_angles["roll"], 2)
        else:
            # Fallback to simple estimation
            face_center_x = x + w / 2
            face_center_y = y + h / 2
            image_center_x = width / 2
            image_center_y = height / 2
            
            yaw = ((face_center_x - image_center_x) / width) * 30
            pitch = ((face_center_y - image_center_y) / height) * 20
            
            features["pose"]["yaw"] = round(yaw, 2)
            features["pose"]["pitch"] = round(pitch, 2)
            features["pose"]["roll"] = 0.0
        
        # Eye openness estimation
        if len(eyes) >= 2:
            eye_heights = [eh for _, _, _, eh in eyes]
            avg_eye_height = np.mean(eye_heights)
            # Normalize by face height (typical open eye is ~10% of face height)
            eye_openness = avg_eye_height / (h * 0.1)
            eye_openness = min(eye_openness, 1.0)
            
            features["eye_openness"]["left"] = round(eye_openness, 3)
            features["eye_openness"]["right"] = round(eye_openness, 3)
            features["eye_openness"]["average"] = round(eye_openness, 3)
        
        # Enhanced mouth/smile detection
        expression_scores = detect_expression(face_region, face_color, mouths, w, h)
        features["mouth_open"] = expression_scores["mouth_open"]
        features["smile"] = expression_scores["smile"]
        features["expression_neutral"] = expression_scores["neutral"]
        
        # Ear visibility (heuristic based on face width to height ratio)
        face_aspect = w / h if h > 0 else 1.0
        # Frontal face typically has aspect ~0.75, profile shows ears more
        ear_visibility = max(0, min(1, (face_aspect - 0.6) / 0.4))
        features["ear_visibility"]["left"] = round(ear_visibility, 3)
        features["ear_visibility"]["right"] = round(ear_visibility, 3)
        
        # Enhanced accessory detection
        accessories_detected = detect_accessories(face_color, face_region, eyes, mouths, w, h)
        features["accessories"].update(accessories_detected)
    
    # Background plainness (corner variance)
    corner_size = int(height * 0.15)
    if corner_size > 0:
        top_left = img_array[:corner_size, :corner_size]
        top_right = img_array[:corner_size, -corner_size:]
        bottom_left = img_array[-corner_size:, :corner_size]
        bottom_right = img_array[-corner_size:, -corner_size:]
        
        corners = np.concatenate([
            top_left.reshape(-1, 3),
            top_right.reshape(-1, 3),
            bottom_left.reshape(-1, 3),
            bottom_right.reshape(-1, 3)
        ])
        
        variances = np.var(corners, axis=0)
        avg_variance = float(np.mean(variances))
        features["background_plainness"] = round(avg_variance, 2)
    
    # Blur detection (Laplacian variance)
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    blur_score = float(laplacian.var())
    features["blur_score"] = round(blur_score, 2)
    
    return features


def estimate_head_ratio(features: dict) -> float:
    """
    Estimate head height ratio from features.
    Returns head_height / image_height.
    """
    if not features.get("landmarks") or not features["landmarks"].get("face_box"):
        return 0.0
    
    face_box = features["landmarks"]["face_box"]
    image_height = features["metadata"].get("height", 1)
    
    if image_height == 0:
        return 0.0
    
    head_ratio = face_box["h"] / image_height
    return round(head_ratio, 3)


def get_feature_summary(features: dict) -> dict:
    """
    Get a human-readable summary of extracted features.
    """
    summary = {
        "faces_detected": features.get("face_count", 0),
        "image_quality": {
            "blur_score": features.get("blur_score", 0),
            "background_plainness": features.get("background_plainness", 0)
        },
        "facial_features": {
            "pose_yaw": features.get("pose", {}).get("yaw", 0),
            "pose_pitch": features.get("pose", {}).get("pitch", 0),
            "eye_openness": features.get("eye_openness", {}).get("average", 0),
            "mouth_open": features.get("mouth_open", 0),
            "smile": features.get("smile", 0)
        },
        "accessories": features.get("accessories", {})
    }
    
    return summary

