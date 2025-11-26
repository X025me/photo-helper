# DV Photo Taker + Validator (Standards-Driven Edition)

A Django-based web application that helps users take compliant photos for various document types (DV lottery, US Passport, etc.). The system includes:

- **Backend**: Django REST API with advanced facial feature analysis
- **Standards Engine**: Pluggable YAML-based validation rules
- **Frontend**: Mobile-first web interface with AI-powered live guidance
- **Multi-Standard Support**: Switch between different photo requirements (DV, Passport, etc.)

## Features

### 🎯 Standards-Based Validation

The system supports multiple photo standards through YAML configuration files:
- **US Diversity Visa (DV)**: Full DV lottery photo requirements
- **US Passport**: Stricter requirements (no glasses, tighter pose limits)
- **Custom Standards**: Easy to add new standards via YAML

### 🔍 Advanced Feature Detection

1. ✅ **Format & Dimensions**: JPEG, exact pixel requirements, square aspect
2. ✅ **File Size**: Configurable maximum size
3. ✅ **Face Detection**: Precise landmark detection (468 points)
4. ✅ **Head Ratio**: Configurable head-to-image size ratio
5. ✅ **Pose Analysis**: Yaw, pitch, roll angle detection
6. ✅ **Eye Openness**: Eye aspect ratio calculation
7. ✅ **Expression**: Mouth openness and smile detection via blendshapes
8. ✅ **Background**: Plain background variance check
9. ✅ **Blur**: Laplacian variance for sharpness
10. ✅ **Accessories**: Optional glasses/hat detection

### 📱 Frontend Live Guidance (MediaPipe Face Landmarker)
- **Real-time landmark detection** with 468 facial points + iris
- **Standard selector** dropdown to switch between photo types
- **Advanced hints**:
  - "Turn head left/right" (yaw detection)
  - "Look up/down" (pitch detection)  
  - "Open your eyes" (eye aspect ratio)
  - "Neutral expression" (smile/mouth detection)
  - "Move closer/farther" (head size)
  - "Center your face" (positioning)
  - "Background too busy" (background check)
- **Camera flip button** to toggle between front and back camera
- **Progressive validation**: Shutter enabled after 15 consecutive valid frames
- **Instant backend validation** with selected standard
- **Retake and download** options

### API Endpoints

#### `GET /api/dv/standards/`
List all available photo standards.

**Response**:
```json
{
  "standards": [
    {"code": "dv", "name": "US Diversity Visa", "description": "..."},
    {"code": "us_passport", "name": "US Passport", "description": "..."}
  ],
  "default": "dv"
}
```

#### `GET /api/dv/standards/<name>/`
Get detailed configuration for a specific standard.

**Response**:
```json
{
  "code": "dv",
  "name": "US Diversity Visa",
  "requirements": {
    "face": {"head_ratio_min": 0.50, "head_ratio_max": 0.69},
    "pose": {"yaw_max_degrees": 10, "pitch_max_degrees": 10},
    "expression": {"mouth_open_max": 0.3, "smile_max": 0.3},
    ...
  }
}
```

#### `POST /api/dv/validate/`
Validates an uploaded photo. Supports optional `standard` parameter.

**Request**: Multipart form data with `photo` field + optional `standard`
**Response**: 
```json
{
  "ok": true/false,
  "errors": ["list of error messages"],
  "warnings": ["optional warnings"],
  "metrics": {
    "file_size_kb": 45.2,
    "width": 600,
    "height": 600,
    "faces_detected": 1,
    "head_ratio": 0.58,
    "pose_yaw": 2.5,
    "pose_pitch": -1.2,
    "eye_openness": 0.72,
    "mouth_open": 0.15,
    "smile": 0.08,
    "background_variance": 234.5,
    "blur_score": 120.3
  },
  "standard_used": "dv"
}
```

#### `POST /api/dv/validate-v2/`
Standards-based validation endpoint (explicit V2).

**Request**: Multipart with `photo` + `standard` parameter
**Response**: Same as validate endpoint with full feature metrics

#### `POST /api/dv/finalize/`
Auto-crops and resizes any photo. Supports optional `standard` parameter.

**Request**: Multipart form data with `photo` field + optional `standard`
**Response**:
```json
{
  "image_base64": "...",
  "validation": { /* validation result */ },
  "finalized_size_kb": 180.5
}
```

#### `GET /capture/`
Renders the photo capture interface with standard selector.

## Tech Stack

### Backend
- Django 5.2.8
- Django REST Framework 3.16.1
- Pillow 12.0.0 (image processing)
- OpenCV 4.12.0 (face detection, image analysis)
- NumPy 2.2.6 (numerical computations)
- PyYAML 6.0.1 (standards configuration)
- qrcode 8.2 (QR code generation for mobile access)

**Note**: MediaPipe Python is not available for Python 3.14+. The backend uses OpenCV Haar Cascades with enhanced feature extraction as a fallback.

