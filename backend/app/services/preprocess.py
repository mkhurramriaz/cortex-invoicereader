"""OpenCV preprocessing. Light touch for the vision LLM; stronger binarisation for classic OCR."""
import cv2
import numpy as np

MIN_WIDTH = 1200   # upscale tiny scans
MAX_SIDE = 2600    # downscale huge photos (keeps API payload sane)


def _decode(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image")
    return img


def _resize(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    if w < MIN_WIDTH:
        scale = MIN_WIDTH / w
        return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    if max(h, w) > MAX_SIDE:
        scale = MAX_SIDE / max(h, w)
        return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return img


def _deskew_angle(gray: np.ndarray) -> float:
    inv = cv2.bitwise_not(gray)
    thr = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thr > 0))
    if len(coords) < 500:
        return 0.0
    angle = cv2.minAreaRect(coords)[-1]
    angle = -angle if angle < 45 else 90 - angle
    return angle if 0.5 < abs(angle) <= 10 else 0.0


def _rotate(img: np.ndarray, angle: float) -> np.ndarray:
    if angle == 0.0:
        return img
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def preprocess_image_bytes(data: bytes) -> bytes:
    """Resize, deskew, denoise, boost contrast. Returns JPEG bytes (colour kept for the LLM)."""
    img = _resize(_decode(data))
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    img = _rotate(img, _deskew_angle(gray))
    img = cv2.fastNlMeansDenoisingColored(img, None, 5, 5, 7, 21)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
    img = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("Could not encode image")
    return buf.tobytes()


def preprocess_for_tesseract(data: bytes) -> np.ndarray:
    """Binarised grayscale for the classic-OCR fallback (add pytesseract on Day 2/3 if needed)."""
    img = _resize(_decode(data))
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = _rotate(gray, _deskew_angle(gray))
    gray = cv2.medianBlur(gray, 3)
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
