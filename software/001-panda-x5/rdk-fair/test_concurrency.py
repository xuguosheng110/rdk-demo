"""On-board deterministic late reply and restart regression. No camera needed."""
from types import SimpleNamespace as NS
from threading import Condition, Timer
import time
import numpy as np
from tros_pose import Pose


def test_slow_reply():
    det = Pose.__new__(Pose)
    det.cv = Condition()
    det.wanted = None
    det.output = {}
    det.ready = True
    det.last_ok = time.monotonic()
    det.seq = det.retry = 0
    det.exiting = []
    det.procs = [NS(poll=lambda: None)] * 4
    stamp = time.time_ns()
    reply = NS(header=NS(stamp=NS(sec=stamp//10**9, nanosec=stamp%10**9), frame_id='1'), targets=[])

    def publish(image):
        wrong = NS(header=NS(stamp=reply.header.stamp, frame_id='0'))
        det.receive('static', wrong)
        det.receive('static', NS(header=NS(stamp=NS(sec=0, nanosec=0), frame_id='1')))
        assert not det.output
        Timer(.215, det.receive, args=('static', reply)).start()

    det.pub = NS(publish=publish, get_subscription_count=lambda: 2)
    result = det.infer(np.zeros((672, 544), np.uint8), stamp, 0, True)
    assert result[0] is reply, 'a valid 215 ms matching reply was dropped'
    det.receive('static', reply)
    assert not det.output and det.wanted is None
    det.procs.clear()
    det.stop()
    assert not det.ready and det.wanted is None
    det.retry = time.monotonic()+1
    det.run(np.zeros((672, 544), np.uint8), stamp+1, render=False)
    assert not det.fresh and not det.intent


def test_depth_admission():
    from depth_budget import DepthFeed, reserve_pose
    sent = []
    node = NS(create_publisher=lambda *a: NS(publish=sent.append, get_subscription_count=lambda: 1),
              create_subscription=lambda *a, **kw: None)
    feed = DepthFeed(node, None)
    try:
        feed.forward(0)
        with reserve_pose():
            with reserve_pose():
                feed.forward(1)
                feed.forward(2)
            feed.forward(3)
            feed.forward(4)
        feed.forward(5)
        feed.forward(6)
        assert sent == [0, 1, 3, 5, 6]
    finally:
        feed.close()


if __name__ == '__main__':
    test_depth_admission()
    test_slow_reply()
    print('PASS slow reply, stale frame rejection and restart')
