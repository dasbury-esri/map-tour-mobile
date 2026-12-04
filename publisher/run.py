"""Run the publisher from a checkout without installing it:

    python3 publisher/run.py maptour walk.gpx --photos photos/ --out build-walk/
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from maptour_publisher.cli import main  # noqa: E402

sys.exit(main())
