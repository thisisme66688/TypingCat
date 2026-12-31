"""Typing Cat - 桌面打字小黑貓 (Windows)
只讀取「哪個鍵現在被按著」來播動畫，不記錄、不存檔、不上傳任何按鍵內容。
"""
import math
import random
import sys
import time


def show_error(kind, err, tb):
    """用 pythonw 執行時沒有主控台，錯誤會悄悄消失，所以改用視窗顯示（只跳一次）。"""
    if show_error.shown:
        return
    show_error.shown = True
    import ctypes
    import traceback
    text = "".join(traceback.format_exception(kind, err, tb))[-1500:]
    ctypes.windll.user32.MessageBoxW(
        None, f"小貓出錯了，請截圖這個視窗：\n\n{text}\nPython: {sys.executable}", "Typing Cat", 0x10)


show_error.shown = False
if sys.platform == "win32":
    sys.excepthook = show_error     # 要放在載入 Qt 之前，才抓得到它載入失敗

# PySide6 和 PyQt6 是同一套 Qt 的兩種包裝，電腦上有哪個就用哪個，省得再下載
try:
    from PySide6.QtCore import QDir, QLockFile, QPointF, QRectF, QSettings, Qt, QTimer
    from PySide6.QtGui import (QAction, QActionGroup, QColor, QFont, QIcon, QPainter,
                               QPainterPath, QPen, QPixmap)
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget
except ImportError:
    from PyQt6.QtCore import QDir, QLockFile, QPointF, QRectF, QSettings, Qt, QTimer
    from PyQt6.QtGui import (QAction, QActionGroup, QColor, QFont, QIcon, QPainter,
                             QPainterPath, QPen, QPixmap)
    from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

# ---------- 想改外觀改這裡 ----------
U = 30                      # 一個按鍵的邏輯寬度
PAD = 9                     # 鍵盤外框留白
HEAD = 74                   # 鍵盤上方留給貓的高度
FUR = QColor("#17151a")
FUR_EDGE = QColor("#3a3641")
EYE = QColor("#ffd65c")
BOARD = QColor("#cfd1da")
KEY = QColor("#ffffff")
KEY_MOD = QColor("#aeb2c0")
KEY_DOWN = QColor("#8d92a5")
ACCENT = QColor("#ff8a2a")
SIZES = {"小": 0.65, "中": 0.85, "大": 1.15, "特大": 1.5}
FAST = 5.5                  # 每秒按幾下以上會冒汗
SLEEP_AFTER = 45            # 幾秒沒打字會睡著
# 中文模式的鍵面（注音大千式排列，跟一般台灣鍵盤一樣）
ZHUYIN = dict(zip("1234567890-QWERTYUIOPASDFGHJKL;ZXCVBNM,./",
                  "ㄅㄉˇˋㄓˊ˙ㄚㄞㄢㄦㄆㄊㄍㄐㄔㄗㄧㄛㄟㄣㄇㄋㄎㄑㄕㄘㄨㄜㄠㄤㄈㄌㄏㄒㄖㄙㄩㄝㄡㄥ"))
IME_ENGLISH, IME_CHINESE, IME_ZHUYIN = 0, 1, 2     # 中文但不是注音（例如拼音）是 1
LABEL_MODES = {"自動（跟著輸入法）": 0, "固定注音": 1, "固定英文": 2}
# -----------------------------------

W = 15 * U + PAD * 2
H = HEAD + 5 * U + PAD * 2
CAT_X = PAD + 10.4 * U      # 貓的中心
CAT_Y = HEAD - 26

