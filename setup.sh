#!/bin/bash
# Installs what the tracker needs, downloads the face models, and starts it on boot.
set -e
cd "$(dirname "$0")"

echo "== 1/3 Installing packages (takes a few minutes) =="
sudo apt-get update
sudo apt-get install -y python3-opencv python3-flask python3-numpy python3-gpiozero python3-picamera2

echo "== 2/3 Downloading face models =="
mkdir -p models faces data
Z=https://github.com/opencv/opencv_zoo/raw/main/models
for f in face_detection_yunet/face_detection_yunet_2023mar.onnx \
         face_recognition_sface/face_recognition_sface_2021dec.onnx; do
  out="models/$(basename "$f")"
  if [ ! -s "$out" ] || [ "$(head -c 7 "$out")" = "version" ]; then
    curl -fL --retry 3 -o "$out" "$Z/$f"
  fi
  if [ "$(head -c 7 "$out")" = "version" ]; then
    echo "Download of $out failed (got a placeholder file). Try running setup.sh again."; exit 1
  fi
done
python3 -c "
import cv2
v = tuple(int(x) for x in cv2.__version__.split('.')[:2])
print('OpenCV', cv2.__version__, 'ready' if v >= (4, 8) else 'is too old for face recognition (needs 4.8+). Tracking still works.')"

echo "== 3/3 Starting the tracker (and on every boot) =="
sed -e "s|__DIR__|$PWD|g" -e "s|__USER__|$USER|g" bathroom-tracker.service \
  | sudo tee /etc/systemd/system/bathroom-tracker.service > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable bathroom-tracker
sudo systemctl restart bathroom-tracker
sleep 5
sudo systemctl --no-pager --lines=8 status bathroom-tracker || true
echo
echo "Done! On your phone or laptop (same Wi-Fi), open:  http://$(hostname).local:5000"
