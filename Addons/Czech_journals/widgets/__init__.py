import sysconfig

# Category Metadata
ICON = "icons/category.svg"
BACKGROUND = "light-blue"

import os

# 1. Get path to THIS file (Addons/Czech_journals/widgets/__init__.py)
WIDGETS_DIR = os.path.dirname(__file__)

# 2. Go up 3 levels to find the Root folder
# (widgets -> Czech_journals -> Addons -> Root)
DEVELOP_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, '..', '..', '..'))

# 3. Define the help path variable
WIDGET_HELP_PATH = (
    # This points to doc/_build/html/index.html
    ("{}/doc/_build/html/index.html".format(DEVELOP_ROOT), None),
)