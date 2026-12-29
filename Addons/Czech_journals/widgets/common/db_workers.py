from AnyQt.QtCore import QThread, pyqtSignal
from Addons.Czech_journals.utils import database


class DbDeleteArticlesWorker(QThread):
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, domains, start, end):
        super().__init__()
        self.domains = domains
        self.start_date = start
        self.end_date = end
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            database.delete_articles_by_domain(self.domains, self.start_date, self.end_date)
            if not self.is_stopped:
                self.finished.emit(self.domains)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