### Frontend
- Vanilla HTML/CSS/JavaScript
- WebRTC `getUserMedia` API
- **MediaPipe Face Landmarker** (Tasks Vision API via CDN)
  - 468 face landmarks + iris detection
  - 52 blendshape coefficients
  - Real-time pose estimation

### Standards Engine
- YAML-based configuration files
- Pluggable validation rules
- Multiple standard support (DV, Passport, Custom)
- Dynamic threshold loading

### Deployment
- Docker & Docker Compose
- SQLite database (development)
- Production-ready configuration examples

## Installation & Setup

### Option 1: Local Development

#### Prerequisites
- Python 3.11+ (Python 3.14 may have limited package support)
- pip
- Virtual environment tool

#### Steps

1. **Clone or navigate to the project directory**
```bash
cd dv_project
```

2. **Create and activate virtual environment**
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Run migrations**
```bash
python manage.py migrate
```

5. **Create media directory**
```bash
mkdir -p media
```

6. **Run development server**
```bash
python manage.py runserver 0.0.0.0:8000
```

Or use the convenient start script with QR code:
```bash
./start.sh
```

The start script will:
- Run migrations automatically
- Detect your local IP address
- Generate a scannable QR code in the terminal
- Display all access URLs

7. **Access the application**
- Photo capture interface: http://localhost:8000/capture/
- Admin interface: http://localhost:8000/admin/
- API validation: http://localhost:8000/api/dv/validate/
- API finalize: http://localhost:8000/api/dv/finalize/

**Mobile Access**: When using `./start.sh` or running on `0.0.0.0:8000`, scan the QR code displayed in your terminal with your mobile device to instantly access the camera interface on your phone.

### Option 2: Docker

#### Prerequisites
- Docker
- Docker Compose

#### Steps

1. **Navigate to project directory**
```bash
cd dv_project
```

2. **Build and start containers**
```bash
docker-compose up --build
```

3. **Access the application**
- Photo capture interface: http://localhost:8000/capture/
- API endpoints: http://localhost:8000/api/dv/

4. **Stop containers**
```bash
docker-compose down
```

## Usage

### Taking a Photo

1. **Open the capture interface** at `/capture/` on a mobile device or desktop with camera
2. **Select photo standard** from dropdown (DV Lottery, US Passport, etc.)
3. **Grant camera permissions** when prompted
4. **Toggle camera** (optional): Click the 🔄 flip button to switch between front and back camera
5. **Position your face** in the oval guide
6. **Follow live AI-powered hints**:
   - "Move closer/farther" - head size optimization
   - "Center your face" - positioning
   - "Turn head left/right" - yaw angle correction
   - "Look up/down" - pitch angle correction
   - "Open your eyes" - eye openness check
   - "Neutral expression" - smile/mouth detection
   - "Background too busy" - background variance
7. **Wait for green oval** - shutter enables after 15 consecutive valid frames
8. **Click "Capture Photo"**
9. **Review validation results** against selected standard:
   - If valid: Download the photo
   - If invalid: See detailed error messages and metrics, then retake

### Using the API

#### List available standards
```bash
curl http://localhost:8000/api/dv/standards/
```

#### Get standard details
```bash
curl http://localhost:8000/api/dv/standards/dv/
curl http://localhost:8000/api/dv/standards/us_passport/
```

#### Validate a photo (with optional standard)
```bash
# Default (DV) standard
curl -X POST http://localhost:8000/api/dv/validate/ \
  -F "photo=@/path/to/photo.jpg"

# Specific standard
curl -X POST http://localhost:8000/api/dv/validate/ \
  -F "photo=@/path/to/photo.jpg" \
  -F "standard=us_passport"
```

#### Auto-crop and finalize a photo
```bash
curl -X POST http://localhost:8000/api/dv/finalize/ \
  -F "photo=@/path/to/photo.jpg" \
  -F "standard=dv" \
  > result.json
```

## Testing

Run the test suite:

```bash
python manage.py test dvphoto
```

### Test Coverage
- Non-JPEG rejection
- Wrong dimensions
- No face detected
- Multiple faces detected
- Head ratio validation
- Background plainness check
- Blur detection
- API endpoint functionality

## Configuration

### Standards System

The validation system is driven by YAML configuration files in the `standards/` directory.

#### Creating a Custom Standard

Create a new YAML file in `standards/` (e.g., `custom.yaml`):

```yaml
name: "Custom Photo Standard"
description: "Your custom requirements"
code: "custom"

requirements:
  format: "JPEG"
  dimensions:
    width: 600
    height: 600
    square: true
  file_size_kb_max: 240
  face:
    count: 1
    head_ratio_min: 0.50
    head_ratio_max: 0.69
  pose:
    yaw_max_degrees: 15
    pitch_max_degrees: 15
    roll_max_degrees: 10
  expression:
    mouth_open_max: 0.4
    smile_max: 0.4
  eyes:
    both_open_min: 0.4
  accessories:
    glasses: "allowed"
    sunglasses: "forbidden"
    hat: "forbidden"
    mask: "forbidden"
  background:
    plainness_max: 600
  blur:
    score_min: 70

notes:
  - "Custom note 1"
  - "Custom note 2"
```

