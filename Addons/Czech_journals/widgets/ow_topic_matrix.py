import json
from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QLabel, QStackedLayout)
from AnyQt.QtCore import Qt
from Orange.widgets.widget import OWWidget, Input
from Orange.widgets.settings import Setting
try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None
from .topic_matrix.matrix_diagram import TopicMatrixDiagram

class OWTopicMatrix(OWWidget):
    name = "Topic Co-occurrence Matrix"
    help = "widgets/topic_matrix"
    description = "Visualizes how often topics appear together across the entire corpus."
    icon = "icons/topic_matrix.svg"
    priority = 70

    want_main_area = False
    crosstopic_only = Setting(True)

    class Inputs:
        data = Input("Corpus", Corpus)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.resize(1100, 800)


        self.main_layout = QVBoxLayout()
        self.controlArea.layout().addLayout(self.main_layout)
        self.controlArea.layout().setContentsMargins(0, 0, 0, 0)

        from AnyQt.QtWidgets import QStackedLayout, QCheckBox, QHBoxLayout

        cb_layout = QHBoxLayout()
        cb_layout.setContentsMargins(10, 10, 10, 0)
        self.cb_crosstopic = QCheckBox("Crosstopic only (Scale by cross-topic max)")
        self.cb_crosstopic.setChecked(self.crosstopic_only)
        self.cb_crosstopic.setStyleSheet("font-size: 13px; font-weight: bold; color: #1e293b; background: transparent;")
        self.cb_crosstopic.stateChanged.connect(self.on_crosstopic_changed)
        cb_layout.addWidget(self.cb_crosstopic)
        cb_layout.addStretch()
        self.main_layout.addLayout(cb_layout)

        self.stacked = QStackedLayout()
        self.main_layout.addLayout(self.stacked)

        self.lbl_empty = QLabel("No Corpus connected or no topics found.")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setStyleSheet("color: #9ca3af; font-size: 14pt; background-color: white;")
        self.stacked.addWidget(self.lbl_empty)

        self.matrix_diagram = TopicMatrixDiagram()
        self.stacked.addWidget(self.matrix_diagram)

        self.stacked.setCurrentWidget(self.lbl_empty)

    def on_crosstopic_changed(self, state):
        self.crosstopic_only = (state != 0)
        self.process_corpus()

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        if not self.corpus or len(self.corpus) == 0:
            self.stacked.setCurrentWidget(self.lbl_empty)
            return
            
        self.process_corpus()
        
    def process_corpus(self):
        topics_json_idx = -1
        for i, meta in enumerate(self.corpus.domain.metas):
            if meta.name in ("TOPICS", "topics_json", "topics"):
                topics_json_idx = i
                break
                
        if topics_json_idx == -1:
            self.lbl_empty.setText("Corpus is missing 'TOPICS' metadata. Run it through Topic Labeler first.")
            self.stacked.setCurrentWidget(self.lbl_empty)
            return
            
        # 1. Discover all unique topics in the dataset
        topic_sums = {}
        article_topics_list = []
        
        for inst in self.corpus:
            val = inst.metas[topics_json_idx]
            if not val or str(val) == "nan":
                continue
                
            try:
                t_list = json.loads(str(val))
                article_topics_list.append(t_list)
                for t in t_list:
                    name = t.get("name", "")
                    if name:
                        topic_sums[name] = topic_sums.get(name, 0) + float(t.get("value", 0))
            except:
                pass
                
        if not topic_sums:
            self.lbl_empty.setText("No valid topics found in the dataset.")
            self.stacked.setCurrentWidget(self.lbl_empty)
            return
            
        # Sort topics by overall dominance (descending) so biggest are top-left
        sorted_topics = sorted(topic_sums.keys(), key=lambda k: topic_sums[k], reverse=True)
        N = len(sorted_topics)
        
        # Create mapping of name -> index
        topic_idx = {name: i for i, name in enumerate(sorted_topics)}
        
        # 2. Build the Co-occurrence Matrix
        matrix = [[0.0 for _ in range(N)] for _ in range(N)]
        
        for t_list in article_topics_list:
            # Add to diagonal (standalone presence)
            for t1 in t_list:
                name1 = t1.get("name", "")
                val1 = float(t1.get("value", 0))
                if name1 in topic_idx:
                    idx1 = topic_idx[name1]
                    matrix[idx1][idx1] += val1
                    
                    # Add to off-diagonal (co-occurrence)
                    for t2 in t_list:
                        name2 = t2.get("name", "")
                        val2 = float(t2.get("value", 0))
                        if name1 != name2 and name2 in topic_idx:
                            idx2 = topic_idx[name2]
                            matrix[idx1][idx2] += (val1 * val2)
                            
        self.matrix_diagram.set_data(sorted_topics, matrix, self.crosstopic_only)
        self.stacked.setCurrentWidget(self.matrix_diagram)

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    app = QApplication([])
    w = OWTopicMatrix()
    w.show()
    app.exec()
