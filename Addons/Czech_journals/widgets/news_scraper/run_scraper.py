import sys
from Addons.Czech_journals.widgets.news_scraper.ow_news_scraper import OWNewsScraper

if __name__ == '__main__':
    from AnyQt.QtWidgets import QApplication
    app = QApplication(sys.argv)
    ow = OWNewsScraper()
    ow.show()
    app.exec()
