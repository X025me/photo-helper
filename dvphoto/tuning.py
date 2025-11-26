"""
Threshold tuning and failure sample collection system.
Logs validation failures to help optimize standards thresholds.
"""
import json
import os
from datetime import datetime
from pathlib import Path
from django.conf import settings


class TuningSampleCollector:
    """
    Collects failed validation samples for threshold tuning.
    Stores anonymized data about which checks failed and by how much.
    """
    
    def __init__(self):
        self.samples_dir = Path(settings.BASE_DIR) / "tuning_samples"
        self.samples_dir.mkdir(exist_ok=True)
    
    def collect_failure(self, standard_name: str, features: dict, 
                       validation_result: dict, user_feedback: str = None):
        """
        Log a validation failure for analysis.
        
        Args:
            standard_name: Which standard was being validated against
            features: Extracted features from the photo
            validation_result: The validation result with errors
            user_feedback: Optional user feedback ("This should have passed", etc.)
        
        Returns:
            Sample ID for reference
        """
        timestamp = datetime.now().isoformat()
        sample_id = f"{standard_name}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
        
        # Anonymize - remove identifying info, keep only metrics
        anonymized_features = {
            "metadata": {
                "format": features.get("metadata", {}).get("format"),
                "dimensions": features.get("metadata", {}).get("dimensions"),
                "file_size_kb": features.get("metadata", {}).get("file_size_kb"),
            },
            "face_count": features.get("face_count"),
            "pose": features.get("pose"),
            "eye_openness": features.get("eye_openness"),
            "mouth_open": features.get("mouth_open"),
            "smile": features.get("smile"),
            "background_plainness": features.get("background_plainness"),
            "blur_score": features.get("blur_score"),
            "accessories": features.get("accessories"),
        }
        
        sample = {
            "id": sample_id,
            "timestamp": timestamp,
            "standard": standard_name,
            "features": anonymized_features,
            "validation_result": {
                "ok": validation_result.get("ok"),
                "errors": validation_result.get("errors"),
                "warnings": validation_result.get("warnings"),
            },
            "user_feedback": user_feedback,
        }
        
        # Save to JSON file
        sample_file = self.samples_dir / f"{sample_id}.json"
        with open(sample_file, 'w') as f:
            json.dump(sample, f, indent=2)
        
        return sample_id
    
    def collect_near_miss(self, standard_name: str, features: dict, 
                         check_name: str, threshold: float, actual_value: float):
        """
        Log a "near miss" - photo that almost failed a check.
        Useful for identifying if thresholds are too strict.
        
        Args:
            standard_name: Standard being validated
            features: Extracted features
            check_name: Which check was nearly failed (e.g., "head_ratio")
            threshold: The threshold value
            actual_value: The actual measured value
        """
        timestamp = datetime.now().isoformat()
        sample_id = f"near_miss_{standard_name}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
        
        sample = {
            "id": sample_id,
            "timestamp": timestamp,
            "type": "near_miss",
            "standard": standard_name,
            "check_name": check_name,
            "threshold": threshold,
            "actual_value": actual_value,
            "margin": abs(threshold - actual_value),
            "features_summary": {
                "face_count": features.get("face_count"),
                "pose": features.get("pose"),
                "blur_score": features.get("blur_score"),
            }
        }
        
        sample_file = self.samples_dir / f"{sample_id}.json"
        with open(sample_file, 'w') as f:
            json.dump(sample, f, indent=2)
        
        return sample_id
    
    def get_statistics(self, standard_name: str = None) -> dict:
        """
        Get statistics about collected samples for threshold tuning.
        
        Args:
            standard_name: Optional filter by standard
        
        Returns:
            Statistics dict with failure counts, common errors, etc.
        """
        samples = []
        
        for sample_file in self.samples_dir.glob("*.json"):
            with open(sample_file, 'r') as f:
                sample = json.load(f)
                if standard_name is None or sample.get("standard") == standard_name:
                    samples.append(sample)
        
        if not samples:
            return {"message": "No samples collected yet"}
        
        # Calculate statistics
        total_samples = len(samples)
        failures_by_check = {}
        near_misses_by_check = {}
        
        for sample in samples:
            if sample.get("type") == "near_miss":
                check = sample.get("check_name")
                near_misses_by_check[check] = near_misses_by_check.get(check, 0) + 1
            else:
                errors = sample.get("validation_result", {}).get("errors", [])
                for error in errors:
                    # Extract check name from error message
                    if "face" in error.lower():
                        check = "face_detection"
                    elif "size" in error.lower() or "head" in error.lower():
                        check = "head_size"
                    elif "pose" in error.lower() or "angle" in error.lower():
                        check = "pose"
                    elif "expression" in error.lower() or "smile" in error.lower():
                        check = "expression"
                    elif "eye" in error.lower():
                        check = "eyes"
                    elif "background" in error.lower():
                        check = "background"
                    elif "blur" in error.lower():
                        check = "blur"
                    else:
                        check = "other"
                    
                    failures_by_check[check] = failures_by_check.get(check, 0) + 1
        
        return {
            "total_samples": total_samples,
            "failures_by_check": failures_by_check,
            "near_misses_by_check": near_misses_by_check,
            "standards_represented": list(set(s.get("standard") for s in samples)),
            "recommendation": generate_tuning_recommendations(failures_by_check, near_misses_by_check)
        }
    
    def export_for_analysis(self, output_file: str = "tuning_export.json"):
        """
        Export all samples to a single file for external analysis.
        """
        samples = []
        
        for sample_file in self.samples_dir.glob("*.json"):
            with open(sample_file, 'r') as f:
                samples.append(json.load(f))
        
        export_path = self.samples_dir / output_file
        with open(export_path, 'w') as f:
            json.dump(samples, f, indent=2)
        
        return str(export_path)


def generate_tuning_recommendations(failures: dict, near_misses: dict) -> list:
    """
    Generate recommendations for threshold adjustments based on collected data.
    """
    recommendations = []
    
    # High failure rate suggests threshold too strict
    for check, count in failures.items():
        if count > 20:  # Arbitrary threshold
            recommendations.append(
                f"Consider relaxing '{check}' threshold - {count} failures detected"
            )
    
    # High near-miss rate suggests threshold is appropriate
    for check, count in near_misses.items():
        if count > 10:
            recommendations.append(
                f"Threshold for '{check}' appears well-calibrated - {count} near misses"
            )
    
    if not recommendations:
        recommendations.append("Insufficient data for recommendations. Collect more samples.")
    
    return recommendations


# Global instance
tuning_collector = TuningSampleCollector()