# (標籤, 寬度, Windows 虛擬鍵碼...)
ROWS = [
    [("`", 1, 0xC0, 0x1B)] + [(c, 1, ord(c), 0x60 + int(c)) for c in "1234567890"]
    + [("-", 1, 0xBD, 0x6D), ("=", 1, 0xBB, 0x6B), ("⌫", 2, 0x08)],
    [("tab", 1.5, 0x09)] + [(c, 1, ord(c)) for c in "QWERTYUIOP"]
    + [("[", 1, 0xDB), ("]", 1, 0xDD), ("\\", 1.5, 0xDC)],
    [("caps", 1.75, 0x14)] + [(c, 1, ord(c)) for c in "ASDFGHJKL"]
    + [(";", 1, 0xBA), ("'", 1, 0xDE), ("enter", 2.25, 0x0D)],
    [("shift", 2, 0xA0)] + [(c, 1, ord(c)) for c in "ZXCVBNM"]
    + [(",", 1, 0xBC), (".", 1, 0xBE, 0x6E), ("/", 1, 0xBF, 0x6F),
       ("⇧", 1, 0xA1), ("↑", 1, 0x26), ("del", 1, 0x2E)],
    [("ctrl", 1.25, 0xA2), ("win", 1.25, 0x5B, 0x5C), ("alt", 1.25, 0xA4), ("", 5.25, 0x20),
     ("alt", 1, 0xA5), ("ctrl", 1, 0xA3), ("≡", 1, 0x5D),
     ("←", 1, 0x25), ("↓", 1, 0x28), ("→", 1, 0x27)],
]


class Key:
    def __init__(self, label, rect, codes):
        self.label, self.rect, self.codes = label, rect, codes
        self.down = False
        self.is_mod = len(label) > 1 or label in "⌫⇧≡↑←↓→" and label != ""
        self.deletes = label in ("⌫", "del")


def build_keys():
    keys, by_code = [], {}
    for r, row in enumerate(ROWS):
        x = 0.0
        for label, w, *codes in row:
            rect = QRectF(PAD + x * U + 1.5, HEAD + PAD + r * U + 1.5, w * U - 3, U - 3)
            k = Key(label, rect, codes)
            keys.append(k)
            for c in codes:
                by_code[c] = k
            x += w
    return keys, by_code


class Arm:
    """一隻會伸長的手：reach 0 = 掛在鍵盤邊，1 = 碰到按鍵"""
    def __init__(self, side):
        self.side = side
        self.shoulder = QPointF(CAT_X + side * 11, CAT_Y + 22)
        self.rest = QPointF(CAT_X + side * 11, CAT_Y + 45)
        self.pos = QPointF(self.rest)
        self.key = None
        self.target = QPointF(self.rest)
        self.release_at = 0.0

    def hit(self, key, now):
        c = key.rect.center()
        dx = min(key.rect.width() / 2 - 10, 5)
        self.target = QPointF(c.x() + random.uniform(-dx, dx), c.y() + random.uniform(-2, 4))
        self.key = key
        self.release_at = now + 0.13

    def step(self, now, dt):
        if self.key and not self.key.down and now > self.release_at:
            self.key = None
        goal = self.target if self.key else self.rest
        k = 1 - math.exp(-dt * (45 if self.key else 13))
        d = goal - self.pos
        self.pos += d * k
        return abs(d.x()) + abs(d.y()) > 0.3


