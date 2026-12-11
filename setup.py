from setuptools import setup, find_packages

NAME = "Orange3-Czech-Journals"
VERSION = "0.2.0"

DESCRIPTION = "Czech Journals Add-on for Orange3: Czech news scraping, SQLite archive export, lemmatization, corpus cleaning, NER, sentiment and topic modeling, filtering, and corpus visualizations."

INSTALL_REQUIRES = [
    "Orange3",
    "Orange3-Text",
    "AnyQt",
    "requests",
    "beautifulsoup4",
    "pandas",
    "numpy",
    "tenacity",
    "dateparser",
    "feedparser",
    "lxml",
    "html5lib",
    "scikit-learn",
    "scipy",
]

SCRAPE_REQUIRES = [
    "playwright",
    "playwright-stealth",
]

NLP_REQUIRES = [
    "stanza",
    "torch",
    "transformers",
    "huggingface_hub",
    "gensim",
    "tomotopy",
    "ufal.nametag",
]

EXTRAS_REQUIRE = {
    "scrape": SCRAPE_REQUIRES,
    "nlp": NLP_REQUIRES,
    "docs": ["markdown-it-py"],
    "all": SCRAPE_REQUIRES + NLP_REQUIRES,
}

ENTRY_POINTS = {
    "orange3.addon": (
        "czech_journals = Addons.Czech_journals",
    ),
    "orange.widgets": (
        "Czech Journals = Addons.Czech_journals.widgets",
    ),
    "orange.canvas.help": (
        "html-index = Addons.Czech_journals.widgets:WIDGET_HELP_PATH",
    ),
}

if __name__ == "__main__":
    setup(
        name=NAME,
        version=VERSION,
        description=DESCRIPTION,
        packages=find_packages(),
        include_package_data=True,
        package_data={
            "Addons.Czech_journals": [
                "DATA/*.json",
                "doc/html/*.html",
                "doc/html/*.pdf",
                "doc/html/_static/*",
                "doc/html/_static/icons/*",
                "doc/html/widgets/*.html",
                "doc/html/widgets/images/*",
                "doc/html/images/*",
            ],
            "Addons.Czech_journals.widgets": ["icons/*.svg", "icons/*.png"],
        },
        install_requires=INSTALL_REQUIRES,
        extras_require=EXTRAS_REQUIRE,
        python_requires=">=3.12,<3.13",
        entry_points=ENTRY_POINTS,
        zip_safe=False,
    )