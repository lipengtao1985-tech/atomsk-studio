"""Explicit local executable selection. Never downloads or executes a selection."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'app'))

def configure():
    from ui_i18n import install
    install()
    from PySide6.QtWidgets import QApplication, QMessageBox, QFileDialog
    from paths import DATA, SETTINGS
    app = QApplication.instance() or QApplication([])
    answer = QMessageBox.question(None, '配置 Atomsk',
        '尚未找到 Atomsk 引擎。是否选择已安装的 atomsk.exe？\n'
        '选择“否”可先使用查看和 ASE 功能；以后运行 Configure-Atomsk.cmd 配置。',
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    if answer != QMessageBox.StandardButton.Yes:
        return
    filename, _ = QFileDialog.getOpenFileName(None, '选择官方 Atomsk 引擎', '', 'Atomsk (atomsk.exe)')
    if not filename:
        return
    selected = Path(filename).resolve()
    if not selected.is_file() or selected.name.lower() != 'atomsk.exe':
        QMessageBox.warning(None, '路径无效', '请选择实际存在的 atomsk.exe。')
        return
    settings = dict(SETTINGS, atomsk_engine=str(selected))
    tmp = DATA/'settings.json.tmp'
    tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding='utf8')
    tmp.replace(DATA/'settings.json')

if __name__ == '__main__':
    configure()
