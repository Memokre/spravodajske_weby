import pandas as pd
from AnyQt.QtCore import pyqtSignal, QThread
from Orange.data.pandas_compat import table_from_frame
from Addons.Czech_journals.utils import database

class DbExportArticlesWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, start, end, limit, sort_newest, domains, cache_filter, limit_mode, authors=None, allow_coauthors=True):
        super().__init__()
        self.start_date = start
        self.end_date = end
        self.limit = limit
        self.sort_newest = sort_newest
        self.domains = domains
        self.authors = authors
        self.allow_coauthors = allow_coauthors
        self.cache_filter = cache_filter
        self.limit_mode = limit_mode
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            rows = database.fetch_articles_filtered(
                self.start_date,
                self.end_date,
                limit=self.limit,
                sort_newest=self.sort_newest,
                domains=self.domains,
                authors=self.authors,
                allow_coauthors=self.allow_coauthors,
                cache_filter=self.cache_filter,
                limit_mode=self.limit_mode
            )
            if self.is_stopped:
                return
            if rows:
                for r in rows:
                    r['source'] = r.get('domain', r.get('source'))
            self.finished.emit(rows)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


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

class DbExportCacheWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, table_name, columns_sql, partition_col, where_sql, params, order_sql, limit, limit_mode):
        super().__init__()
        self.table_name = table_name
        self.columns_sql = columns_sql
        self.partition_col = partition_col
        self.where_sql = where_sql
        self.params = params
        self.order_sql = order_sql
        self.limit = limit
        self.limit_mode = limit_mode
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            rows = database.export_table_rows(
                self.table_name,
                self.columns_sql,
                self.where_sql,
                self.params,
                self.order_sql,
                self.limit,
                partition_col=self.partition_col if self.limit_mode == 1 else None,
            )
            if self.is_stopped:
                return
            self.finished.emit(rows)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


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


class DbExportStanzaWorker(DbExportCacheWorker):
    def __init__(self, where_sql, params, order_sql, limit, limit_mode):
        super().__init__(
            "stanza_cache",
            "raw_text, lemma_text, pos_tag, last_accessed",
            "pos_tag",
            where_sql,
            params,
            order_sql,
            limit,
            limit_mode,
        )


class DbExportModelWorker(DbExportCacheWorker):
    def __init__(self, where_sql, params, order_sql, limit, limit_mode):
        super().__init__(
            "model_cache",
            "url, task_type, model_hash, outputs, last_accessed",
            "task_type",
            where_sql,
            params,
            order_sql,
            limit,
            limit_mode,
        )

class DbStatsWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, start, end):
        super().__init__()
        self.start_date = start
        self.end_date = end
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            domain_stats = database.get_domain_breakdown_filtered(self.start_date, self.end_date) or []
            author_stats = database.get_author_breakdown_filtered(self.start_date, self.end_date) or []
            if self.is_stopped:
                return
            self.finished.emit({"domains": domain_stats, "authors": author_stats})
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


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
