"""On-board UI smoke test. No camera, no visitor data."""
from unittest.mock import patch
import numpy as np
from metrics import Monitor
import ui
import glass

stats = Monitor()
rgb = np.full((196,238,3), [13,29,57], np.uint8)
with patch('PIL.ImageFilter.GaussianBlur', side_effect=AssertionError('frame blur')):
    for i in range(5):
        home = ui.HOME.copy()
        ui.overlay(home,-1,False,stats,True,None,i)
        for frame in (home,ui.dashboard(stats,True),ui.leave(),ui.waiting(i)):
            assert frame.size == (480,320) and frame.mode == 'RGB'
    for _ in range(12):
        im = ui.stereo(0,False,([rgb,rgb],True))
        ui.overlay(im,0,False,stats,True,None)
        assert im.getpixel((100,101)) == (13,29,57)
        assert im.getpixel((301,102)) == (13,29,57)
    assert ui.layout(0,0,False) is ui.layout(0,0,False)
    assert glass._wall.cache_info().misses == int(glass.ENABLED)
print('PASS glass',glass.ENABLED,'static cache and unfiltered video')
