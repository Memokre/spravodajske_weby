import os

ICON = "icons/category.svg"
BACKGROUND = "light-blue"

WIDGETS_DIR = os.path.dirname(os.path.abspath(__file__))
PACKAGE_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, ".."))
DEVELOP_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, "..", "..", ".."))

WIDGET_HELP_PATH = (
    ("{}/doc/_build/html/index.html".format(DEVELOP_ROOT), None),
    ("{}/doc/html/index.html".format(PACKAGE_ROOT), None),
)