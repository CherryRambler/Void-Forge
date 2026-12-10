import os
import sys
from pathlib import Path

# Point the app at a test database BEFORE importing it.
#   TEST_DATABASE_URL=mysql+asyncmy://user:pass@localhost/void_forge_test pytest
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", "sqlite+aiosqlite:///./test_void_forge.db"
)
os.environ["ADMIN_API_KEY"] = "test-admin-key"
os.environ.pop("RENDER_EXTERNAL_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
