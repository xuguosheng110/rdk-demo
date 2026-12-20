"""Causal depth stabilizer for the LCD. Input and published ROS depth stay untouched."""
import cv2 as cv
import numpy as np


class DepthStabilizer:
    def __init__(self):
        self.stamp = None
        self.smooth = self.last = self.older = self.y = None

    def apply(self, z, y, stamp):
        """Use depth and the matched, rectified left luma plane at display size."""
        if self.stamp == stamp and self.smooth.shape == z.shape:
            return self.smooth
        cur = cv.medianBlur(z, 3)
        bad = (z == 0) | (z == 65535)
        # Never turn holes into seemingly valid measurements.
        np.copyto(cur, z, where=bad | (cur == 0) | (cur == 65535))
        if (self.stamp is None or not 0 < stamp - self.stamp < 180000000
                or cur.shape != self.smooth.shape or y is None or self.y is None):
            self.smooth = self.last = self.older = cur
        else:
            # Reject a single-frame excursion. No look-ahead or buffering.
            lo = cv.min(self.last, self.older)
            hi = cv.max(self.last, self.older)
            mid = cv.max(lo, cv.min(cur, hi))
            # Weight the running average towards history only in static regions.
            out = cv.addWeighted(self.smooth, .70, mid, .30, 0)
            change = cv.blur(cv.absdiff(y, self.y), (7, 7))
            moving = cv.dilate(change, None, iterations=2) > 9
            # A sustained depth step must also pass in textureless areas.
            step = cv.absdiff(mid, self.smooth) > cv.multiply(self.smooth, .18)
            reset = moving | step | bad | (self.smooth == 0) | (self.smooth == 65535)
            np.copyto(out, cur, where=reset)
            self.older = self.last.copy()
            np.copyto(self.older, cur, where=reset)
            self.last = cur
            self.smooth = out
        self.stamp = stamp
        self.y = None if y is None else y.copy()
        return self.smooth
