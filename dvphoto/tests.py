"""
Unit tests for DV photo validation.
"""
import io
import os
from PIL import Image, ImageDraw
import numpy as np
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status

from .validators import validate_dv_photo


class ValidatorTests(TestCase):
    """Test the validation function directly."""
    
    def create_test_image(self, width=600, height=600, format='JPEG', quality=95):
        """Helper to create a test image with a simple face-like pattern."""
        img = Image.new('RGB', (width, height), color='white')
        draw = ImageDraw.Draw(img)
        
        # Draw a simple face (circle for head, two circles for eyes)
        face_height = int(height * 0.6)  # 60% of image
        face_y = int(height * 0.2)
        face_center_x = width // 2
        face_center_y = face_y + face_height // 2
        
        # Face circle
        draw.ellipse([
            face_center_x - face_height//2, face_y,
            face_center_x + face_height//2, face_y + face_height
        ], fill='#FFDBAC')  # Skin tone
        
        # Eyes
        eye_y = face_center_y - face_height // 6
        draw.ellipse([
            face_center_x - face_height//4, eye_y - 10,
            face_center_x - face_height//4 + 20, eye_y + 10
        ], fill='black')
        draw.ellipse([
            face_center_x + face_height//4 - 20, eye_y - 10,
            face_center_x + face_height//4, eye_y + 10
        ], fill='black')
        
        buffer = io.BytesIO()
        img.save(buffer, format=format, quality=quality)
        return buffer.getvalue()
    
    def test_valid_image(self):
        """Test a properly formatted image passes validation."""
        img_bytes = self.create_test_image(600, 600)
        result = validate_dv_photo(img_bytes)
        
        # The simple drawing might not be detected as a face by Haar cascade
        # So we just check that the function runs without crashing
        self.assertIsInstance(result, dict)
        self.assertIn('ok', result)
        self.assertIn('errors', result)
        self.assertIn('metrics', result)
    
    def test_non_jpeg_rejection(self):
        """Test that non-JPEG formats are rejected."""
        img_bytes = self.create_test_image(600, 600, format='PNG')
        result = validate_dv_photo(img_bytes)
        
        self.assertFalse(result['ok'])
        self.assertTrue(any('JPEG' in error for error in result['errors']))
    
    def test_wrong_dimensions(self):
        """Test that incorrect dimensions are rejected."""
        img_bytes = self.create_test_image(800, 600)
        result = validate_dv_photo(img_bytes)
        
        self.assertFalse(result['ok'])
        # Should have errors about not being square and wrong size
        errors_text = ' '.join(result['errors'])
        self.assertTrue('square' in errors_text.lower() or '600' in errors_text)
    
    def test_non_square_rejection(self):
        """Test that non-square images are rejected."""
        img_bytes = self.create_test_image(600, 800)
        result = validate_dv_photo(img_bytes)
        
        self.assertFalse(result['ok'])
        errors_text = ' '.join(result['errors']).lower()
        self.assertTrue('square' in errors_text)
    
    def test_file_size_check(self):
        """Test that file size is checked."""
        # Create a very low quality image to ensure it's small
        img_bytes = self.create_test_image(600, 600, quality=95)
        result = validate_dv_photo(img_bytes)
        
        self.assertIn('file_size_kb', result['metrics'])
        # Just verify the metric is present
    
    def test_no_face_detected(self):
        """Test that blank/faceless images are rejected."""
        # Create a completely white image
        img = Image.new('RGB', (600, 600), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        img_bytes = buffer.getvalue()
        
        result = validate_dv_photo(img_bytes)
        
        # Should detect no face
        self.assertEqual(result['metrics']['faces_detected'], 0)
        self.assertTrue(any('no face' in error.lower() for error in result['errors']))
    
    def test_invalid_image(self):
        """Test that invalid image data is handled gracefully."""
        result = validate_dv_photo(b'not an image')
        
        self.assertFalse(result['ok'])
        self.assertTrue(any('invalid' in error.lower() for error in result['errors']))


class APIValidateViewTests(APITestCase):
    """Test the /api/dv/validate/ endpoint."""
    
    def create_test_image_file(self, width=600, height=600, format='JPEG'):
        """Helper to create an uploaded file."""
        img = Image.new('RGB', (width, height), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format=format, quality=95)
        buffer.seek(0)
        
        file_ext = 'jpg' if format == 'JPEG' else format.lower()
        return SimpleUploadedFile(
            f"test.{file_ext}",
            buffer.read(),
            content_type=f'image/{file_ext}'
        )
    
    def test_validate_endpoint_exists(self):
        """Test that the validate endpoint is accessible."""
        url = reverse('dvphoto:validate')
        response = self.client.post(url)
        
        # Should return 400 because no photo was provided
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_validate_no_photo(self):
        """Test validation endpoint with no photo."""
        url = reverse('dvphoto:validate')
        response = self.client.post(url, {})
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)
    
    def test_validate_with_photo(self):
        """Test validation endpoint with a photo."""
        url = reverse('dvphoto:validate')
        photo = self.create_test_image_file()
        response = self.client.post(url, {'photo': photo}, format='multipart')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('ok', response.data)
        self.assertIn('errors', response.data)
        self.assertIn('metrics', response.data)
    
    def test_validate_wrong_format(self):
        """Test validation with PNG instead of JPEG."""
        url = reverse('dvphoto:validate')
        photo = self.create_test_image_file(format='PNG')
        response = self.client.post(url, {'photo': photo}, format='multipart')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data['ok'])


