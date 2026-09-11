Developing Orange3 Add-ons
==========================

Orange add-on is an ordinary python package, installed by running setup.py install and
distributed via pypi. Widgets, tutorials and help are registered in setup.py file using
entry points. When Orange Canvas starts, it reads this entry points, registers all the
widgets and adds them to the menu. The widget also displays help when you press F1.

Registering widgets
-------------------
The Czech Journals category is registered using "orange.widgets" entry point in setup.py,
which contains category name (Czech Journals) and package that contains the widgets
(Addons.Czech_journals.widgets). The package __init__.py contains category metadata,
including category ICON, BACKGROUND color and WIDGET_HELP_PATH.

Orange Canvas will automatically discover all widget modules that are placed inside
the category package and put found widgets into the category.

Providing Help files
--------------------
When F1 is pressed on an open widget or on a selected widget icon, a help file is shown.
Help pages can be written in markdown or in rst. The title of the page corresponds to the
widget name. All widget help pages are listed inside the Widgets section below.

Contents:

.. toctree::
   :maxdepth: 2

Widgets
-------

.. toctree::
   :maxdepth: 1

   widgets/news_scraper
   widgets/corpus_cleaner
   widgets/lemmatizer
   widgets/corpus_attribute_extractor
   widgets/ner_labeler
   widgets/ner_cleaner
   widgets/entity_filter
   widgets/sentiment_labeler
   widgets/sentiment_filter
   widgets/entity_sentiment_labeler
   widgets/topicm_labeler
   widgets/topic_filter
   widgets/topic_insights
   widgets/relationship_explorer
   widgets/relationship_visualizer
   widgets/universal_distribution_diagram
   widgets/universal_matrix
   widgets/universal_overtime_graph

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