class CatWidget(QWidget):
    def __init__(self, read_keys=None, read_ime=None):
        super().__init__()
        self.settings = QSettings("TypingCat", "TypingCat")
        self.read_keys = read_keys
        self.read_ime = read_ime    # 回傳下面三種模式之一，讀不到就回傳 None
        self.ime_mode = IME_ENGLISH
        self.ime_check_at = 0.0
        self.label_mode = self.settings.value("labels", 0, type=int)
        self.keys, self.by_code = build_keys()
        self.arms = [Arm(-1), Arm(1)]
        self.last_arm = 0
        self.prints = []            # (x, y, 角度, 時間)
        self.hits = []              # 最近的按鍵時間，算速度用
        self.combo = 0
        self.combo_at = -9.0
        self.next_repeat = 0.0
        now = time.monotonic()
        self.now = self.last_tick = self.last_hit = self.last_active = now
        self.blink_at = now + 3
        self.look = QPointF(0, 0)
        self.sweat = 0.0
        self.drag = None
        self.board = self.board_state = None    # 畫好的鍵盤，按鍵有變才重畫

        self.setWindowTitle("Typing Cat")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.locked = self.settings.value("locked", False, type=bool)
        self.apply_flags()
        self.placed = False             # 位置還沒決定前，縮放不用管位置
        self.set_scale(self.settings.value("scale", SIZES["中"], type=float))
        self.setWindowOpacity(self.settings.value("opacity", 1.0, type=float))
        self.restore_position()
        self.placed = True

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)

    # ---------- 視窗 ----------
    def apply_flags(self):
        f = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
             | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        if self.locked:
            f |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(f)

    def set_scale(self, s):
        corner = self.geometry().bottomRight()
        self.scale = s
        self.setFixedSize(round(W * s), round(H * s))
        if self.placed:             # 以右下角為準縮放，超出螢幕就推回來
            g = self.geometry()
            g.moveBottomRight(corner)
            screen = QApplication.screenAt(corner) or QApplication.screenAt(g.center())
            a = (screen or QApplication.primaryScreen()).availableGeometry()
            g.moveRight(min(g.right(), a.right()))
            g.moveBottom(min(g.bottom(), a.bottom()))
            g.moveLeft(max(g.left(), a.left()))
            g.moveTop(max(g.top(), a.top()))
            self.move(g.topLeft())
            self.save_position()
        self.settings.setValue("scale", s)
        self.update()

    def restore_position(self):
        p = self.settings.value("pos")
        if p is not None:
            self.move(p)
            # 貓頭還在某個螢幕上才算看得到，否則（例如拔掉外接螢幕）回到右下角
            if QApplication.screenAt(p + QPointF(CAT_X * self.scale, CAT_Y * self.scale).toPoint()):
                return
        self.go_home()

    def go_home(self):
        a = QApplication.primaryScreen().availableGeometry()
        self.move(a.right() - self.width() - 16, a.bottom() - self.height() - 16)
        self.save_position()

    def save_position(self):
        self.settings.setValue("pos", self.pos())

    def set_locked(self, on):
        seen = self.isVisible()
        self.locked = on
        self.settings.setValue("locked", on)
        self.apply_flags()              # 改視窗屬性會讓視窗先藏起來
        if seen:
            self.show()

    def set_opacity(self, v):
        self.setWindowOpacity(v)
        self.settings.setValue("opacity", v)

    def set_label_mode(self, v):
        self.label_mode = v
        self.settings.setValue("labels", v)
        self.update()

    def show_zhuyin(self):
        return self.label_mode == 1 or (self.label_mode == 0 and self.ime_mode == IME_ZHUYIN)

    def show_chinese(self):
        return self.show_zhuyin() or (self.label_mode == 0 and self.ime_mode == IME_CHINESE)

    def showEvent(self, e):
        if self.read_keys:
            self.read_keys()            # 丟掉隱藏期間按過的鍵，免得一出現就亂敲
        self.last_tick = time.monotonic()
        self.timer.start(15)

    def hideEvent(self, e):
        self.timer.stop()               # 看不到就不用偵測和重畫

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            self.move(e.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            self.drag = None
            self.save_position()

    def contextMenuEvent(self, e):
        self.menu.popup(e.globalPos())

    # ---------- 邏輯 ----------
    def press(self, key, now):
        key.down = True
        # 左半邊用左手、右半邊用右手；連打時換手
        i = 0 if key.rect.center().x() < CAT_X - 20 else 1
        if self.arms[i].key and self.arms[i].key.down or (i == self.last_arm and now - self.last_hit < 0.16):
            i = 1 - i
        self.arms[i].hit(key, now)
        self.last_arm, self.last_hit = i, now
        self.hits.append(now)
        t = self.arms[i].target
        if key.deletes:
            self.add_combo(now)
            self.next_repeat = now + 0.45
        else:
            self.combo = 0
            self.prints.append((t.x(), t.y(), random.uniform(-28, 28), now + 0.07))
            self.prints = self.prints[-40:]

    def add_combo(self, now):
        self.combo = self.combo + 1 if now - self.combo_at < 1.2 else 1
        self.combo_at = now

    def tick(self, now=None):
        now = now if now is not None else time.monotonic()
        dt = min(now - self.last_tick, 0.1)
        self.last_tick = self.now = now
        busy = False
        held = self.read_keys() if self.read_keys else None
        if held is not None:
            for k in self.keys:
                d = any(c in held for c in k.codes)
                if d != k.down:
                    busy = True
                    if d:
                        self.press(k, now)
                    else:
                        k.down = False
        if self.read_ime and self.label_mode == 0 and now >= self.ime_check_at:
            self.ime_check_at = now + 0.2           # 每 0.2 秒看一次中/英狀態
            state = self.read_ime()
            if state is not None and state != self.ime_mode:
                self.ime_mode = state
                busy = True
        if any(k.down for k in self.keys):
            self.last_active = now          # 按住不放也算醒著
        for k in self.keys:
            if k.deletes and k.down and now >= self.next_repeat:   # 按住不放
                self.add_combo(now)
                self.last_hit = now
                self.next_repeat = now + 0.035
                a = next((a for a in self.arms if a.key is k), None)
                if a:                                              # 手跟著敲
                    c = k.rect.center()
                    a.target = QPointF(c.x(), c.y() + (3 if self.combo % 4 < 2 else -9))
        for a in self.arms:
            busy |= a.step(now, dt)
        self.hits = [t for t in self.hits if now - t < 1.5]
        want = 1.0 if len(self.hits) / 1.5 >= FAST and not self.deleting() else 0.0
        self.sweat += (want - self.sweat) * min(1, dt * 5)
        active = next((a for a in self.arms if a.key), None)
        goal = QPointF(0, 0)
        if active:
            d = active.pos - QPointF(CAT_X, CAT_Y)
            n = math.hypot(d.x(), d.y()) or 1
            goal = QPointF(d.x() / n * 2.6, d.y() / n * 2.2)
        self.look += (goal - self.look) * min(1, dt * 14)
        if now > self.blink_at + 0.14:
            self.blink_at = now + random.uniform(2, 5)
        self.prints = [p for p in self.prints if now - p[3] < 2.4]
        busy = busy or self.prints or self.sweat > 0.02 or now - self.last_hit < 1.5
        # 閒置時降低重畫頻率，省電
        if busy or now - getattr(self, "painted", 0) > 0.05:
            self.painted = now
            self.update()

    def deleting(self):
        return self.now - self.combo_at < 0.7

    # ---------- 畫畫 ----------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.width() / W, self.height() / H)
        self.draw_tail(p)
        p.save()
        p.resetTransform()
        p.drawPixmap(QPointF(0, 0), self.board_pixmap())
        p.restore()
        self.draw_prints(p)
        self.draw_body(p)
        for a in self.arms:
            self.draw_arm(p, a)
        self.draw_face(p)
        self.draw_sweat(p)
        self.draw_combo(p)
        p.end()

    def board_pixmap(self):
        """鍵盤有 60 幾個鍵，每格動畫都重畫很耗 CPU，所以畫一次存起來重複用"""
        ratio = self.devicePixelRatioF()
        state = (self.width(), self.height(), ratio, self.show_zhuyin(), self.show_chinese(),
                 tuple(k.down for k in self.keys))
        if state != self.board_state:
            pm = QPixmap(math.ceil(self.width() * ratio), math.ceil(self.height() * ratio))
            pm.setDevicePixelRatio(ratio)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.scale(self.width() / W, self.height() / H)
            self.draw_board(p)
            p.end()
            self.board, self.board_state = pm, state
        return self.board

    def draw_board(self, p):
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        p.setBrush(BOARD)
        p.drawRoundedRect(QRectF(.5, HEAD + .5, W - 1, H - HEAD - 1), 12, 12)
        for k in self.keys:
            r = QRectF(k.rect)
            p.setPen(Qt.PenStyle.NoPen)
            if k.down:
                r.translate(0, 1)
                p.setBrush(KEY_DOWN)
            else:
                p.setBrush(QColor(70, 74, 92, 90))
                p.drawRoundedRect(r.translated(0, 1.4), 5, 5)
                p.setBrush(KEY_MOD if k.is_mod else KEY)
            p.drawRoundedRect(r, 5, 5)
            ink = QColor("#ffffff") if k.down else QColor("#22222a")
            zh = ZHUYIN.get(k.label) if self.show_zhuyin() else None
            f = QFont("Microsoft JhengHei UI" if zh or not k.label else "Segoe UI")
            if zh:                                  # 注音放大，英文縮到左上角
                small = QFont("Segoe UI")
                small.setPixelSize(8)
                p.setFont(small)
                p.setPen(QColor(255, 255, 255, 190) if k.down else QColor(34, 34, 42, 130))
                p.drawText(r.adjusted(3, 1, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, k.label)
                f.setPixelSize(19 if zh in "ˇˋˊ˙" else 15)
                p.setFont(f)
                p.setPen(ink)
                p.drawText(r.adjusted(4, 4, 0, 0), Qt.AlignmentFlag.AlignCenter, zh)
                continue
            label = k.label
            if not label:                           # 空白鍵顯示目前是中還是英
                label = "中" if self.show_chinese() else "英"
                ink.setAlpha(110)
            f.setPixelSize(9 if len(label) > 1 else 11 if not k.label else 14)
            p.setFont(f)
            p.setPen(ink)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)

    def draw_prints(self, p):
        p.setPen(Qt.PenStyle.NoPen)
        for x, y, ang, t in self.prints:
            age = self.now - t
            if age < 0:
                continue
            c = QColor(FUR)
            c.setAlphaF(0.85 * max(0.0, min(1.0, (2.3 - age) / 1.2)))
            p.setBrush(c)
            p.save()
            p.translate(x, y)
            p.rotate(ang)
            p.drawEllipse(QPointF(0, 2), 3.7, 3)
            for tx, ty in ((-4.2, -1.4), (-1.6, -4), (1.6, -4), (4.2, -1.4)):
                p.drawEllipse(QPointF(tx, ty), 1.35, 1.75)
            p.restore()

    def breath(self):
        return math.sin(self.now * 2.1) * 0.8

    def draw_tail(self, p):
        s = math.sin(self.now * (7 if self.deleting() else 1.8)) * 8
        path = QPainterPath(QPointF(CAT_X + 16, HEAD + 6))
        path.cubicTo(CAT_X + 48, HEAD + 4, CAT_X + 34 + s, HEAD - 24, CAT_X + 50 + s, HEAD - 40)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for color, w in ((FUR_EDGE, 8.4), (FUR, 7)):
            p.setPen(QPen(color, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(path)

    def draw_body(self, p):
        y = CAT_Y + self.breath()
        body = QPainterPath()
        body.addRoundedRect(QRectF(CAT_X - 19, y + 6, 38, 33 - self.breath()), 14, 14)
        p.setPen(QPen(FUR_EDGE, 1))
        p.setBrush(FUR)
        p.drawPath(body)

    def draw_arm(self, p, a):
        s, e = a.shoulder, a.pos
        d = e - s
        n = math.hypot(d.x(), d.y()) or 1
        bend = min(n * 0.07, 14) * a.side
        mid = (s + e) / 2 + QPointF(-d.y() / n * -bend, d.x() / n * -bend)
        path = QPainterPath(s)
        path.quadTo(mid, e)
        w = max(7.0, 10.5 - n * 0.012)          # 伸越長越細
        p.setBrush(Qt.BrushStyle.NoBrush)
        for color, extra in ((FUR_EDGE, 1.4), (FUR, 0)):
            p.setPen(QPen(color, w + extra, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(FUR)
        p.drawEllipse(e, w * .68, w * .62)

    def draw_face(self, p):
        shake = math.sin(self.now * 60) * 0.8 if self.deleting() else 0
        p.save()
        p.translate(CAT_X + shake, CAT_Y + self.breath())
        head = QPainterPath()
        head.addEllipse(QPointF(0, 0), 25, 20)
        for sx in (-1, 1):
            ear = QPainterPath(QPointF(sx * 23, -6))
            ear.quadTo(sx * 25, -24, sx * 20, -32)
            ear.quadTo(sx * 11, -26, sx * 5, -16)
            ear.closeSubpath()
            head = head.united(ear)
        p.setPen(QPen(FUR_EDGE, 1))
        p.setBrush(FUR)
        p.drawPath(head)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#5b3d4c"))
        for sx in (-1, 1):
            inner = QPainterPath(QPointF(sx * 20, -13))
            inner.quadTo(sx * 21, -21, sx * 18.5, -26)
            inner.quadTo(sx * 14, -22, sx * 11, -17)
            inner.closeSubpath()
            p.drawPath(inner)

        asleep = self.now - self.last_active > SLEEP_AFTER
        blink = self.blink_at < self.now < self.blink_at + 0.14
        for sx in (-1, 1):
            c = QPointF(sx * 10, 0)
            if asleep or blink:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(EYE, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                path = QPainterPath(c + QPointF(-5, 0))
                path.quadTo(c + QPointF(0, 4), c + QPointF(5, 0))
                p.drawPath(path)
                p.setPen(Qt.PenStyle.NoPen)
                continue
            p.save()
            if self.deleting():                 # 不耐煩的瞇瞇眼
                lid = QPainterPath()
                lid.moveTo(sx * 2, 1.5)
                lid.lineTo(sx * 19, -2.5)
                lid.lineTo(sx * 19, 10)
                lid.lineTo(sx * 2, 10)
                lid.closeSubpath()
                p.setClipPath(lid, Qt.ClipOperation.IntersectClip)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(EYE)
            p.drawEllipse(c, 6.8, 7)
            p.setBrush(QColor("#0c0b0e"))
            p.drawEllipse(c + self.look, 3.1, 4.3)
            p.setBrush(QColor("white"))
            p.drawEllipse(c + self.look + QPointF(-1.1, -1.7), 1.1, 1.1)
            p.restore()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#e58aa0"))
        p.drawEllipse(QPointF(0, 8), 1.9, 1.3)
        p.setPen(QPen(QColor(255, 255, 255, 110), .8))
        for sx in (-1, 1):
            p.drawLine(QPointF(sx * 17, 8), QPointF(sx * 29, 6))
            p.drawLine(QPointF(sx * 17, 10.5), QPointF(sx * 28, 12))
        p.restore()
        if asleep:
            t = self.now * 0.5 % 1
            f = QFont("Segoe UI")
            f.setBold(True)
            f.setPixelSize(round(10 + 6 * t))
            p.setFont(f)
            p.setPen(QColor(120, 130, 170, round(255 * (1 - t))))
            p.drawText(QPointF(CAT_X - 38 - 8 * t, CAT_Y - 6 - 20 * t), "z")

    def draw_sweat(self, p):
        if self.sweat < 0.05:
            return
        p.setPen(Qt.PenStyle.NoPen)
        for i, sx in enumerate((-1, 1, -1, 1)):
            t = (self.now * 1.7 + i * 0.27) % 1
            c = QColor("#58b7f5")
            c.setAlphaF(self.sweat * (1 - t))
            p.setBrush(c)
            p.save()
            p.translate(CAT_X + sx * (27 + 13 * t), CAT_Y - 14 - 9 * math.sin(t * 3) + i * 3)
            p.rotate(sx * 35)
            drop = QPainterPath(QPointF(0, -5))
            drop.cubicTo(4, 1, 3, 4, 0, 4)
            drop.cubicTo(-3, 4, -4, 1, 0, -5)
            p.drawPath(drop)
            p.restore()

    def draw_combo(self, p):
        age = self.now - self.combo_at
        if self.combo < 3 or age > 1.0:
            return
        pop = 1 + 0.25 * max(0.0, 1 - age / 0.1)
        f = QFont("Segoe UI")
        f.setBold(True)
        f.setPixelSize(round(min(30, 17 + self.combo * 0.13) * pop))
        path = QPainterPath()
        path.addText(0, 0, f, f"×{self.combo}")
        path.translate(CAT_X - 46 - path.boundingRect().right(), HEAD - 22 - age * 8)
        c, edge = QColor(ACCENT), QColor("white")
        a = max(0.0, min(1.0, (1.0 - age) / 0.5))
        c.setAlphaF(a)
        edge.setAlphaF(a)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(edge, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.fillPath(path, c)


def windows_reader():
    """回傳一個函式：讀出現在被按著的鍵。不攔截輸入，所以不會影響注音等輸入法。"""
    import ctypes
    get = ctypes.WinDLL("user32").GetAsyncKeyState
    get.argtypes, get.restype = [ctypes.c_int], ctypes.c_short
    codes = sorted({c for row in ROWS for _, _, *cs in row for c in cs})
    for c in codes:
        get(c)                      # 清掉啟動前的狀態
    # 0x8000 = 正按著；0x0001 = 上次檢查後按過（補抓超快的敲擊）
    return lambda: {c for c in codes if get(c) & 0x8001}


def windows_ime_reader():
    """回傳一個函式：目前打字的視窗是英文、中文還是注音模式。只問狀態，不讀輸入內容。"""
    import ctypes
    from ctypes import wintypes as w

    class GuiInfo(ctypes.Structure):
        _fields_ = [("cbSize", w.DWORD), ("flags", w.DWORD), ("hwndActive", w.HWND),
                    ("hwndFocus", w.HWND), ("hwndCapture", w.HWND), ("hwndMenuOwner", w.HWND),
                    ("hwndMoveSize", w.HWND), ("hwndCaret", w.HWND), ("rcCaret", w.RECT)]

    user, imm = ctypes.WinDLL("user32"), ctypes.WinDLL("imm32")
    user.GetForegroundWindow.restype = w.HWND
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    user.GetWindowThreadProcessId.restype = w.DWORD
    user.GetGUIThreadInfo.argtypes = [w.DWORD, ctypes.POINTER(GuiInfo)]
    user.GetKeyboardLayout.argtypes = [w.DWORD]
    user.GetKeyboardLayout.restype = ctypes.c_void_p
    imm.ImmGetDefaultIMEWnd.argtypes = [w.HWND]
    imm.ImmGetDefaultIMEWnd.restype = w.HWND
    send = user.SendMessageTimeoutW
    send.argtypes = [w.HWND, w.UINT, ctypes.c_size_t, ctypes.c_ssize_t,
                     w.UINT, w.UINT, ctypes.POINTER(ctypes.c_size_t)]
    send.restype = ctypes.c_ssize_t

    def ask(ime, what):
        out = ctypes.c_size_t()
        # WM_IME_CONTROL；對方視窗當掉時最多等 30ms，不會卡住小貓
        ok = send(ime, 0x0283, what, 0, 0x0002, 30, ctypes.byref(out))
        return out.value if ok else None

    def read():
        hwnd = user.GetForegroundWindow()
        if not hwnd:
            return None
        thread = user.GetWindowThreadProcessId(hwnd, None)
        info = GuiInfo(cbSize=ctypes.sizeof(GuiInfo))
        if user.GetGUIThreadInfo(thread, ctypes.byref(info)) and info.hwndFocus:
            hwnd = info.hwndFocus
            thread = user.GetWindowThreadProcessId(hwnd, None)
        lang = (user.GetKeyboardLayout(thread) or 0) & 0xFFFF
        if lang & 0x3FF != 0x04:
            return IME_ENGLISH                      # 不是中文鍵盤
        ime = imm.ImmGetDefaultIMEWnd(hwnd)
        if not ime:
            return None
        opened, mode = ask(ime, 0x0005), ask(ime, 0x0001)
        if opened is None or mode is None:
            return None
        if not (opened and mode & 1):               # 1 = 中文，0 = 按 Shift 切成英文
            return IME_ENGLISH
        return IME_ZHUYIN if lang == 0x0404 else IME_CHINESE    # 只有台灣的鍵盤用注音
    return read


def make_icon(cat):
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(32, 40)
    p.scale(1.15, 1.15)
    p.translate(-CAT_X, -CAT_Y)
    cat.draw_face(p)
    p.end()
    return QIcon(pm)


def build_menu(cat):
    m = QMenu()

    def choices(title, items, current, fn):
        sub = m.addMenu(title)
        group = QActionGroup(sub)
        for name, v in items.items():
            a = QAction(name, sub, checkable=True, checked=abs(v - current) < .01)
            a.triggered.connect(lambda _=False, v=v: fn(v))
            group.addAction(a)
            sub.addAction(a)

    choices("大小", SIZES, cat.scale, cat.set_scale)
    choices("鍵面文字", LABEL_MODES, cat.label_mode, cat.set_label_mode)
    choices("透明度", {"100%": 1.0, "80%": .8, "60%": .6, "40%": .4}, cat.windowOpacity(), cat.set_opacity)
    lock = m.addAction("鎖定（滑鼠可穿透）")
    lock.setCheckable(True)
    lock.setChecked(cat.locked)
    lock.toggled.connect(cat.set_locked)
    m.addAction("回到右下角", cat.go_home)
    show = m.addAction("顯示小貓")
    show.setCheckable(True)
    show.setChecked(True)
    show.toggled.connect(cat.setVisible)
    m.addSeparator()
    m.addAction("結束", QApplication.quit)
    return m


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    lock = QLockFile(QDir.tempPath() + "/typing_cat.lock")
    if not lock.tryLock(100):
        return                      # 已經有一隻貓在跑了
    if sys.platform != "win32":
        sys.exit("這個程式只支援 Windows")
    cat = CatWidget(windows_reader(), windows_ime_reader())
    cat.menu = build_menu(cat)
    icon = make_icon(cat)
    app.setWindowIcon(icon)
    tray = QSystemTrayIcon(icon)
    tray.setToolTip("Typing Cat")
    tray.setContextMenu(cat.menu)
    tray.show()
    cat.show()                      # 顯示時會自己開始計時
    app.exec()


if __name__ == "__main__":
    main()
