"""Small wrapper for peak RSS collection across platforms."""
import time


def peak_rss_kb():
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except Exception:
        # Fall back to psutil when resource is unavailable
        try:
            import psutil
            p = psutil.Process()
            return int(p.memory_info().rss / 1024)
        except Exception:
            return -1


def now_ts():
    return time.time()
