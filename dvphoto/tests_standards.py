"""
Tests for standards engine and feature extraction.
"""
import io
import os
from PIL import Image, ImageDraw
import numpy as np
from django.test import TestCase
from django.conf import settings
from rest_framework.test import APITestCase
from rest_framework import status

from .standards_engine import (
    list_standards,
    load_standard,
    get_standard_requirements,
    validate_with_standard
)
from .feature_extractor import extract_features, estimate_head_ratio


class StandardsEngineTests(TestCase):
    """Test the standards engine."""
    
    def test_list_standards(self):
        """Test listing available standards."""
        standards = list_standards()
        
        self.assertIsInstance(standards, list)
        self.assertGreater(len(standards), 0)
        
        # Check structure
        for standard in standards:
            self.assertIn('code', standard)
            self.assertIn('name', standard)
            self.assertIn('description', standard)
    
    def test_load_standard_dv(self):
        """Test loading DV standard."""
        standard = load_standard('dv')
        
        self.assertIsInstance(standard, dict)
        self.assertEqual(standard.get('code'), 'dv')
        self.assertIn('requirements', standard)
        
        reqs = standard['requirements']
        self.assertIn('face', reqs)
        self.assertIn('pose', reqs)
        self.assertIn('expression', reqs)
    
    def test_load_nonexistent_standard(self):
        """Test loading a standard that doesn't exist."""
        with self.assertRaises(FileNotFoundError):
            load_standard('nonexistent')
    
    def test_get_standard_requirements(self):
        """Test getting just requirements from a standard."""
        reqs = get_standard_requirements('dv')
        
        self.assertIsInstance(reqs, dict)
        self.assertIn('face', reqs)
        self.assertIn('head_ratio_min', reqs['face'])


class FeatureExtractorTests(TestCase):
    """Test feature extraction."""
    
    def create_test_image(self, width=600, height=600, format='JPEG'):
        """Helper to create a test image."""
        img = Image.new('RGB', (width, height), color='white')
        draw = ImageDraw.Draw(img)
        
        # Draw a simple face
        face_height = int(height * 0.6)
        face_y = int(height * 0.2)
        face_center_x = width // 2
        face_center_y = face_y + face_height // 2
        
        # Face circle
        draw.ellipse([
            face_center_x - face_height//2, face_y,
            face_center_x + face_height//2, face_y + face_height
        ], fill='#FFDBAC')
        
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
        img.save(buffer, format=format, quality=95)
        return buffer.getvalue()
    
    def test_extract_features_basic(self):
        """Test basic feature extraction."""
        img_bytes = self.create_test_image()
        features = extract_features(img_bytes)
        
        self.assertIsInstance(features, dict)
        self.assertIn('metadata', features)
        self.assertIn('face_count', features)
        self.assertIn('landmarks', features)
        self.assertIn('pose', features)
        self.assertIn('eye_openness', features)
        self.assertIn('blur_score', features)
    
    def test_extract_features_metadata(self):
        """Test metadata extraction."""
        img_bytes = self.create_test_image(800, 600)
        features = extract_features(img_bytes)
        
        metadata = features['metadata']
        self.assertEqual(metadata['width'], 800)
        self.assertEqual(metadata['height'], 600)
        self.assertFalse(metadata['is_square'])
        self.assertGreater(metadata['file_size_kb'], 0)
    
    def test_estimate_head_ratio(self):
        """Test head ratio estimation."""
        img_bytes = self.create_test_image()
        features = extract_features(img_bytes)
        
        head_ratio = estimate_head_ratio(features)
        self.assertIsInstance(head_ratio, float)
        self.assertGreaterEqual(head_ratio, 0)
        self.assertLessEqual(head_ratio, 1)


class StandardsValidationTests(TestCase):
    """Test validation with different standards."""
    
    def create_test_image(self, width=600, height=600):
        """Helper to create a test image."""
        img = Image.new('RGB', (width, height), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        return buffer.getvalue()
    
    def test_validate_with_dv_standard(self):
        """Test validation with DV standard."""
        img_bytes = self.create_test_image()
        result = validate_with_standard(img_bytes, 'dv')
        
        self.assertIsInstance(result, dict)
        self.assertIn('ok', result)
        self.assertIn('errors', result)
        self.assertIn('warnings', result)
        self.assertIn('metrics', result)
        self.assertIn('standard_used', result)
        self.assertEqual(result['standard_used'], 'dv')
    
    def test_validate_wrong_dimensions(self):
        """Test that wrong dimensions are caught."""
        img_bytes = self.create_test_image(800, 600)
        result = validate_with_standard(img_bytes, 'dv')
        
        self.assertFalse(result['ok'])
        self.assertTrue(len(result['errors']) > 0)
    
    def test_validate_with_nonexistent_standard(self):
        """Test validation with non-existent standard."""
        img_bytes = self.create_test_image()
        result = validate_with_standard(img_bytes, 'nonexistent')
        
        self.assertFalse(result['ok'])
        self.assertIn('not found', result['errors'][0].lower())


class StandardsAPITests(APITestCase):
    """Test standards API endpoints."""
    
    def test_list_standards_endpoint(self):
        """Test GET /api/dv/standards/."""
        response = self.client.get('/api/dv/standards/')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('standards', response.data)
        self.assertIn('default', response.data)
        self.assertIsInstance(response.data['standards'], list)
    
    def test_get_standard_detail(self):
        """Test GET /api/dv/standards/dv/."""
        response = self.client.get('/api/dv/standards/dv/')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('code', response.data)
        self.assertIn('requirements', response.data)
    
    def test_get_nonexistent_standard(self):
        """Test getting a standard that doesn't exist."""
        response = self.client.get('/api/dv/standards/nonexistent/')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
    
    def test_validate_v2_endpoint(self):
        """Test POST /api/dv/validate-v2/."""
        # Create a simple test image
        img = Image.new('RGB', (600, 600), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        buffer.seek(0)
        
        from django.core.files.uploadedfile import SimpleUploadedFile
        photo = SimpleUploadedFile(
            "test.jpg",
            buffer.read(),
            content_type='image/jpeg'
        )
        
        response = self.client.post(
            '/api/dv/validate-v2/',
            {'photo': photo, 'standard': 'dv'},
            format='multipart'
        )
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('ok', response.data)
        self.assertIn('standard_used', response.data)
    
    def test_validate_endpoint_with_standard_param(self):
        """Test legacy validate endpoint with standard parameter."""
        img = Image.new('RGB', (600, 600), color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=95)
        buffer.seek(0)
        
        from django.core.files.uploadedfile import SimpleUploadedFile
        photo = SimpleUploadedFile(
            "test.jpg",
            buffer.read(),
            content_type='image/jpeg'
        )
        
        response = self.client.post(
            '/api/dv/validate/',
            {'photo': photo, 'standard': 'us_passport'},
            format='multipart'
        )
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('ok', response.data)

