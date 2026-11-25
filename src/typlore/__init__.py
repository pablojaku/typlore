"""typlore's checker, builder and review tools: the Python half of typlore.

Every command imports this package first, so a Python older than 3.11 (such as macOS's
/usr/bin/python3, 3.9) stops here with a FAIL line instead of a traceback. Keep this file
valid on Python 3.9.
"""
import sys

if sys.version_info < (3, 11):
    print(f"FAIL: typlore needs Python 3.11 or newer; {sys.executable} is {sys.version.split()[0]}")
    sys.exit(1)
