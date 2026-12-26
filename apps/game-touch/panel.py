"""Launched by opd-touch.py on KDE; never drawn by the background service."""
import sys
import subprocess
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QDialog,
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout)

app = QApplication(["opd-touch"])
app.setDesktopFileName("opd-touch")
app.setApplicationDisplayName("游戏触控")
app.setWindowIcon(QIcon.fromTheme("input-touchscreen"))

class Panel(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("游戏触控")
        self.setMinimumWidth(510)
        self.setStyleSheet("""
            QDialog { background: #10171e; color:#ecf5fa; }
            QLabel, QCheckBox { color:#edf5ff; font-size:16px; }
            QLabel#title { font-size:26px; font-weight:700; }
            QLabel#sub, QLabel#note { color:#b5c8d9; font-size:14px; }
            QPushButton { border-radius:10px; padding:10px 18px; min-height:28px;
                font-size:16px; background:#243443; color:#edf5ff; border:1px solid #344a5b; }
            QPushButton:pressed { background:#375065; }
            QPushButton#choice { text-align:left; padding:11px 18px; }
            QPushButton#choice:checked { border:2px solid #65d3ef; padding:10px 17px;
                color:#b9efff; background:#133c4b; font-weight:600; }
            QPushButton#save { background:#7ee0fa;color:#062434;font-weight:700; }
            QPushButton#save:pressed { background:#4baccc; }
            QCheckBox { min-height:42px; spacing:14px; }
            QCheckBox::indicator { width:26px;height:26px; }
            QCheckBox:disabled { color:#8298a8; }
        """)
        v=QVBoxLayout(self)
        v.setContentsMargins(26,20,26,22)
        v.setSpacing(10)
        def label(text, name):
            w=QLabel(text)
            w.setObjectName(name)
            v.addWidget(w)
            return w
        label("游戏触控","title")
        label("Armada  ·  Steam 游戏模式     /     所有游戏共用","sub")
        v.addSpacing(4)
        self.group=QButtonGroup(self)
        self.buttons=[]
        for i,text in enumerate(["仅在游戏中模拟鼠标左键", "整个游戏模式都模拟左键", "跟随 Steam 的触控设置"]):
            b=QPushButton(text)
            b.setObjectName("choice")
            b.setCheckable(True)
            b.setAutoDefault(False)
            self.group.addButton(b,i)
            self.buttons.append(b)
            v.addWidget(b)
        self.hide=QCheckBox("模拟左键时隐藏鼠标光标")
        v.addWidget(self.hide)
        self.note=label("","note")
        self.note.setMinimumHeight(48)
        v.addSpacing(3)
        row=QHBoxLayout()
        for title,action in [("恢复推荐",lambda:self.set_values(*DEFAULT)),("取消",self.reject),("保存",self.save)]:
            b=QPushButton(title)
            b.setAutoDefault(False)
            b.clicked.connect(action)
            row.addWidget(b)
            if title=="恢复推荐":
                row.addStretch()
            if title=="保存":
                b.setObjectName("save")
                b.setMinimumWidth(85)
        v.addLayout(row)
        self.group.idToggled.connect(self.refresh)
        self.hide.toggled.connect(self.refresh)
        self.set_values(*config())

    def set_values(self,scope,hidden):
        self.buttons[OPTIONS.index(scope)].setChecked(True)
        self.hide.setChecked(hidden)
        self.refresh()

    def refresh(self,*_):
        i=self.group.checkedId()
        self.hide.setEnabled(i!=2)
        text=["进游戏用模式 1，回到游戏库后恢复触摸滑动。",
              "游戏库也使用模式 1，滑动手势可能受限。",
              "不强制触控模式，光标由系统和游戏决定。"][i]
        text+="\n"+("连接实体鼠标时，系统光标也会隐藏。" if i!=2 and self.hide.isChecked()
                    else "只影响 Steam 游戏模式，不改变 KDE 桌面操作。")
        self.note.setText(text)

    def save(self):
        try:
            write_config(OPTIONS[self.group.checkedId()],self.hide.isChecked())
        except OSError:
            QMessageBox.warning(self,"未保存","无法写入用户配置。请检查可用空间和权限。")
            return
        try:
            if ctl("is-active","--quiet",PARENT):
                if not ctl("start",UNIT):
                    raise RuntimeError
        except (OSError,subprocess.SubprocessError,RuntimeError):
            QMessageBox.warning(self,"设置已保存","请重新进入 Steam 游戏模式应用设置。")
        self.accept()

window=Panel()
if __name__=="__main__":
    window.show()
    sys.exit(app.exec())
