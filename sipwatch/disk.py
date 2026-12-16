"""Disk health without root: mount options, a write test (only on our own folders), free space, recent kernel
I/O errors. The external disk with the owner's files is never written to (write_test: false)."""

import os
import re
import shutil
import subprocess
import tempfile

IO_PAT = re.compile(r"I/O error|EXT4-fs error|exFAT-fs \(.*\): error|remount.*read-only|Buffer I/O|disk.*offline|"
                    r"usb .* disconnect|nfs: server .* not responding", re.I)   # nfs: the data image lives on the Ubuntu server


def mount_options(path, mounts_text=None):
    """Options of the mount point that contains `path` (longest matching mount point)."""
    if mounts_text is None:
        try:
            mounts_text = open("/proc/mounts").read()
        except OSError:
            return None
    best, opts = "", None
    rp = os.path.realpath(path) if os.name == "posix" else path
    for line in mounts_text.splitlines():
        f = line.split()
        if len(f) >= 4 and (rp == f[1] or rp.startswith(f[1].rstrip("/") + "/")) and len(f[1]) > len(best):
            best, opts = f[1], f[3].split(",")
    return opts


def is_read_only(opts):
    """'ro', or ext4's 'emergency_ro' (shown as rw,...,emergency_ro after an error - the 28 Nov failure)."""
    return bool(opts) and ("ro" in opts or "emergency_ro" in opts)


def io_errors(dmesg_text, uptime_s, window_s=86400):
    """Kernel lines matching IO_PAT with a [seconds-since-boot] stamp inside the last window_s."""
    hits = []
    for line in dmesg_text.splitlines():
        m = re.match(r"\[\s*([\d.]+)\]", line)
        if m and uptime_s - float(m.group(1)) <= window_s and IO_PAT.search(line):
            hits.append(line.strip())
    return hits


def is_mounted(point, mounts_text):
    """True if `point` is a mount point in /proc/mounts text."""
    return any(len(f) >= 2 and f[1] == point.rstrip("/") for f in (l.split() for l in mounts_text.splitlines()))


def remount(items, mounts_text=None, exists=os.path.exists, run=subprocess.run):
    """After a replug: for each {mount, image}, if the mount point is not mounted but its image file is back (reading the
    path wakes the disk's automount), run `sudo -n mount <point>`. sudo -n never prompts; the Pi's sudoers rule
    /etc/sudoers.d/020_sma-mount allows exactly this command. -> list of (point, ok, message)."""
    if not items:
        return []
    if mounts_text is None:
        try:
            mounts_text = open("/proc/mounts").read()
        except OSError:
            return []
    out = []
    for it in items:
        point, image = it["mount"], it["image"]
        if is_mounted(point, mounts_text) or not exists(image):
            continue
        try:
            r = run(["sudo", "-n", "/usr/bin/mount", point], capture_output=True, text=True, timeout=60)
            ok, msg = r.returncode == 0, (r.stderr or r.stdout or "").strip()[:200]
        except (OSError, subprocess.SubprocessError) as e:
            ok, msg = False, str(e)[:200]
        out.append((point, ok, msg))
    return out


def check(paths):
    """paths: [{path, write_test}] -> list of check dicts for alerts.disk."""
    try:
        dm = subprocess.run(["dmesg"], capture_output=True, text=True, timeout=20).stdout
        up = float(open("/proc/uptime").read().split()[0])
    except (OSError, subprocess.SubprocessError, ValueError):
        dm, up = "", 0.0
    out = []
    for p in paths:
        path = os.path.expanduser(p["path"])
        c = {"path": path, "exists": os.path.isdir(path)}
        if c["exists"]:
            opts = mount_options(path) or []
            c["read_only"] = is_read_only(opts)
            if p.get("write_test") and not c["read_only"]:
                try:
                    with tempfile.NamedTemporaryFile(dir=path, prefix=".sipwatch-", delete=True) as fh:
                        fh.write(b"ok")
                        fh.flush()
                        os.fsync(fh.fileno())
                    c["writable"] = True
                except OSError:
                    c["writable"] = False
            try:
                u = shutil.disk_usage(path)
                c["free_share"] = u.free / u.total
            except OSError:
                c["exists"] = False
        out.append(c)
    hits = io_errors(dm, up) if dm else []
    if hits:
        out.append({"path": "kernel log", "exists": True, "io_errors": len(hits), "io_last": hits[-1]})
    return out
