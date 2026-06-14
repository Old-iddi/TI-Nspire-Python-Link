#!/usr/bin/env python3
"""
TI-Nspire Python Link - Main entry point
"""
import sys
import os

# Enable debug logging if DEBUG environment variable is set
if os.getenv('DEBUG'):
    import link.debug_config

from link.gui import main

if __name__ == "__main__":
    main()

