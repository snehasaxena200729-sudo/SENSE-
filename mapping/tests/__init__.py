import os
import tempfile

# The tests use Sneha's home_plan.json as it is in git: a map saved on this computer's
# dashboard (mapping/home_layout.json, which can move things) must not change them.
# Tests about saved maps point SENSE_HOME_LAYOUT at their own temporary file.
os.environ.setdefault("SENSE_HOME_LAYOUT", os.path.join(tempfile.gettempdir(), "sense-tests-no-home-layout.json"))