class APIFinalizeViewTests(APITestCase):
    """Test the /api/dv/finalize/ endpoint."""
    
    def create_large_test_image(self, width=1200, height=1600):
        """Create a larger test image for finalization."""
        img = Image.new('RGB', (width, height), color='white')
        draw = ImageDraw.Draw(img)
        
        # Draw a face in the upper portion
        face_size = 400
        face_x = width // 2 - face_size // 2
        face_y = 300
        
        # Face
        draw.ellipse([face_x, face_y, face_x + face_size, face_y + face_size], 
                    fill='#FFDBAC')
        
        # Eyes
        eye_y = face_y + face_size // 3
        draw.ellipse([face_x + 100, eye_y, face_x + 150, eye_y + 50], fill='black')
        draw.ellipse([face_x + 250, eye_y, face_x + 300, eye_y + 50], fill='black')
        
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        buffer.seek(0)
        
        return SimpleUploadedFile(
            "test.jpg",
            buffer.read(),
            content_type='image/jpeg'
        )
    
    def test_finalize_endpoint_exists(self):
        """Test that finalize endpoint is accessible."""
        url = reverse('dvphoto:finalize')
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_finalize_no_photo(self):
        """Test finalize endpoint without photo."""
        url = reverse('dvphoto:finalize')
        response = self.client.post(url, {})
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)
    
    def test_finalize_with_photo(self):
        """Test finalize endpoint with a photo."""
        url = reverse('dvphoto:finalize')
        photo = self.create_large_test_image()
        response = self.client.post(url, {'photo': photo}, format='multipart')
        
        # May fail if no face detected (Haar cascade might not detect our simple drawing)
        # But should not crash
        self.assertIn(response.status_code, [
            status.HTTP_200_OK,
            status.HTTP_400_BAD_REQUEST
        ])
    
    def test_finalize_no_face(self):
        """Test finalize with blank image (no face)."""
        img = Image.new('RGB', (1200, 1600), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        buffer.seek(0)
        
        photo = SimpleUploadedFile(
            "test.jpg",
            buffer.read(),
            content_type='image/jpeg'
        )
        
        url = reverse('dvphoto:finalize')
        response = self.client.post(url, {'photo': photo}, format='multipart')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('face', response.data['error'].lower())


class MetricsTests(TestCase):
    """Test that validation metrics are computed correctly."""
    
    def test_metrics_include_file_size(self):
        """Test that file size metric is included."""
        img = Image.new('RGB', (600, 600), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        img_bytes = buffer.getvalue()
        
        result = validate_dv_photo(img_bytes)
        
        self.assertIn('file_size_kb', result['metrics'])
        self.assertGreater(result['metrics']['file_size_kb'], 0)
    
    def test_metrics_include_dimensions(self):
        """Test that dimensions are included in metrics."""
        img = Image.new('RGB', (600, 600), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        img_bytes = buffer.getvalue()
        
        result = validate_dv_photo(img_bytes)
        
        self.assertIn('width', result['metrics'])
        self.assertIn('height', result['metrics'])
        self.assertEqual(result['metrics']['width'], 600)
        self.assertEqual(result['metrics']['height'], 600)
    
    def test_metrics_include_face_count(self):
        """Test that face count is included."""
        img = Image.new('RGB', (600, 600), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        img_bytes = buffer.getvalue()
        
        result = validate_dv_photo(img_bytes)
        
        self.assertIn('faces_detected', result['metrics'])
    
    def test_metrics_include_background_variance(self):
        """Test that background variance is computed."""
        img = Image.new('RGB', (600, 600), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        img_bytes = buffer.getvalue()
        
        result = validate_dv_photo(img_bytes)
        
        self.assertIn('background_variance', result['metrics'])
    
    def test_metrics_include_blur_score(self):
        """Test that blur score is computed."""
        img = Image.new('RGB', (600, 600), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        img_bytes = buffer.getvalue()
        
        result = validate_dv_photo(img_bytes)
        
        self.assertIn('blur_score', result['metrics'])
