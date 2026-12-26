"""``python -m prooftrail [--config config.toml]``: the API server in one process (K-119)."""

import sys

from prooftrail.api.server import main

sys.exit(main())
