#!/usr/bin/env python3
"""Repo-root launcher — the implementation lives in free_external_brain/brain.py."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from free_external_brain.brain import main

if __name__ == "__main__":
    main()
