"""
API views for DV photo validation and finalization.
"""
import base64
import io
import cv2
import numpy as np
from PIL import Image
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.conf import settings
from django.shortcuts import render

from .validators import validate_dv_photo
from .standards_engine import (
    list_standards,
    load_standard,
    get_standard_requirements,
    validate_with_standard,
    get_default_standard
)
from . import tuning


class DVPhotoValidateView(APIView):
    """
    POST /api/dv/validate/
    Validates an uploaded photo against DV requirements.
    Optional: Accepts 'standard' parameter for multi-standard validation.
    """
    
    def post(self, request):
        # Check if photo was uploaded
        if 'photo' not in request.FILES:
            return Response(
                {"error": "No photo provided"},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        photo_file = request.FILES['photo']
        photo_bytes = photo_file.read()
        
        # Check if standard parameter is provided (V2 behavior)
        standard_name = request.data.get('standard', None)
        
        if standard_name:
            # Use V2 standards-based validation
            try:
                result = validate_with_standard(photo_bytes, standard_name)
                return Response(result, status=status.HTTP_200_OK)
            except Exception as e:
                return Response(
                    {"error": f"Validation error: {str(e)}"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
        else:
            # Use legacy validation
            result = validate_dv_photo(photo_bytes)
            return Response(result, status=status.HTTP_200_OK)


class DVPhotoFinalizeView(APIView):
    """
    POST /api/dv/finalize/
    Accepts any photo, detects face, crops and resizes to 600x600, compresses to ≤240KB.
    Returns finalized JPEG as base64 plus validation result.
    Optional: Accepts 'standard' parameter to validate against specific standard.
    """
    
    def post(self, request):
        # Check if photo was uploaded
        if 'photo' not in request.FILES:
            return Response(
                {"error": "No photo provided"},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        photo_file = request.FILES['photo']
        photo_bytes = photo_file.read()
        standard_name = request.data.get('standard', None)
        
        # Try to open image
        try:
            img = Image.open(io.BytesIO(photo_bytes))
            if img.mode != "RGB":
                img = img.convert("RGB")
            img_array = np.array(img)
        except Exception as e:
            return Response(
                {"error": f"Invalid image: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Detect face using OpenCV Haar Cascades
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        face_cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        face_cascade = cv2.CascadeClassifier(face_cascade_path)
        
        faces = face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(30, 30)
        )
        
        if len(faces) == 0:
            return Response(
                {"error": "No face detected in photo"},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Use the first (or largest) face
        if len(faces) > 1:
            # Find largest face
            faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
        
        x, y, w, h = faces[0]
        
        # Calculate square crop around face
        # Center the face and add margin for head top
        face_center_x = x + w // 2
        face_center_y = y + h // 2
        
        # Make the crop larger than face to include full head
        # Target head to be about 60% of frame (middle of required range)
        crop_size = int(h / 0.60)
        
        # Calculate crop boundaries
        crop_left = max(0, face_center_x - crop_size // 2)
        crop_top = max(0, face_center_y - int(crop_size * 0.4))  # Shift up to include hair
        crop_right = min(img_array.shape[1], crop_left + crop_size)
        crop_bottom = min(img_array.shape[0], crop_top + crop_size)
        
        # Adjust if crop goes out of bounds
        if crop_right - crop_left < crop_size:
            crop_left = max(0, crop_right - crop_size)
        if crop_bottom - crop_top < crop_size:
            crop_top = max(0, crop_bottom - crop_size)
        
        # Crop the image
        cropped = img_array[crop_top:crop_bottom, crop_left:crop_right]
        
        # Ensure square (in case of edge issues)
        h_crop, w_crop = cropped.shape[:2]
        if h_crop != w_crop:
            min_dim = min(h_crop, w_crop)
            cropped = cropped[:min_dim, :min_dim]
        
        # Resize to 600x600
        constants = settings.DV_PHOTO_CONSTANTS
        target_size = (constants["REQUIRED_WIDTH"], constants["REQUIRED_HEIGHT"])
        cropped_pil = Image.fromarray(cropped)
        resized = cropped_pil.resize(target_size, Image.Resampling.LANCZOS)
        
        # Compress JPEG to <= 240KB
        max_size_kb = constants["MAX_FILE_SIZE_KB"]
        quality = 95
        output_bytes = None
        
        while quality > 50:
            buffer = io.BytesIO()
            resized.save(buffer, format='JPEG', quality=quality, optimize=True)
            output_bytes = buffer.getvalue()
            
            if len(output_bytes) / 1024 <= max_size_kb:
                break
            
            quality -= 5
        
        # Convert to base64
        img_base64 = base64.b64encode(output_bytes).decode('utf-8')
        
        # Validate the finalized photo
        if standard_name:
            try:
                validation_result = validate_with_standard(output_bytes, standard_name)
            except Exception:
                validation_result = validate_dv_photo(output_bytes)
        else:
            validation_result = validate_dv_photo(output_bytes)
        
        return Response({
            "image_base64": img_base64,
            "validation": validation_result,
            "finalized_size_kb": round(len(output_bytes) / 1024, 2)
        }, status=status.HTTP_200_OK)


def capture_view(request):
    """
    Render the photo capture page.
    """
    return render(request, 'dvphoto/capture.html')


class StandardsListView(APIView):
    """
    GET /api/standards/
    List all available photo standards.
    """
    
    def get(self, request):
        try:
            standards = list_standards()
            return Response({
                "standards": standards,
                "default": get_default_standard()
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class StandardDetailView(APIView):
    """
    GET /api/standards/<name>/
    Get detailed configuration for a specific standard.
    """
    
    def get(self, request, name):
        try:
            standard = load_standard(name)
            return Response(standard, status=status.HTTP_200_OK)
        except FileNotFoundError:
            return Response(
                {"error": f"Standard '{name}' not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class DVPhotoValidateV2View(APIView):
    """
    POST /api/dv/validate-v2/
    Validates an uploaded photo against a specified standard (defaults to DV).
    Supports multi-standard validation with advanced feature checking.
    """
    
    def post(self, request):
        # Check if photo was uploaded
        if 'photo' not in request.FILES:
            return Response(
                {"error": "No photo provided"},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        photo_file = request.FILES['photo']
        photo_bytes = photo_file.read()
        
        # Get standard name from request (default to DV)
        standard_name = request.data.get('standard', get_default_standard())
        
        # Validate with specified standard
        try:
            result = validate_with_standard(photo_bytes, standard_name)
            return Response(result, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": f"Validation error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class TuningFeedbackView(APIView):
    """
    POST /api/tuning/feedback/
    Collect user feedback on validation results for threshold tuning
    """
    def post(self, request):
        try:
            standard_name = request.data.get('standard', 'dv')
            feedback_type = request.data.get('type', 'failure')
            user_comment = request.data.get('comment', '')
            features = request.data.get('features', {})
            validation_result = request.data.get('validation_result', {})
            
            if feedback_type == 'failure':
                sample_id = tuning.tuning_collector.collect_failure(
                    standard_name=standard_name,
                    features=features,
                    validation_result=validation_result,
                    user_feedback=user_comment
                )
            else:
                check_name = request.data.get('check_name', 'unknown')
                threshold = request.data.get('threshold', 0)
                actual_value = request.data.get('actual_value', 0)
                
                sample_id = tuning.tuning_collector.collect_near_miss(
                    standard_name=standard_name,
                    features=features,
                    check_name=check_name,
                    threshold=threshold,
                    actual_value=actual_value
                )
            
            return Response({
                "ok": True,
                "message": "Feedback collected",
                "sample_id": sample_id
            })
            
        except Exception as e:
            return Response({
                "ok": False,
                "error": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class TuningStatisticsView(APIView):
    """
    GET /api/tuning/statistics/
    Get tuning statistics and recommendations
    Optional query param: ?standard=<name>
    """
    def get(self, request):
        try:
            standard_name = request.query_params.get('standard', None)
            stats = tuning.tuning_collector.get_statistics(standard_name)
            
            return Response({
                "ok": True,
                "statistics": stats
            })
            
        except Exception as e:
            return Response({
                "ok": False,
                "error": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class TuningExportView(APIView):
    """
    GET /api/tuning/export/
    Export all tuning samples for external analysis
    """
    def get(self, request):
        try:
            export_path = tuning.tuning_collector.export_for_analysis()
            
            return Response({
                "ok": True,
                "message": "Samples exported",
                "export_path": export_path
            })
            
        except Exception as e:
            return Response({
                "ok": False,
                "error": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
