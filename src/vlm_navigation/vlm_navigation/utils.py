import re
import numpy as np

def is_valid_bbox(coords):
    xmin, ymin, xmax, ymax = coords
    
    if any(c < 0 or c > 1000 for c in coords):
        return False
        
    if ymax <= ymin or xmax <= xmin:
        return False
        
    return True

def extract_bboxes(response):
    """
    Parses a string response from the VLM to extract bounding box coordinates.
    Returns a sorted list of [xmin, ymin, xmax, ymax] boxes.
    """
    # looks for 4 integers separated by commas, spaces, or brackets
    BOX_PATTERN = re.compile(r'(\d+)(?:,\s*|\s+)(\d+)(?:,\s*|\s+)(\d+)(?:,\s*|\s+)(\d+)') 
    
    bboxes = []
    matches = BOX_PATTERN.findall(response)
    
    for match in matches:
        coords = [int(c) for c in match]
        if is_valid_bbox(coords):
            bboxes.append(coords)

    # Sort by xmin, then by ymin (left-to-right, top-to-bottom)
    bboxes.sort(key=lambda x: (x[0], x[1]))
    return bboxes

def get_center(bbox):
    # Scale 0-1000 coords to 1280x720
    xmin, ymin, xmax, ymax = bbox
    cx = ((xmin + xmax) / 2) * (1280 / 1000)
    cy = ((ymin + ymax) / 2) * (720 / 1000)
    return cx, cy

def get_distance(depth_data, x, y, window_size=5):
    # Ensure coordinates are within image bounds
    h, w = depth_data.shape
    x_start = max(0, int(x - window_size))
    x_end = min(w, int(x + window_size))
    y_start = max(0, int(y - window_size))
    y_end = min(h, int(y + window_size))

    # Crop the 'Neighborhood' around the point
    region = depth_data[y_start:y_end, x_start:x_end]

    # Filter out non-finite values (Inf/NaN)
    mask = np.isfinite(region)
    valid_points = region[mask]

    if valid_points.size > 0:
        return np.median(valid_points)
    else:
        return float('inf')

def get_angle(center_x, width=1280, f_x=1466):
    pixel_offset = center_x - width / 2
    angle_rad = -np.arctan(pixel_offset / f_x)
    return angle_rad

