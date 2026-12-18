"""Transparent demo vision inspection. Uses OpenCV when installed; this is NOT a trained AI model."""
from pathlib import Path
try:
    import cv2
    import numpy as np
except ImportError:
    cv2=None; np=None

def inspect_image(path):
    if cv2 is None: return {'available':False,'method':'SIMULATION','result':'REVIEW','score':None,'notes':'Install opencv-python and numpy for image feature analysis.'}
    image=cv2.imread(str(path))
    if image is None: return {'available':True,'method':'OPENCV_HEURISTIC','result':'REVIEW','score':None,'notes':'Image could not be decoded.'}
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    edges=cv2.Canny(gray,70,150)
    edge_ratio=float(np.count_nonzero(edges))/edges.size
    # Heuristic only: flag unusual image texture for operator review, not a validated defect classifier.
    result='REVIEW' if edge_ratio < .015 or edge_ratio > .28 else 'PASS'
    return {'available':True,'method':'OPENCV_HEURISTIC','result':result,'score':round(edge_ratio,4),'notes':'Edge-density heuristic only; not a trained or validated AI model.'}
