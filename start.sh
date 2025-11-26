#!/bin/bash
# Quick start script for DV Photo Validator

set -e

echo "🚀 Starting DV Photo Validator..."
echo ""

# Check if venv exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found. Please run setup first:"
    echo "   python3 -m venv venv"
    echo "   source venv/bin/activate"
    echo "   pip install -r requirements.txt"
    exit 1
fi

# Activate virtual environment
source venv/bin/activate

# Run migrations if needed
echo "📦 Running migrations..."
python manage.py migrate --no-input

# Detect local IP address
get_local_ip() {
    # Try multiple methods to get local IP
    if command -v ipconfig &> /dev/null; then
        # macOS
        LOCAL_IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo "")
    elif command -v hostname &> /dev/null; then
        # Linux/Unix
        LOCAL_IP=$(hostname -I 2>/dev/null | awk '{print $1}')
    fi
    
    # Fallback: parse ifconfig
    if [ -z "$LOCAL_IP" ]; then
        LOCAL_IP=$(ifconfig 2>/dev/null | grep "inet " | grep -v 127.0.0.1 | awk '{print $2}' | head -n1)
    fi
    
    # Final fallback
    if [ -z "$LOCAL_IP" ]; then
        LOCAL_IP="localhost"
    fi
    
    echo "$LOCAL_IP"
}

LOCAL_IP=$(get_local_ip)
CAPTURE_URL="http://${LOCAL_IP}:8000/capture/"

echo ""
echo "✅ Starting development server on 0.0.0.0:8000..."
echo ""
echo "📱 Network IP detected: ${LOCAL_IP}"
echo ""
echo "📸 Access the photo capture interface at:"
echo "   http://localhost:8000/capture/ (local)"
echo "   http://${LOCAL_IP}:8000/capture/ (network)"
echo ""

# Generate QR code for easy mobile access
if [ "$LOCAL_IP" != "localhost" ]; then
    echo "📱 Scan QR code to open on mobile:"
    echo ""
    python -c "
import qrcode
import sys

url = '${CAPTURE_URL}'
qr = qrcode.QRCode(border=1)
qr.add_data(url)
qr.make()
qr.print_ascii(invert=True)
print()
print(f'QR Code URL: {url}')
" 2>/dev/null || echo "   ⚠️  Install qrcode for QR code display: pip install qrcode[pil]"
    echo ""
fi

echo "🔌 API endpoints:"
echo "   http://${LOCAL_IP}:8000/api/dv/validate/"
echo "   http://${LOCAL_IP}:8000/api/dv/finalize/"
echo ""
echo "💡 Tip: Make sure your mobile device is on the same WiFi network"
echo "🛑 Press Ctrl+C to stop the server"
echo ""

# Start server
python manage.py runserver 0.0.0.0:8000

