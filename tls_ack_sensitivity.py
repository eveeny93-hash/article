#!/usr/bin/env python3
"""TLS counter audit wrapper. ACK shares are scenarios, not measurements."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.tls_counter_audit import main

if __name__ == "__main__":
    raise SystemExit(main())
