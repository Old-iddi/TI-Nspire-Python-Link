#!/usr/bin/env python3
"""
TI-Nspire Python Link - Main entry point
"""
import sys
import os

# Enable debug logging if DEBUG environment variable is set
if os.getenv('DEBUG'):
    import link.debug_config

# A standalone build has no separate Python interpreter: the clipboard helper
# process (see link/clipboard.py) runs the application itself with this flag.
if len(sys.argv) > 1 and sys.argv[1] == '--clipboard-helper':
    from link.clipboard import _detached_copy_main
    del sys.argv[1]
    _detached_copy_main()
    sys.exit()

from link.gui import main

if __name__ == "__main__":
    main()

