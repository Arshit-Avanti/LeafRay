"""Generate packed static test inputs with ag02 Python. Never downloads media."""
import hashlib
from pathlib import Path

import cv2
import numpy as np


if __name__ == '__main__':
    root = Path(r'D:\LeafRayData\temp\v12-matte')
    png = (root / 'astronaut.png').read_bytes()
    if hashlib.sha256(png).hexdigest() != '88431cd9653ccd539741b555fb0a46b61558b301d4110412b5bc28b5e3ea6cb5':
        raise ValueError('Expected scikit-image v0.24.0 NASA fixture')
    image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    rgb = cv2.resize(image[:288, :], (640, 360))[:, :, ::-1]
    behind = np.zeros((360, 640, 4), np.uint8)
    cv2.putText(behind, 'ORBIT', (40, 194), cv2.FONT_HERSHEY_DUPLEX, 6, (250, 200, 50, 255), 10)
    for name, buffer in [('rgb', rgb), ('bg', behind)]:
        path = root / name
        expected = buffer.tobytes() * 4
        if path.exists() and path.read_bytes() == expected:
            continue
        with path.open('xb') as output:
            output.write(expected)
