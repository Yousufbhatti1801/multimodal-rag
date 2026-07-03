"""Enable ``python -m insurance_pipeline.ingestion``."""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
