"""Small deterministic checks. No images, display or ROS session required."""
import numpy as np
from depth_filter import DepthStabilizer


def test_depth():
    s = DepthStabilizer()
    bg = np.full((40, 64), 1500, np.uint16)
    luma = np.full(bg.shape, 100, np.uint8)
    fg = bg.copy()
    fg[:, 16:32] = 500
    bright = luma.copy()
    bright[:, 16:32] = 200

    def feed(i, z, y=luma):
        return s.apply(z, y, i * 66666666)

    for i in range(5):
        assert np.all(feed(i, bg) == 1500)
    # A one-frame false depth with stationary luma should disappear.
    assert feed(5, fg)[20,20] == 1500
    assert feed(6, bg)[20,20] == 1500
    # A moving, visible object should appear and disappear immediately.
    assert feed(7, fg, bright)[20,20] == 500
    assert feed(8, bg)[20,20] == 1500
    # A persistent change without a luma cue should pass on frame two.
    assert feed(9, fg)[20,20] == 1500
    assert feed(10, fg)[20,20] == 500
    holes = fg.copy()
    holes[7,8] = 0
    holes[8,8] = 65535
    assert np.all(feed(11, holes)[7:9,8] == [0,65535])
    assert np.all(feed(12, bg)[7:9,8] == 1500)
    assert feed(15, bg)[20,20] == 1500
    # A viewer resize may re-render the very same sensor frame.
    assert feed(15, fg[:20], bright[:20]).shape == (20,64)
    assert feed(16, bg, None)[20,20] == 1500


if __name__ == '__main__':
    test_depth()
    print('PASS depth stability, motion, invalid pixels, time gap and resize')
