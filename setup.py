from setuptools import setup, find_packages

NAME = "Orange3-Czech-Journals"
VERSION = "0.1.0"
DESCRIPTION = "Czech Journals scraping and analysis add-on for Orange3"

# Runtime dependencies
INSTALL_REQUIRES = [
    'Orange3',
    'Orange3-Text',       # Required for Bag of Words/Corpus
    'requests',
    'beautifulsoup4',
    'pandas',
    'playwright',         # Required for Scraper
    'playwright-stealth', # Required for Stealth
    'tenacity',           # Required for Retries
    'dateparser',
     'feedparser',
    'PyQt5',              # The main GUI library for Orange3
    'PyQtWebEngine',      # Needed for web components (Playwright might use this)
    'AnyQt',       
    'lxml',      # Added for fast parsing
    'html5lib',# The Qt abstraction layer Orange uses
    'stanza',
    'torch==2.8.0'
    # ------------------------------
]

ENTRY_POINTS = {
    # Register the add-on with Orange
    'orange3.addon': (
        'czech_journals = Addons.Czech_journals',
    ),
    # Register the widget category in the Orange Canvas
    # Syntax: Category Name = path.to.widgets.package
    'orange.widgets': (
        'Czech Journals = Addons.Czech_journals.widgets',
    ),
    'orange.canvas.help': (
        'html-index = Addons.Czech_journals.widgets:WIDGET_HELP_PATH',
    ),
}

if __name__ == '__main__':
    setup(
        name=NAME,
        version=VERSION,
        description=DESCRIPTION,
        # Automatically find packages under the 'Addons' folder
        packages=find_packages(),
        # CRITICAL: Include non-python files (like icons) found in the package
        include_package_data=True,
        package_data={
            "Addons.Czech_journals.widgets": ["icons/*.svg", "icons/*.png"],
        },
        install_requires=INSTALL_REQUIRES,
        entry_points=ENTRY_POINTS,
        # namespace_packages has been removed to fix the install error
        zip_safe=False,
    )