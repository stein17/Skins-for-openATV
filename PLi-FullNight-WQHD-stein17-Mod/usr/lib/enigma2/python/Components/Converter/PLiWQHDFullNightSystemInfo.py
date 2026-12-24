# PLi FullNight SystemInfo for openATV. Source: global.CurrentTime
from Components.Converter.Converter import Converter
from Plugins.Extensions.PLiFullNightWQHD import _
from Components.Language import language
import os
import re
from glob import glob
from time import monotonic

_cache = {}
_last_cpu = None
_last_disk = None
_sensor = (None, 0, "")


def read(path):
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def size(n):
    for unit in ("MB", "GB", "TB", "PB"):
        if n < 1024 ** 3 or unit == "PB":
            s = "%.1f %s" % (n / 1048576, unit)
            return s.replace(".", ",") if language.getLanguage().startswith("de") else s
        n /= 1024


def capacity(total, available):
    if total <= 0:
        return {}
    free = max(0, min(total, available))
    used = total - free
    band = "Red" if free * 10 <= total else "Yellow" if free * 5 <= total else "Green"
    return dict(Total=size(total), Used=size(used), Free=size(free),
                Bar=round(1000 * used / total), Band=band)


def disk(path):
    try:
        s = os.statvfs(path)
        block = s.f_frsize or s.f_bsize
        return capacity(s.f_blocks * block, s.f_bavail * block)
    except OSError:
        return {}


def ram():
    fields = {}
    for line in read("/proc/meminfo").splitlines():
        p = line.split()
        if len(p) >= 2 and p[1].isdigit():
            fields[p[0].rstrip(":")] = int(p[1]) * 1024
    avail = fields.get("MemAvailable", sum(fields.get(k, 0) for k in ("MemFree", "Buffers", "Cached")))
    return capacity(fields.get("MemTotal", 0), avail)


def cpu():
    global _last_cpu
    p = read("/proc/stat").split()[:9]
    if len(p) < 5 or p[0] != "cpu" or not all(i.isdigit() for i in p[1:]):
        return "–"
    ticks = list(map(int, p[1:])) + [0]
    total, idle = sum(ticks), ticks[3] + ticks[4]
    prev = _last_cpu
    _last_cpu = total, idle
    if prev and total > prev[0]:
        return "%d %%" % max(0, min(100, round(100 * (1 - (idle - prev[1]) / (total - prev[0])))))
    return "–"


def temp(value):
    m = re.search(r"-?\d+(?:\.\d+)?", value)
    if m:
        t = float(m.group())
        if t >= 1000:
            t /= 1000
        if 0 < t <= 150:
            return "%.0f °C" % t
    return ""


def cpu_temp():
    for path in ("/proc/stb/fp/temp_sensor_avs", "/proc/stb/power/avs",
                 "/sys/class/thermal/thermal_zone0/temp"):
        value = temp(read(path))
        if value:
            return value
    m = re.search(r"temperature\s*=\s*(\d+)", read("/proc/hisi/msp/pm_cpu"))
    return temp(m[1]) if m else "–"


def hdd_temp(device):
    # Only check hwmon after completed disk I/O. Never launch hddtemp or scan drives.
    global _last_disk, _sensor
    m = re.fullmatch(r"/dev/(sd[a-z]+|nvme\d+n\d+)p?\d*", device)
    if not m:
        return ""
    base = "/sys/class/block/" + m[1]
    stats = read(base + "/stat").split()
    if len(stats) < 5:
        return ""
    current = (base, stats[0], stats[4])
    old, _last_disk = _last_disk, (current, monotonic())
    now = monotonic()
    if _sensor[0] == base and now - _sensor[1] < 60:
        return _sensor[2]
    if old and now - old[1] < 6 and old[0][0] == base and old[0] != current:
        for folder in glob(base + "/device/hwmon/hwmon*"):
            if read(folder + "/name").strip() in ("drivetemp", "nvme"):
                value = temp(read(folder + "/temp1_input"))
                _sensor = (base, now, value)
                return value
    return ""


def snapshot(simple):
    now = monotonic()
    if simple in _cache and now - _cache[simple][0] < 2.8:
        return _cache[simple][1]
    data = {"Flash": disk("/")}
    if not simple:
        data["RAM"] = ram()
        data["CPU"] = cpu()
        data["Temp"] = cpu_temp()
        up = read("/proc/uptime").split(".")[0]
        if up.isdigit():
            minutes = int(up) // 60
            data["Uptime"] = _("%d d %02d:%02d") % (minutes // 1440, minutes // 60 % 24, minutes % 60)
        # Match actual local mount points. Never report root space as USB or HDD.
        for line in read("/proc/self/mounts").splitlines():
            p = line.split()
            if len(p) < 3 or not p[0].startswith("/dev/") or p[2] in ("autofs", "nfs", "nfs4", "cifs"):
                continue
            if p[1] == "/media/hdd":
                data["HDD"] = disk(p[1])
                t = hdd_temp(p[0])
                if t:
                    data["DriveTemp"] = t
            elif p[1] == "/media/usb":
                data["USB"] = disk(p[1])
    _cache[simple] = now, data
    return data


class PLiWQHDFullNightSystemInfo(Converter):
    range = 1000

    def __init__(self, tokens):
        Converter.__init__(self, tokens)
        self.row, self.field, self.band = (tokens.split(",") + ["", ""])[:3]
        self.simple = self.row == "FlashFree"

    def changed(self, what):
        if not self.suspended or what[0] != self.CHANGED_POLL:
            Converter.changed(self, what)

    def doSuspend(self, suspended):
        if not suspended:
            Converter.changed(self, (self.CHANGED_POLL,))

    def item(self):
        return snapshot(self.simple).get("Flash" if self.simple else self.row, {})

    @property
    def text(self):
        if self.row == "Caption":
            return _(self.field)
        obj = self.item()
        if self.simple:
            return _("Free flash memory") + ": " + obj.get("Free", "–")
        if isinstance(obj, str):
            return obj
        if self.field == "Name":
            return self.row if obj else ""
        return obj.get(self.field, "")

    @property
    def boolean(self):
        obj = self.item()
        return (obj.get("Band", "Green") == self.band) if self.simple else obj.get("Band") == self.band

    @property
    def value(self):
        return self.item().get("Bar", 0)
