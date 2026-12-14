"""Subprocess entry point kept outside the eagerly imported Newton package."""
import sys

if __name__ == '__main__' and len(sys.argv) == 3:
    from Apply_Interval_Newton_Method.bounded_analysis import _worker
    _worker(sys.argv[1], sys.argv[2])
