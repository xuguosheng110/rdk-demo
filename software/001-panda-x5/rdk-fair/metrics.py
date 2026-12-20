"""Read-only X5 telemetry. Units follow the board's hrut_somstatus and Linux procfs."""
from pathlib import Path
from types import SimpleNamespace as NS
import time

def read(path):
    try:return Path(path).read_text().strip()
    except OSError:return ''

def scaled(path,divisor=1):
    try:return int(read(path))/divisor
    except ValueError:return None

def usage(previous,current):
    if not previous or not current:return None
    total=current[0]-previous[0]
    if total<=0:return None
    return max(0.,min(100.,100*(1-(current[1]-previous[1])/total)))

class Monitor:
    def __init__(self):
        self.pvt=next((p for p in Path('/sys/class/hwmon').glob('hwmon*')
                       if read(p/'name')=='pvt'),None)
        self.cpu=None
        self.next=0
        self.fps=None
        self.frames=0
        self.since=time.monotonic()
        self.sample(self.since)

    def sample(self,t):
        if t<self.next:return False
        self.next=t+1
        if t>self.since:
            self.fps=self.frames/(t-self.since) if self.frames else None
            self.since=t
            self.frames=0
        try:
            ticks=list(map(int,read('/proc/stat').splitlines()[0].split()[1:9]))
            current=(sum(ticks),ticks[3]+ticks[4])
        except (IndexError,ValueError):current=None
        cpu=usage(self.cpu,current)
        self.cpu=current
        self.used=self.total=ddr=None
        try:
            mem={v[0]:int(v[1]) for row in read('/proc/meminfo').splitlines()
                 if (v:=row.split()) and v[0] in ('MemTotal:','MemAvailable:')}
            self.total=mem['MemTotal:']/1048576
            self.used=self.total-mem['MemAvailable:']/1048576
            ddr=100*self.used/self.total
        except (KeyError,IndexError,ValueError,ZeroDivisionError):pass
        def temperature(n):
            return scaled(self.pvt/f'temp{n}_input',1000) if self.pvt else None
        self.bpu=NS(load=scaled('/sys/devices/system/bpu/bpu0/ratio'),temp=temperature(2),
                    freq=scaled('/sys/class/devfreq/3a000000.bpu/cur_freq',1000000))
        self.cpu_info=NS(load=cpu,temp=temperature(3),
                    freq=scaled('/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq',1000))
        self.ddr=NS(load=ddr,temp=temperature(1),
                    freq=scaled('/sys/class/devfreq/soc:ddrc-freq/cur_freq',1000000))
        return True
