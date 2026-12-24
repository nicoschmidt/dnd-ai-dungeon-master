"""Every test runs on configuration it states, never on the developer's own.

Runs before any test module is imported, which matters: importing
`dungeon_master.api.app` builds the application from `Settings` once.
"""

import atexit
import os
import shutil
import tempfile

from dungeon_master.settings import Settings

for name in [n for n in os.environ if n.startswith("DM_")]:
    del os.environ[name]

# Never read the repository's `.env`: it may hold a real API key.
Settings.model_config["env_file"] = None

# Every application a test builds writes journals, saved games and portraits; none
# of them belongs in the developer's own directories.
_written = tempfile.mkdtemp(prefix="dm-test-")
atexit.register(shutil.rmtree, _written, ignore_errors=True)
os.environ["DM_JOURNAL_DIR"] = f"{_written}/journal"
os.environ["DM_SAVES_DIR"] = f"{_written}/saves"
os.environ["DM_PORTRAITS_DIR"] = f"{_written}/portraits"
