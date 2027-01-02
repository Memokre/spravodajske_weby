from AnyQt.QtCore import pyqtSignal, QThread
from .data_processor import compute_matrix_crosstab

class MatrixComputeWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, v_info, row_axis, col_axis, metric_mode, top_n_row, top_n_col, min_cell_count, filter_empty=True):
        super().__init__()
        self.corpus = corpus
        self.v_info = v_info
        self.row_axis = row_axis
        self.col_axis = col_axis
        self.metric_mode = metric_mode
        self.top_n_row = top_n_row
        self.top_n_col = top_n_col
        self.min_cell_count = min_cell_count
        self.filter_empty = filter_empty
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            rows_meta, cols_meta, matrix, raw_counts, cell_articles = compute_matrix_crosstab(
                self.corpus,
                self.v_info,
                self.row_axis,
                self.col_axis,
                metric_mode=self.metric_mode,
                top_n_row=self.top_n_row,
                top_n_col=self.top_n_col,
                min_cell_count=self.min_cell_count,
                filter_empty=self.filter_empty,
                is_stopped_cb=lambda: self.is_stopped
            )
            if self.is_stopped or rows_meta is None:
                return
            self.finished.emit((rows_meta, cols_meta, matrix, raw_counts, cell_articles))
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
