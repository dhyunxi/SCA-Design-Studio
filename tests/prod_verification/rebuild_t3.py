"""Rebuild the final T3 source set in a new process and directory. No API calls."""
from rebuild_t2 import main

if __name__ == '__main__':
    raise SystemExit(main(case_id='T3'))