The standard will automatically be available in the UI dropdown and API.

### Settings Configuration

Edit `dv_project/settings.py`:

```python
# Standards Engine Configuration
STANDARDS_DIR = BASE_DIR / "standards"
DEFAULT_STANDARD = "dv"

FEATURE_EXTRACTION_CONFIG = {
    "enable_iris_landmarks": True,
    "enable_blendshapes": True,
    "min_detection_confidence": 0.5,
    "min_tracking_confidence": 0.5,
}

# Legacy DV Photo Constants (still supported)
DV_PHOTO_CONSTANTS = {
    "REQUIRED_WIDTH": 600,
    "REQUIRED_HEIGHT": 600,
    "MAX_FILE_SIZE_KB": 240,
    "HEAD_RATIO_MIN": 0.50,
    "HEAD_RATIO_MAX": 0.69,
    "BACKGROUND_VARIANCE_THRESHOLD": 500,
    "BLUR_THRESHOLD": 80,
    "CORNER_SAMPLE_PERCENT": 0.15,
}
```

### CORS Settings

For production, update CORS settings in `settings.py`:

```python
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = [
    "https://yourdomain.com",
]
```

## Browser Compatibility

### Desktop
- Chrome 90+
- Firefox 88+
- Safari 14+
- Edge 90+

### Mobile
- Chrome for Android
- Safari for iOS (14+)

**Note**: Camera access requires HTTPS in production (or localhost for development).

## Project Structure

```
dv_project/
├── dv_project/
│   ├── settings.py              # Django settings with standards config
│   ├── urls.py                  # Main URL configuration
│   └── wsgi.py
├── dvphoto/
│   ├── feature_extractor.py    # Advanced facial feature analysis
│   ├── validators.py            # Legacy validation logic
│   ├── validators_v2.py         # Standards-based validation
│   ├── standards_engine.py      # Standards loading and evaluation
│   ├── views.py                 # API endpoints (V1 + V2)
│   ├── urls.py                  # App URL routing
│   ├── tests.py                 # Legacy unit tests
│   ├── tests_standards.py       # Standards engine tests
│   └── templates/
│       └── dvphoto/
│           └── capture.html     # Frontend with Face Landmarker
├── standards/                   # YAML standard definitions
│   ├── dv.yaml                 # US Diversity Visa
│   ├── us_passport.yaml        # US Passport
│   └── test_relaxed.yaml       # Testing standard
├── media/                       # Uploaded files (gitignored)
├── staticfiles/                 # Collected static files
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── start.sh                     # Quick start with QR code
└── README.md
```

## Known Issues & Notes

1. **MediaPipe Python Package**: Not available for all platforms (e.g., Python 3.14, some ARM architectures). The backend uses OpenCV Haar Cascades as a fallback for face detection.

2. **Face Detection Accuracy**: OpenCV Haar cascades work well for frontal faces with good lighting but may be less accurate than MediaPipe for varied poses.

3. **HTTPS Requirement**: Camera access requires HTTPS in production. Use ngrok or similar for testing on mobile devices:
   ```bash
   ngrok http 8000
   ```

4. **Background Check**: The background plainness check is a heuristic based on corner variance and may need tuning for different lighting conditions.

## Troubleshooting

### Camera not working
- Ensure HTTPS (or localhost) - **Required for camera access on mobile devices**
- Check browser permissions
- Try a different browser
- For mobile testing: Use the QR code generated by `./start.sh` or access via your local IP
- If camera flip doesn't work, your device may only have one camera

### Face not detected
- Ensure good lighting
- Face the camera directly
- Remove glasses/hats that may obscure face
- Ensure plain background

### Photo too large
- The frontend compresses to JPEG at 95% quality
- Backend finalize endpoint can further compress
- Reduce image resolution if needed

### Tests failing
- Ensure virtual environment is activated
- Check that all dependencies are installed
- Haar cascade detection may fail on synthetic test images (this is expected)

## Production Deployment

For production deployment:

1. **Set DEBUG=False** in settings.py
2. **Configure ALLOWED_HOSTS** with your domain
3. **Set up proper database** (PostgreSQL recommended)
4. **Configure static files** serving (WhiteNoise, nginx, or CDN)
5. **Set up HTTPS** (Let's Encrypt, AWS ACM, etc.)
6. **Configure CORS** properly
7. **Use environment variables** for secrets
8. **Set up proper logging**
9. **Configure file upload limits** in web server

## License

This project is provided as-is for educational and personal use.

## Contributing

This is a standalone implementation based on the specification. Feel free to fork and modify as needed.

## Support

For issues or questions:
1. Check the troubleshooting section
2. Review Django and OpenCV documentation
3. Check browser console for JavaScript errors
4. Review Django logs for backend errors

---

**Important**: This application helps create compliant photos but does not guarantee acceptance. Always verify your photo meets the official U.S. Diversity Visa program requirements before submission.

