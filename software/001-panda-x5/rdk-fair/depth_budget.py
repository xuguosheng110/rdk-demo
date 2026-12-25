"""Share the X5 BPU across local ROS domains without sharing any images."""
import fcntl
import os
from pathlib import Path


def _lease():
    # The desktop and serial login share the same per-user runtime directory.
    # Keep the inode; the kernel drops the lock even on unclean process exit.
    directory = Path('/run/user') / str(os.getuid())
    if not directory.is_dir():
        directory = Path.home()
    return (directory / '.rdk-fair-pose.lock').open('a')


def reserve_pose():
    lease = _lease()
    fcntl.flock(lease, fcntl.LOCK_SH)
    return lease


class DepthFeed:
    """Pass original stamped pairs, dropping before inference under contention."""
    def __init__(self, node, image_type):
        self.lease = _lease()
        self.shared = False
        self.skip = False
        self.pub = node.create_publisher(image_type, '/fair/stereo_input', 1)
        self.sub = node.create_subscription(image_type, '/image_combine_raw',
                                            self.forward, 1, raw=True)

    def forward(self, data):
        if not self.pub.get_subscription_count():
            return
        try:
            fcntl.flock(self.lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            shared = True
        else:
            fcntl.flock(self.lease, fcntl.LOCK_UN)
            shared = False
        if self.shared != shared:
            self.shared = shared
            self.skip = False
            print('depth input:', 'shared 1/2' if shared else 'full', flush=True)
        if not shared or not self.skip:
            self.pub.publish(data)
        self.skip = shared and not self.skip

    def close(self):
        self.lease.close()
