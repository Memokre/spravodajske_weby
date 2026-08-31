from setuptools import setup, find_packages
import os

NAME = "Orange3-Czech-Journals"
VERSION = "0.1.0"

DESCRIPTION = "Czech Journals Add-on: A comprehensive toolset for researchers working with Czech media archives. Includes automated scrapers for iDnes, Seznam Zprávy, and Novinky, plus a specialized Corpus Cleaner with Stanza lemmatization, POS filtering, and Unicode sanitization."

# Runtime dependencies
INSTALL_REQUIRES = [
    'Orange3',
    'Orange3-Text',
    'requests',
    'beautifulsoup4',
    'pandas',
    'numpy',
    'playwright',
    'playwright-stealth',
    'tenacity',
    'dateparser',
    'feedparser',
    'PyQt5',
    'PyQtWebEngine',
    'AnyQt',
    'lxml',
    'html5lib',
    'stanza',
    'torch==2.8.0',
    'transformers',
    'huggingface_hub',
    'gensim',
    'tomotopy',
    'ufal.nametag'
]

ENTRY_POINTS = {
    # Register the add-on with Orange
    'orange3.addon': (
        'czech_journals = Addons.Czech_journals',
    ),
    # Register the widget category in the Orange Canvas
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
        description=DESCRIPTION,  # The content from package.md is now here
        packages=find_packages(),
        include_package_data=True,
        package_data={
            "Addons.Czech_journals.widgets": ["icons/*.svg", "icons/*.png"],
        },
        install_requires=INSTALL_REQUIRES,
        entry_points=ENTRY_POINTS,
        zip_safe=False,
    )
    