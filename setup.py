from setuptools import setup, find_packages

NAME = "Orange3-Czech-Journals"
VERSION = "0.2.5"

DESCRIPTION = "Czech Journals Add-on for Orange3: Czech news scraping, SQLite archive export, lemmatization, corpus cleaning, NER, sentiment and topic modeling, filtering, and corpus visualizations."

INSTALL_REQUIRES = [
    "Orange3>=3.36,<4",
    "Orange3-Text>=1.14,<2",
    "AnyQt>=0.2",
    "beautifulsoup4>=4.12",
    "requests>=2.28",
    "pandas>=2.0,<3",
    "numpy>=1.26,<3",
    "scikit-learn>=1.4,<2",
    "scipy>=1.12,<2",
    "networkx>=3.0",
    "python-dateutil>=2.8",
    "PyQtWebEngine>=5.15",
    "playwright>=1.40,<2",
    "playwright-stealth>=1.0,<3",
    "stanza>=1.8,<2",
    "torch>=2.2,<3",
    "transformers>=4.40,<6",
    "huggingface_hub>=0.24,<2",
    "onnxruntime>=1.17,<2",
    "gensim>=4.3,<5",
    "tomotopy>=0.12,<1",
    "ufal.nametag>=1.2",
    "umap-learn>=0.5,<1",
]

EXTRAS_REQUIRE = {
    "docs": ["markdown-it-py"],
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
                "DATA/topicmaps/*.json",
                "doc/html/*.html",
                "doc/html/*.pdf",
                "doc/html/_static/*",
                "doc/html/_static/icons/*",
                "doc/html/widgets/*.html",
                "doc/html/widgets/images/*",
                "doc/html/images/*",
            ],
            "Addons.Czech_journals.widgets": [
                "icons/*.svg",
                "icons/*.png",
                "*/*.html",
            ],
            "Addons.Czech_journals.widgets.universal_cooccurrence_matrix": ["template.html"],
            "Addons.Czech_journals.widgets.universal_over_time_visual": ["template.html"],
        },
        install_requires=INSTALL_REQUIRES,
        extras_require=EXTRAS_REQUIRE,
        python_requires=">=3.11,<3.14",
        entry_points=ENTRY_POINTS,
        zip_safe=False,
    )