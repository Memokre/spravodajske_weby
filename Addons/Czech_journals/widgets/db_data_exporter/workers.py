import pandas as pd
from AnyQt.QtCore import pyqtSignal, QThread
from Orange.data.pandas_compat import table_from_frame
from Addons.Czech_journals.utils import database

class DbExportArticlesWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, start, end, limit, sort_newest, domains, cache_filter, limit_mode):
        super().__init__()
        self.start_date = start
        self.end_date = end
        self.limit = limit
        self.sort_newest = sort_newest
        self.domains = domains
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
        conn = None
        try:
            conn = database.get_connection()
            c = conn.cursor()
            if self.limit_mode == 1:
                query = f"""
                    WITH ranked AS (
                        SELECT {self.columns_sql},
                               ROW_NUMBER() OVER (PARTITION BY {self.partition_col} {self.order_sql}) AS rn
                        FROM {self.table_name}
                        {self.where_sql}
                    )
                    SELECT {self.columns_sql}
                    FROM ranked
                    WHERE rn <= ?
                    {self.order_sql}
                """
                c.execute(query, self.params + [self.limit])
            else:
                query = f"""
                    SELECT {self.columns_sql}
                    FROM {self.table_name}
                    {self.where_sql}
                    {self.order_sql}
                    LIMIT ?
                """
                c.execute(query, self.params + [self.limit])
            rows = [dict(r) for r in c.fetchall()]
            if self.is_stopped:
                return
            self.finished.emit(rows)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
        finally:
            if conn:
                conn.close()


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
    finished = pyqtSignal(list)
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
            stats = database.get_domain_breakdown_filtered(self.start_date, self.end_date)
            if self.is_stopped:
                return
            self.finished.emit(stats or [])
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
