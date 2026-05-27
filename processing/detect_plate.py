import cv2
import numpy as np


def _score_candidate(contour) -> float:
    perimeter = cv2.arcLength(contour, True)
    approx = cv2.approxPolyDP(contour, 0.03 * perimeter, True)
    if len(approx) != 4:
        return -1.0
    x, y, w, h = cv2.boundingRect(approx)
    if h == 0:
        return -1.0
    area = w * h
    ratio = w / float(h)
    if area < 1000 or ratio < 2.0 or ratio > 6.5:
        return -1.0
    rectangularity = cv2.contourArea(contour) / max(area, 1)
    return area * rectangularity


def detect_plate_region(image, binary):
    edges = cv2.Canny(binary, 80, 200)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=100, minLineLength=40, maxLineGap=10)
    if lines is not None:
        for line in lines[:20]:
            x1, y1, x2, y2 = line[0]
            cv2.line(edges, (x1, y1), (x2, y2), 255, 1)

    contours, _ = cv2.findContours(edges, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:25]

    best = None
    best_score = -1.0
    for contour in contours:
        score = _score_candidate(contour)
        if score > best_score:
            best_score = score
            best = contour

    if best is None:
        return None, None

    x, y, w, h = cv2.boundingRect(best)
    pad_x = int(w * 0.08)
    pad_y = int(h * 0.20)
    x0 = max(0, x - pad_x)
    y0 = max(0, y - pad_y)
    x1 = min(image.shape[1], x + w + pad_x)
    y1 = min(image.shape[0], y + h + pad_y)
    plate = image[y0:y1, x0:x1]
    return plate, (x0, y0, x1, y1)
