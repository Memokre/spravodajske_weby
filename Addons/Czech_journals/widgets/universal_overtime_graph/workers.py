from AnyQt.QtCore import pyqtSignal, QThread
from .data_processor import process_universal_timeline

class TimelineComputeWorker(QThread):
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, corpus, v_info, target_type, target_opts, normalize, remove_empty, min_occurrence, top_filter_mode="ALL", top_filter_val=15, time_granularity="1d", range_mode="ALL", range_n=14, range_from="", range_to=""):
        super().__init__()
        self.corpus = corpus
        self.v_info = v_info
        self.target_type = target_type
        self.target_opts = target_opts
        self.normalize = normalize
        self.remove_empty = remove_empty
        self.min_occurrence = min_occurrence
        self.top_filter_mode = top_filter_mode
        self.top_filter_val = top_filter_val
        self.time_granularity = time_granularity
        self.range_mode = range_mode
        self.range_n = range_n
        self.range_from = range_from
        self.range_to = range_to
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            chart_data = process_universal_timeline(
                self.corpus,
                self.v_info,
                self.target_type,
                self.target_opts,
                normalize=self.normalize,
                remove_empty=self.remove_empty,
                min_occurrence=self.min_occurrence,
                top_filter_mode=self.top_filter_mode,
                top_filter_val=self.top_filter_val,
                time_granularity=self.time_granularity,
                range_mode=self.range_mode,
                range_n=self.range_n,
                range_from=self.range_from,
                range_to=self.range_to,
                is_stopped_cb=lambda: self.is_stopped
            )
            if self.is_stopped:
                return
            self.finished.emit(chart_data)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
