"""Presentation-only localization; scientific values and user input stay canonical."""
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
try:
    DEFAULT = json.loads((ROOT.parent/'release-default.json').read_text(encoding='utf8')).get('language', 'en')
except (OSError, ValueError):
    DEFAULT = 'en'
LANGUAGE = os.environ.get('ATOMSK_LANGUAGE', DEFAULT)
ENGLISH = LANGUAGE.lower() in ('en', 'en_us', 'en-us', 'english')
try:
    MESSAGES = json.loads((ROOT/'locale_en.json').read_text(encoding='utf8'))
except (OSError, ValueError):
    MESSAGES = {}
_pattern = re.compile('|'.join(re.escape(k) for k in sorted(MESSAGES, key=len, reverse=True) if len(k.strip()) >= 3)) if MESSAGES else None
MISSING = set()
_installed = False


def tr(value):
    if not ENGLISH or not isinstance(value, str):
        return value
    if value in MESSAGES:
        return MESSAGES[value]
    if not re.search('[\u4e00-\u9fff]', value):
        return value
    translated = _pattern.sub(lambda m: MESSAGES[m.group()], value) if _pattern else value
    if re.search('[\u4e00-\u9fff]', translated):
        MISSING.add(value)
    return translated


def install():
    """Install before importing application widgets. No effect in Chinese mode."""
    global _installed
    if _installed or not ENGLISH:
        return
    _installed = True
    from PySide6 import QtWidgets as W, QtGui as G
    from PySide6.QtCore import QLocale
    QLocale.setDefault(QLocale('en_US'))

    # Keep Python getters canonical: existing code compares button captions.
    def text_widget(base, setter='setText', getter='text'):
        class Localized(base):
            def __init__(self, *args, **kwargs):
                source = args[0] if args and isinstance(args[0], str) else kwargs.get('text')
                if source is not None:
                    if args and isinstance(args[0], str):
                        args = (tr(source), *args[1:])
                    elif 'text' in kwargs:
                        kwargs['text'] = tr(source)
                super().__init__(*args, **kwargs)
                if source is not None:
                    self._i18n_source = source
        def set_value(self, value):
            self._i18n_source = value
            return getattr(base, setter)(self, tr(value))
        def get_value(self):
            return getattr(self, '_i18n_source', getattr(base, getter)(self))
        setattr(Localized, setter, set_value)
        setattr(Localized, getter, get_value)
        Localized.__name__ = 'Localized'+base.__name__
        return Localized

    for name in ('QLabel', 'QPushButton', 'QCheckBox', 'QRadioButton', 'QToolButton'):
        setattr(W, name, text_widget(getattr(W, name)))
    W.QGroupBox = text_widget(W.QGroupBox, 'setTitle', 'title')

    class DisplayDelegate(W.QStyledItemDelegate):
        def displayText(self, value, locale):
            return tr(super().displayText(value, locale))

    ComboBase = W.QComboBox
    class ComboBox(ComboBase):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.setItemDelegate(DisplayDelegate(self))
        def paintEvent(self, event):
            painter = W.QStylePainter(self)
            option = W.QStyleOptionComboBox()
            self.initStyleOption(option)
            option.currentText = tr(option.currentText)
            painter.drawComplexControl(W.QStyle.ComplexControl.CC_ComboBox, option)
            painter.drawControl(W.QStyle.ControlElement.CE_ComboBoxLabel, option)
    W.QComboBox = ComboBox

    def item_view(base):
        class View(base):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.setItemDelegate(DisplayDelegate(self))
        if hasattr(base, 'setHeaderLabels'):
            def headers(self, labels):
                return base.setHeaderLabels(self, [tr(x) for x in labels])
            View.setHeaderLabels = headers
        return View
    for name in ('QTreeWidget', 'QListWidget', 'QTableWidget'):
        setattr(W, name, item_view(getattr(W, name)))

    # QWidget methods cover titles/tooltips on native and custom subclasses.
    def wrap_strings(base, name, indices=None, readonly=False):
        original = getattr(base, name)
        def call(self, *args, **kwargs):
            preserve = readonly and (self.property('i18n_preserve') or not self.isReadOnly())
            if not preserve:
                args = tuple(tr(x) if isinstance(x, str) and (indices is None or i in indices) else x
                             for i, x in enumerate(args))
            return original(self, *args, **kwargs)
        setattr(base, name, call)
    for name in ('setWindowTitle', 'setToolTip', 'setStatusTip', 'setWhatsThis'):
        wrap_strings(W.QWidget, name)
    for base in (W.QLineEdit, W.QPlainTextEdit, W.QTextEdit):
        wrap_strings(base, 'setPlaceholderText')
    for base, methods in ((W.QPlainTextEdit, ('setPlainText', 'appendPlainText', 'insertPlainText')),
                          (W.QTextEdit, ('setPlainText', 'setHtml', 'append', 'insertPlainText'))):
        for name in methods:
            wrap_strings(base, name, readonly=True)
    for name in ('addRow', 'insertRow'):
        wrap_strings(W.QFormLayout, name)
    for name in ('addTab', 'insertTab', 'setTabText', 'setTabToolTip'):
        wrap_strings(W.QTabWidget, name)
    wrap_strings(W.QStatusBar, 'showMessage')
    for name in ('setText', 'setInformativeText', 'setDetailedText', 'addButton'):
        wrap_strings(W.QMessageBox, name)
    for name in ('setHorizontalHeaderLabels', 'setVerticalHeaderLabels'):
        original = getattr(W.QTableWidget, name)
        def header_labels(self, labels, original=original):
            return original(self, [tr(x) for x in labels])
        setattr(W.QTableWidget, name, header_labels)

    def static_texts(base, name, positions):
        original = getattr(base, name)
        def call(*args, **kwargs):
            args = tuple(tr(x) if i in positions and isinstance(x, str) else x for i, x in enumerate(args))
            return original(*args, **kwargs)
        setattr(base, name, staticmethod(call))
    for name in ('information', 'warning', 'critical', 'question', 'about'):
        static_texts(W.QMessageBox, name, {1, 2})
    for name in ('getOpenFileName', 'getOpenFileNames', 'getSaveFileName', 'getExistingDirectory'):
        static_texts(W.QFileDialog, name, {1, 3})
    for name in ('getText', 'getInt', 'getDouble', 'getItem'):
        static_texts(W.QInputDialog, name, {1, 2})
    wrap_strings(G.QPainter, 'drawText')
