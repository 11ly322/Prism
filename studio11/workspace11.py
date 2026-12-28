"""Studio workspaces. Keep the recipe immutable across preview and export threads."""
import json
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QAbstractAnimation
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget
from library import PRO_NAMES,valid_pro


def apply_develop(data,params,raw=False):
    if params.get('develop'):
        from develop11 import apply
        return apply(data,params['develop'],raw=raw)
    return data


def apply_local(data,params):
    if params.get('local'):
        from local11 import apply
        return apply(data,params['local'])
    return data


def apply_negative(data,params):
    if params.get('negative'):
        from negative11 import apply
        return apply(data,params['negative'])
    return data


def style(silver=False):
    base,card,line,text,muted,field,accent=(('#adb1b6','#d4d7da','#a4a8ad','#1b1d20','#495058','#bec2c7','#ae3018') if silver else
        ('#131416','#242528','#3b3d41','#e7e7e8','#aaadb2','#191a1d','#ff7356'))
    return '''QWidget{background-color:%s;color:%s;font:13px "Noto Sans SC";selection-background-color:%s;selection-color:white}
    QGroupBox{border:1px solid %s;border-radius:8px;margin-top:15px;padding-top:12px;font-weight:600}
    QGroupBox::title{subcontrol-origin:margin;left:10px;padding:1px 5px}
    QToolTip{border:1px solid %s;padding:5px;background:%s}
    QPushButton,QToolButton,QTabBar::tab{background:%s;border:1px solid %s;border-radius:8px;padding:6px 10px;min-height:16px}
    QPushButton:hover,QToolButton:hover,QTabBar::tab:selected{border-color:%s}
    QPushButton:checked,QPushButton:pressed,QToolButton:checked,QPushButton[primary="true"]{background:%s;color:white}
    QPushButton:disabled,QLabel:disabled{color:%s}
    QLineEdit,QSpinBox,QDoubleSpinBox,QComboBox,QPlainTextEdit,QTextEdit,QAbstractItemView,QDateEdit{padding:4px;background:%s;border:1px solid %s;border-radius:8px}
    QHeaderView::section{background:%s;border:0;padding:6px}
    QSlider::groove:horizontal{height:3px;background:%s;border-radius:1px}
    QSlider::handle:horizontal{width:12px;margin:-5px 0;border-radius:6px;background:%s}
    QSlider::sub-page:horizontal,QProgressBar::chunk{background:%s}
    QProgressBar{border:1px solid %s;border-radius:8px;text-align:center}
    QTabWidget::pane{border:1px solid %s}QSplitter::handle{background:%s}
    '''%(base,text,accent,line,line,card,card,line,accent,accent,muted,field,line,card,line,text,accent,line,line,line)


def panel_class(name):
    # Explicit imports: PyInstaller can discover every entry without importing them on startup.
    if name=='catalog':from catalog11 import Panel
    elif name=='develop':from develop11 import Panel
    elif name=='local':from local11 import Panel
    elif name=='negative':from negative11 import Panel
    elif name=='delivery':from delivery11 import Panel
    elif name=='compute':from compute11 import Panel
    elif name=='connect':from connect11 import Panel
    elif name=='system':from system11 import Panel
    elif name=='proof':from proof11 import Panel
    else:raise ValueError('未知工作区')
    return Panel


def _main_window(stage):
    for window in QGuiApplication.topLevelWindows():
        if window.objectName() == ('bigScreen' if stage else 'studioWindow') and window.isVisible():
            return window
    return None


def _drawer_header(dialog):
    """Give native tool panels a consistent right-drawer heading and close action."""
    if getattr(dialog, '_prism_header', False):
        return
    layout = dialog.layout()
    if layout is None or not hasattr(layout, 'insertWidget'):
        return
    header = QWidget(dialog)
    header.setObjectName('prismDrawerHeader')
    row = QHBoxLayout(header)
    row.setContentsMargins(0, 0, 0, 0)
    title = QLabel(dialog.windowTitle().split('   /')[0].strip())
    title.setStyleSheet('font-weight:600')
    close = QPushButton('关闭')
    close.clicked.connect(dialog.close)
    row.addWidget(title)
    row.addStretch(1)
    row.addWidget(close)
    layout.insertWidget(0, header)
    dialog._prism_header = True


def _dock_panel(dialog, host):
    """Keep the existing QWidget tools in a frameless right-side drawer."""
    window = _main_window(host.stage)
    if window is None:
        return
    dialog.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint)
    dialog.setModal(False)
    if not hasattr(dialog, '_prism_base_width'):
        dialog._prism_base_width = max(420, dialog.width())

    def place():
        if not dialog.isVisible():
            return
        owner = _main_window(host.stage)
        if owner is None or not owner.isVisible():
            dialog.hide()
            return
        geo = owner.geometry()
        top = 52 if host.stage else 44
        limit = max(420, int(geo.width() * 0.82))
        width = min(max(420, dialog._prism_base_width), limit, geo.width() - 16)
        dialog.setGeometry(geo.x() + geo.width() - width, geo.y() + top, width, max(320, geo.height() - top))

    if not hasattr(dialog, '_prism_dock_timer'):
        timer = QTimer(dialog)
        timer.setInterval(160)
        timer.timeout.connect(place)
        timer.start()
        dialog._prism_dock_timer = timer
    dialog.show()
    place()
    # Keep the docked QWidget panels visually consistent with the QML drawers.
    # This is a short opacity settle only; the placement itself stays instant.
    if host.s.get('motion', True):
        dialog.setWindowOpacity(0.0)
        fade = QPropertyAnimation(dialog, b'windowOpacity', dialog)
        fade.setDuration(160)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)
        fade.start(QAbstractAnimation.DeleteWhenStopped)
    else:
        dialog.setWindowOpacity(1.0)


def show_tool(host,name):
    if host.stage and name not in ('system','proof'):return
    if host.s['cropping']:return host.notice.emit('请先完成裁切')
    if name in PRO_NAMES and not host.s['ready']:return host.notice.emit('请先打开照片')
    host.pause()
    if host.original and name in PRO_NAMES:
        host.original=False;host.request()
    if name in PRO_NAMES and host.s['busy']:
        host.pending_tool=(name,host.key);return
    try:
        dialog=host.tools.get(name)
        if dialog is None:
            dialog=panel_class(name)(host)
            dialog.setAttribute(Qt.WA_DeleteOnClose,False)
            host.tools[name]=dialog
        _drawer_header(dialog)
        dialog.setStyleSheet(style(host.s['silver']))
        if dialog.isMinimized():dialog.showNormal()
        if dialog.isVisible() and name in ('catalog','delivery','compute') and hasattr(dialog,'refresh'):dialog.refresh()
        dialog.show()
        _dock_panel(dialog, host)
        dialog.raise_();dialog.activateWindow()
    except Exception as exc:
        host.notice.emit('工作区无法开启：'+str(exc)[:140]);raise


def save_pro(host,name,params):
    if host.stage or not host.s['ready'] or name not in PRO_NAMES or not isinstance(params,dict):return False
    options=json.loads(host.values[88]);old=options.get(name,{})
    if params==old:return True
    if params:options[name]=params
    else:options.pop(name,None)
    text=json.dumps(options,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    if not valid_pro(text):host.notice.emit('本次调整数据过大，请简化选区');return False
    host.pause();host.commit(host.values[:88]+(text,));return True
