"""主窗口（macOS 玻璃态外壳）。"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QMainWindow, QFrame, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QLineEdit, QComboBox, QCheckBox, QSpinBox, QTableWidget, QTableWidgetItem,
    QProgressBar, QFileDialog, QMessageBox, QHeaderView, QAbstractItemView, QSizeGrip,
)

from .. import config
from ..settings import Settings, reference_dir, list_reference_photos
from ..core import history as history_mod
from ..core import renamer as renamer_mod
from ..core import frames as frames_mod
from ..core.ledger import Ledger
from ..core.scanner import scan_videos_multi, display_name_multi
from ..engines import registry
from ..models import Batch, RenameRecord
from .worker import BatchWorker, ModelListWorker
from .chrome import TitleBar
from .theme import soft_shadow

COL_ORIGINAL = 0
COL_ARROW = 1
COL_NEW = 2
COL_STATUS = 3

WINDOW_TITLE = "视频素材 AI 重命名工具"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1060, 700)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._settings = Settings()
        self._active_engine: str | None = None
        self._folders: list[str] = []
        self._paths: list[str] = []
        self._worker: BatchWorker | None = None
        self._current_batch: Batch | None = None
        self._row_record: dict[int, RenameRecord] = {}
        self._loading = False
        self._log_scan_mode = False  # 当前批次是否为「只扫描 Log」
        self._key_loading = False  # 程序化填充 key 控件时不回写设置
        self._ready = False  # 初始化期间不触发自动保存

        # 文本框改动延迟写盘（防每次按键都写）
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(600)
        self._save_timer.timeout.connect(self._autosave)

        self._build_shell()
        idx = self.engine_combo.findData(self._settings.engine)
        if idx >= 0:
            self.engine_combo.setCurrentIndex(idx)
        self._on_engine_changed()
        self._refresh_undo_button()
        self._connect_autosave()
        self._ready = True  # 此后任何设置改动都立即记录到磁盘

    # --------------------------------------------------------------- 外壳
    def _build_shell(self) -> None:
        container = QWidget()
        container.setAttribute(Qt.WA_TranslucentBackground)
        self.setCentralWidget(container)
        outer = QVBoxLayout(container)
        outer.setContentsMargins(26, 22, 26, 30)  # 给极轻投影留出空间

        surface = QFrame(objectName="Surface")
        soft_shadow(surface)  # 极轻，几乎无感
        outer.addWidget(surface)

        glay = QVBoxLayout(surface)
        glay.setContentsMargins(0, 0, 0, 0)
        glay.setSpacing(0)
        _icon = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets", "icon.ico")
        glay.addWidget(TitleBar(self, WINDOW_TITLE, icon_path=_icon))

        body = QWidget()
        glay.addWidget(body, 1)
        self._build_body(body)

    # ------------------------------------------------------------------ UI
    def _build_body(self, body: QWidget) -> None:
        root = QVBoxLayout(body)
        root.setContentsMargins(28, 6, 28, 22)
        root.setSpacing(16)

        # 文件夹行
        frow = QHBoxLayout()
        frow.setSpacing(12)
        lbl_folder = QLabel("待处理文件夹", objectName="SectionLabel")
        lbl_folder.setFixedWidth(72)
        frow.addWidget(lbl_folder)
        self.folder_edit = QLineEdit()
        self.folder_edit.setReadOnly(True)
        self.folder_edit.setPlaceholderText("添加一个或多个文件夹，或直接把文件夹拖到窗口里")
        frow.addWidget(self.folder_edit, 1)
        self.choose_btn = QPushButton("添加文件夹…")
        self.choose_btn.setToolTip("可多次添加不同文件夹一起处理")
        self.choose_btn.setCursor(Qt.PointingHandCursor)
        self.choose_btn.clicked.connect(self._choose_folder)
        frow.addWidget(self.choose_btn)
        self.clear_folders_btn = QPushButton("清空")
        self.clear_folders_btn.setToolTip("清空已添加的文件夹")
        self.clear_folders_btn.setCursor(Qt.PointingHandCursor)
        self.clear_folders_btn.clicked.connect(self._clear_folders)
        frow.addWidget(self.clear_folders_btn)
        root.addLayout(frow)

        # 选项行：引擎 / 模型 / 递归 / 跳过
        opt = QHBoxLayout()
        opt.setSpacing(8)
        lbl_engine = QLabel("引擎", objectName="SectionLabel")
        lbl_engine.setFixedWidth(72)
        opt.addWidget(lbl_engine)
        self.engine_combo = QComboBox()
        for key, name in registry.available_engines().items():
            self.engine_combo.addItem(name, userData=key)
        self.engine_combo.currentIndexChanged.connect(self._on_engine_changed)
        opt.addWidget(self.engine_combo)

        opt.addSpacing(10)
        opt.addWidget(QLabel("模型", objectName="SectionLabel"))
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setMinimumWidth(190)
        opt.addWidget(self.model_combo)
        self.refresh_btn = QPushButton("↻ 刷新模型")
        self.refresh_btn.setToolTip("拉取当前可用模型（云端查官方接口；本地列已下载模型）")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.clicked.connect(self._refresh_models)
        opt.addWidget(self.refresh_btn)

        opt.addSpacing(16)
        self.recursive_cb = QCheckBox("包含子文件夹")
        self.recursive_cb.setChecked(config.RECURSIVE_DEFAULT)
        self.recursive_cb.toggled.connect(lambda _: self._load_folder_into_table())
        opt.addWidget(self.recursive_cb)

        self.skip_named_cb = QCheckBox("跳过已命名")
        self.skip_named_cb.setChecked(config.SKIP_NAMED_DEFAULT)
        opt.addWidget(self.skip_named_cb)
        opt.addStretch(1)
        root.addLayout(opt)

        # 抽帧设置行
        fr = QHBoxLayout()
        fr.setSpacing(8)
        lbl_frame = QLabel("抽帧", objectName="SectionLabel")
        lbl_frame.setFixedWidth(72)
        fr.addWidget(lbl_frame)
        self.frame_mode_combo = QComboBox()
        self.frame_mode_combo.addItem("智能选帧（剔除模糊/黑帧）", userData="smart")
        self.frame_mode_combo.addItem("简单均匀抽帧", userData="simple")
        self.frame_mode_combo.currentIndexChanged.connect(self._on_frame_mode_changed)
        fr.addWidget(self.frame_mode_combo)

        fr.addSpacing(10)
        fr.addWidget(QLabel("帧数", objectName="SectionLabel"))
        self.frame_count_spin = QSpinBox()
        self.frame_count_spin.setRange(*config.FRAME_COUNT_RANGE)
        self.frame_count_spin.setValue(self._settings.frame_count)
        fr.addWidget(self.frame_count_spin)
        self.frame_auto_cb = QCheckBox("按时长自动")
        self.frame_auto_cb.setToolTip("按视频时长自动决定帧数：短片少抽、长片多抽")
        self.frame_auto_cb.setChecked(self._settings.frame_auto)
        self.frame_auto_cb.toggled.connect(self._on_frame_auto_changed)
        fr.addWidget(self.frame_auto_cb)

        fr.addSpacing(10)
        self.cand_label = QLabel("候选", objectName="SectionLabel")
        fr.addWidget(self.cand_label)
        self.frame_cand_spin = QSpinBox()
        self.frame_cand_spin.setRange(*config.FRAME_CANDIDATES_RANGE)
        self.frame_cand_spin.setValue(self._settings.frame_candidates)
        self.frame_cand_spin.setToolTip("智能模式下先抽多少张候选帧，从中挑最优")
        fr.addWidget(self.frame_cand_spin)

        fr.addSpacing(10)
        fr.addWidget(QLabel("分辨率", objectName="SectionLabel"))
        self.frame_width_spin = QSpinBox()
        self.frame_width_spin.setRange(*config.FRAME_WIDTH_RANGE)
        self.frame_width_spin.setSingleStep(128)
        self.frame_width_spin.setValue(self._settings.frame_max_width)
        self.frame_width_spin.setToolTip("帧的最大宽度（像素），越大越清晰但越慢")
        fr.addWidget(self.frame_width_spin)

        fr.addSpacing(10)
        self.audio_cb = QCheckBox("附带音频")
        self.audio_cb.setToolTip(
            "抽帧的同时抽取低码率音频一起发给模型，结合人声/对话辅助识别（仅云端模型有效，"
            f"只取前 {config.AUDIO_MAX_SECONDS // 60} 分钟）"
        )
        self.audio_cb.setChecked(self._settings.extract_audio)
        fr.addWidget(self.audio_cb)

        fr.addSpacing(10)
        self.detect_log_cb = QCheckBox("检测 Log")
        self.detect_log_cb.setToolTip(
            f"用画面启发式（低饱和+低对比+黑位抬高）判断是否 Log/flat 素材，"
            f"是则在文件名末尾加「{config.LOG_TAG}」标记，方便之后挑出来调色还原"
        )
        self.detect_log_cb.setChecked(self._settings.detect_log)
        fr.addWidget(self.detect_log_cb)
        self.log_threshold_spin = QSpinBox()
        self.log_threshold_spin.setRange(*config.LOG_SCORE_RANGE)
        self.log_threshold_spin.setValue(self._settings.log_threshold)
        self.log_threshold_spin.setToolTip(
            "Log 判定阈值：画面打分（0-100）≥ 此值判为 Log。\n"
            "调低更容易命中（抓漏判），调高更严格（防误判）。\n"
            "「只扫描 Log」的结果会显示每个视频的分数，可据此校准。"
        )
        fr.addWidget(self.log_threshold_spin)

        fr.addSpacing(10)
        fr.addWidget(QLabel("速率", objectName="SectionLabel"))
        self.rpm_spin = QSpinBox()
        self.rpm_spin.setRange(*config.RPM_RANGE)
        self.rpm_spin.setValue(self._settings.rpm)
        self.rpm_spin.setSpecialValueText("不限")  # 0 显示「不限」
        self.rpm_spin.setSuffix(" /分")
        self.rpm_spin.setToolTip("每分钟最多请求数，防止触发云端限流（如 Gemini 免费层约 15，设 14 较稳）。0=不限")
        fr.addWidget(self.rpm_spin)
        fr.addStretch(1)
        root.addLayout(fr)

        # 应用保存的抽帧模式并联动候选可用性
        mi = self.frame_mode_combo.findData(self._settings.frame_mode)
        if mi >= 0:
            self.frame_mode_combo.setCurrentIndex(mi)
        self._on_frame_mode_changed()
        self._on_frame_auto_changed()

        # 本人识别行
        pr = QHBoxLayout()
        pr.setSpacing(8)
        lbl_self = QLabel("本人识别", objectName="SectionLabel")
        lbl_self.setFixedWidth(72)
        pr.addWidget(lbl_self)
        self.flag_self_cb = QCheckBox("识别到本人时标注")
        self.flag_self_cb.setToolTip("用你的参考照片比对画面人物，疑似本人则在文件名加标记")
        self.flag_self_cb.setChecked(self._settings.flag_self)
        pr.addWidget(self.flag_self_cb)
        pr.addSpacing(10)
        pr.addWidget(QLabel("标记名", objectName="SectionLabel"))
        self.self_tag_edit = QLineEdit()
        self.self_tag_edit.setText(self._settings.self_tag)
        self.self_tag_edit.setMaximumWidth(90)
        pr.addWidget(self.self_tag_edit)
        pr.addSpacing(10)
        pr.addWidget(QLabel("相似阈值", objectName="SectionLabel"))
        self.self_threshold_spin = QSpinBox()
        self.self_threshold_spin.setRange(*config.SELF_THRESHOLD_RANGE)
        self.self_threshold_spin.setValue(self._settings.self_threshold)
        self.self_threshold_spin.setSuffix(" %")
        self.self_threshold_spin.setToolTip("相似度≥此值才算本人。化妆/换造型常变可调低些（如 50）；越高越严格")
        pr.addWidget(self.self_threshold_spin)
        pr.addSpacing(10)
        self.add_photos_btn = QPushButton("本人照片…")
        self.add_photos_btn.setCursor(Qt.PointingHandCursor)
        self.add_photos_btn.clicked.connect(self._add_photos)
        pr.addWidget(self.add_photos_btn)
        self.photos_label = QLabel("", objectName="SectionLabel")
        self.photos_label.setToolTip("照片保存在本机用户目录，绝不上传 git")
        pr.addWidget(self.photos_label)
        pr.addStretch(1)
        root.addLayout(pr)
        self._update_photos_label()

        # API 行（仅云端引擎显示）
        self.api_container = QWidget()
        api = QHBoxLayout(self.api_container)
        api.setContentsMargins(0, 0, 0, 0)
        api.setSpacing(8)
        lbl_key = QLabel("API Key", objectName="SectionLabel")
        lbl_key.setFixedWidth(72)
        api.addWidget(lbl_key)
        # 多 key：下拉切换 + 名称 + 值 + 增删 + 自动路由
        self.key_combo = QComboBox()
        self.key_combo.setMinimumWidth(96)
        self.key_combo.setToolTip("在多个已保存的 API Key 之间切换")
        self.key_combo.currentIndexChanged.connect(self._on_key_selected)
        api.addWidget(self.key_combo)
        self.key_name_edit = QLineEdit()
        self.key_name_edit.setPlaceholderText("名称")
        self.key_name_edit.setMaximumWidth(84)
        self.key_name_edit.setToolTip("给这个 Key 起个名字，方便区分")
        api.addWidget(self.key_name_edit)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("粘贴 API Key（仅本机保存）")
        api.addWidget(self.key_edit, 1)
        self.show_key_cb = QCheckBox("显示")
        self.show_key_cb.toggled.connect(
            lambda on: self.key_edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
        )
        api.addWidget(self.show_key_cb)
        self.add_key_btn = QPushButton("＋ 新增")
        self.add_key_btn.setCursor(Qt.PointingHandCursor)
        self.add_key_btn.setToolTip("新增一个 API Key")
        self.add_key_btn.clicked.connect(self._add_key)
        api.addWidget(self.add_key_btn)
        self.del_key_btn = QPushButton("✕ 删除")
        self.del_key_btn.setCursor(Qt.PointingHandCursor)
        self.del_key_btn.setToolTip("删除当前选中的 API Key")
        self.del_key_btn.clicked.connect(self._del_key)
        api.addWidget(self.del_key_btn)
        self.auto_route_cb = QCheckBox("限额自动切换")
        self.auto_route_cb.setToolTip("某个 Key 被限额(429)时自动换用下一个，直到全部被限额")
        self.auto_route_cb.setChecked(self._settings.auto_route)
        api.addWidget(self.auto_route_cb)
        self.baseurl_label = QLabel("接口地址", objectName="SectionLabel")
        api.addWidget(self.baseurl_label)
        self.baseurl_edit = QLineEdit()
        self.baseurl_edit.setPlaceholderText("https://.../v1")
        self.baseurl_edit.setMinimumWidth(220)
        api.addWidget(self.baseurl_edit, 1)
        root.addWidget(self.api_container)

        # 发丝分隔线
        divider = QFrame(objectName="Divider")
        divider.setFixedHeight(1)
        root.addWidget(divider)

        # === 结果表格 ===
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["原名 / 相对路径", "", "新名（可双击修改）", "状态"])
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(COL_ORIGINAL, QHeaderView.Stretch)
        header.setSectionResizeMode(COL_ARROW, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COL_NEW, QHeaderView.Stretch)
        header.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.table.itemChanged.connect(self._on_item_changed)
        root.addWidget(self.table, 1)

        # === 进度 ===
        prog_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        prog_row.addWidget(self.progress, 1)
        self.progress_label = QLabel("就绪", objectName="SectionLabel")
        prog_row.addWidget(self.progress_label)
        root.addLayout(prog_row)

        # === 底部按钮 + 调整大小手柄 ===
        btn_row = QHBoxLayout()
        self.start_btn = QPushButton("开始处理", objectName="PrimaryBtn")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self._start)
        self.start_btn.setEnabled(False)
        btn_row.addWidget(self.start_btn)
        self.log_scan_btn = QPushButton("只扫描 Log")
        self.log_scan_btn.setToolTip(
            "只检测画面是否 Log/flat（纯本地、不调用 AI、不需 API Key），"
            "是则在文件名末尾加「log」标记；对已命名过的文件也生效，方便之后挑出来调色还原"
        )
        self.log_scan_btn.setCursor(Qt.PointingHandCursor)
        self.log_scan_btn.clicked.connect(self._start_log_scan)
        self.log_scan_btn.setEnabled(False)
        btn_row.addWidget(self.log_scan_btn)
        self.undo_btn = QPushButton("撤销上一批")
        self.undo_btn.setCursor(Qt.PointingHandCursor)
        self.undo_btn.clicked.connect(self._undo)
        btn_row.addWidget(self.undo_btn)
        btn_row.addStretch(1)
        grip = QSizeGrip(self)
        btn_row.addWidget(grip, 0, Qt.AlignBottom | Qt.AlignRight)
        root.addLayout(btn_row)

    # ------------------------------------------------------------ 抽帧设置
    def _on_frame_mode_changed(self, *_args) -> None:
        smart = self.frame_mode_combo.currentData() == "smart"
        # 候选数只在智能模式有意义
        self.cand_label.setEnabled(smart)
        self.frame_cand_spin.setEnabled(smart)

    def _on_frame_auto_changed(self, *_args) -> None:
        # 自动决定帧数时，禁用手动帧数输入
        self.frame_count_spin.setEnabled(not self.frame_auto_cb.isChecked())

    def _frame_opts(self) -> dict:
        return {
            "mode": self.frame_mode_combo.currentData(),
            "count": self.frame_count_spin.value(),
            "candidates": self.frame_cand_spin.value(),
            "max_width": self.frame_width_spin.value(),
            "auto": self.frame_auto_cb.isChecked(),
        }

    # ------------------------------------------------------------ 本人识别
    def _add_photos(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择本人照片（可多选）", "",
            "图片 (*.jpg *.jpeg *.png *.webp *.bmp)",
        )
        if not files:
            return
        dst = reference_dir()
        copied = 0
        for f in files:
            if frames_mod.compress_image_file(f, dst):  # 入库即压缩，十兆原图压到几百 KB
                copied += 1
        self._update_photos_label()
        if copied and not self.flag_self_cb.isChecked():
            self.flag_self_cb.setChecked(True)  # 加了照片自动开启标注

    def _update_photos_label(self) -> None:
        n = len(list_reference_photos())
        self.photos_label.setText(f"已添加 {n} 张" if n else "未添加照片")

    def _load_reference_bytes(self) -> list[bytes]:
        """加载本人参考照片为 JPEG 字节（最多 3 张，控制 token）。"""
        out = []
        for p in list_reference_photos()[:3]:
            b = frames_mod.encode_image_file(p, self.frame_width_spin.value())
            if b:
                out.append(b)
        return out

    # ----------------------------------------------------- 引擎/模型联动
    def _current_engine_key(self) -> str:
        return self.engine_combo.currentData() or config.ENGINE

    def _capture(self, engine_key: str | None) -> None:
        if not engine_key:
            return
        spec = registry.engine_spec(engine_key)
        self._settings.models[engine_key] = self.model_combo.currentText().strip()
        if spec.get("needs_key"):
            self._save_key_fields_into(engine_key)
        if spec.get("needs_base_url"):
            self._settings.custom_base_url = self.baseurl_edit.text().strip()

    def _on_engine_changed(self, *_args) -> None:
        key = self._current_engine_key()
        if self._active_engine and self._active_engine != key:
            self._capture(self._active_engine)
        self._active_engine = key
        spec = registry.engine_spec(key)

        models = spec.get("models") or []
        default_model = config.OLLAMA_MODEL if spec["kind"] == "ollama" else (models[0] if models else "")
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(models)
        self.model_combo.setCurrentText(self._settings.model_for(key, default_model))
        self.model_combo.blockSignals(False)

        needs_key = spec.get("needs_key", False)
        self.api_container.setVisible(needs_key)
        if needs_key:
            self._rebuild_key_combo()
        needs_base = spec.get("needs_base_url", False)
        self.baseurl_label.setVisible(needs_base)
        self.baseurl_edit.setVisible(needs_base)
        if needs_base:
            self.baseurl_edit.setText(self._settings.custom_base_url or spec.get("base_url", ""))

    # ----------------------------------------------------- 多 API Key 管理
    @staticmethod
    def _key_label(i: int, k: dict) -> str:
        name = (k.get("name") or "").strip()
        return name if name else f"Key {i + 1}"

    def _rebuild_key_combo(self) -> None:
        """按当前引擎的保存列表重建 key 下拉，并载入选中项到输入框。"""
        eng = self._current_engine_key()
        keys = self._settings.keys_for(eng)
        self._key_loading = True
        self.key_combo.clear()
        for i, k in enumerate(keys):
            self.key_combo.addItem(self._key_label(i, k))
        if keys:
            self.key_combo.setCurrentIndex(self._settings.active_index(eng))
        self._key_loading = False
        self._load_active_key_into_fields()

    def _load_active_key_into_fields(self) -> None:
        eng = self._current_engine_key()
        keys = self._settings.keys_for(eng)
        self._key_loading = True
        if keys:
            idx = max(0, min(self.key_combo.currentIndex(), len(keys) - 1))
            self.key_name_edit.setText(keys[idx].get("name") or "")
            self.key_edit.setText(keys[idx].get("key") or "")
        else:
            self.key_name_edit.clear()
            self.key_edit.clear()
        has = bool(keys)
        self.key_name_edit.setEnabled(has)
        self.key_edit.setEnabled(has)
        self.del_key_btn.setEnabled(has)
        self._key_loading = False

    def _save_key_fields_into(self, engine: str) -> None:
        """把当前名称/值写回指定引擎选中的 key 条目（无条目但有值则新建）。"""
        keys = self._settings.keys_for(engine)
        name = self.key_name_edit.text().strip()
        val = self.key_edit.text().strip()
        idx = self.key_combo.currentIndex()
        if 0 <= idx < len(keys):
            keys[idx]["name"] = name
            keys[idx]["key"] = val
        elif val:
            keys.append({"name": name or "Key 1", "key": val})
            self._settings.active_key[engine] = len(keys) - 1

    def _on_key_selected(self, idx: int) -> None:
        if self._key_loading:
            return
        eng = self._current_engine_key()
        if idx >= 0:
            self._settings.active_key[eng] = idx
        self._load_active_key_into_fields()
        self._autosave()

    def _on_key_fields_changed(self, *_args) -> None:
        if self._key_loading:
            return
        eng = self._current_engine_key()
        keys = self._settings.keys_for(eng)
        idx = self.key_combo.currentIndex()
        if 0 <= idx < len(keys):
            keys[idx]["name"] = self.key_name_edit.text().strip()
            keys[idx]["key"] = self.key_edit.text().strip()
            self._key_loading = True
            self.key_combo.setItemText(idx, self._key_label(idx, keys[idx]))
            self._key_loading = False
        self._schedule_save()

    def _add_key(self) -> None:
        eng = self._current_engine_key()
        keys = self._settings.keys_for(eng)
        keys.append({"name": f"Key {len(keys) + 1}", "key": ""})
        self._settings.active_key[eng] = len(keys) - 1
        self._rebuild_key_combo()
        self.key_edit.setFocus()
        self._autosave()

    def _del_key(self) -> None:
        eng = self._current_engine_key()
        keys = self._settings.keys_for(eng)
        idx = self.key_combo.currentIndex()
        if 0 <= idx < len(keys):
            keys.pop(idx)
            self._settings.active_key[eng] = max(0, min(idx, len(keys) - 1))
            self._rebuild_key_combo()
            self._autosave()

    # ----------------------------------------------------- 刷新模型列表
    def _refresh_models(self) -> None:
        key = self._current_engine_key()
        spec = registry.engine_spec(key)
        api_key = self.key_edit.text().strip() if spec.get("needs_key") else ""
        base_url = self.baseurl_edit.text().strip() if spec.get("needs_base_url") else ""
        if spec.get("needs_key") and not api_key:
            QMessageBox.warning(self, "缺少 API Key", f"{spec['name']} 需要先填写 API Key 才能拉取模型列表。")
            return
        if spec.get("needs_base_url") and not base_url:
            QMessageBox.warning(self, "缺少接口地址", "自定义端点需要先填写接口地址。")
            return
        self.refresh_btn.setEnabled(False)
        self.progress_label.setText("正在拉取模型列表…")
        self._model_worker = ModelListWorker(key, api_key=api_key, base_url=base_url)
        self._model_worker.done.connect(self._on_models_fetched)
        self._model_worker.failed.connect(self._on_models_failed)
        self._model_worker.start()

    def _on_models_fetched(self, models: list) -> None:
        self.refresh_btn.setEnabled(True)
        if not models:
            self.progress_label.setText("未获取到模型")
            return
        current = self.model_combo.currentText().strip()
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(models)
        self.model_combo.setCurrentText(current if current else models[0])
        self.model_combo.blockSignals(False)
        self.progress_label.setText(f"已更新模型列表（{len(models)} 个）")

    def _on_models_failed(self, message: str) -> None:
        self.refresh_btn.setEnabled(True)
        self.progress_label.setText("拉取模型失败")
        QMessageBox.warning(self, "拉取模型列表失败", message)

    def _persist_settings(self) -> None:
        key = self._current_engine_key()
        self._capture(key)
        self._settings.engine = key
        self._settings.frame_mode = self.frame_mode_combo.currentData()
        self._settings.frame_count = self.frame_count_spin.value()
        self._settings.frame_candidates = self.frame_cand_spin.value()
        self._settings.frame_max_width = self.frame_width_spin.value()
        self._settings.frame_auto = self.frame_auto_cb.isChecked()
        self._settings.extract_audio = self.audio_cb.isChecked()
        self._settings.detect_log = self.detect_log_cb.isChecked()
        self._settings.log_threshold = self.log_threshold_spin.value()
        self._settings.rpm = self.rpm_spin.value()
        self._settings.flag_self = self.flag_self_cb.isChecked()
        self._settings.self_tag = self.self_tag_edit.text().strip()
        self._settings.self_threshold = self.self_threshold_spin.value()
        self._settings.auto_route = self.auto_route_cb.isChecked()
        self._settings.save()

    # ----------------------------------------------------- 改即存（自动保存）
    def _connect_autosave(self) -> None:
        """把所有设置控件的改动接到自动保存：离散控件即时存，文本框防抖后存。"""
        # 离散控件：改动即存
        self.engine_combo.currentIndexChanged.connect(self._autosave)
        self.model_combo.currentTextChanged.connect(self._autosave)
        self.frame_mode_combo.currentIndexChanged.connect(self._autosave)
        self.frame_count_spin.valueChanged.connect(self._autosave)
        self.frame_cand_spin.valueChanged.connect(self._autosave)
        self.frame_width_spin.valueChanged.connect(self._autosave)
        self.rpm_spin.valueChanged.connect(self._autosave)
        self.recursive_cb.toggled.connect(self._autosave)
        self.skip_named_cb.toggled.connect(self._autosave)
        self.frame_auto_cb.toggled.connect(self._autosave)
        self.audio_cb.toggled.connect(self._autosave)
        self.detect_log_cb.toggled.connect(self._autosave)
        self.log_threshold_spin.valueChanged.connect(self._autosave)
        self.flag_self_cb.toggled.connect(self._autosave)
        self.self_threshold_spin.valueChanged.connect(self._autosave)
        self.auto_route_cb.toggled.connect(self._autosave)
        # 文本框：防抖写盘，避免每次按键都写
        # key 名称/值改动先即时回写设置（_on_key_fields_changed 内部再防抖落盘）
        self.key_name_edit.textChanged.connect(self._on_key_fields_changed)
        self.key_edit.textChanged.connect(self._on_key_fields_changed)
        self.baseurl_edit.textChanged.connect(self._schedule_save)
        self.self_tag_edit.textChanged.connect(self._schedule_save)

    def _autosave(self, *_args) -> None:
        if self._ready:
            self._persist_settings()

    def _schedule_save(self, *_args) -> None:
        if self._ready:
            self._save_timer.start()

    def closeEvent(self, event):  # noqa: N802
        self._save_timer.stop()
        self._persist_settings()
        super().closeEvent(event)

    # ------------------------------------------------------------ 拖拽支持
    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802
        added = False
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if not p:
                continue
            folder = p if os.path.isdir(p) else os.path.dirname(p)
            if os.path.isdir(folder):
                added = self._add_folder(folder) or added
        if added:
            self._load_folder_into_table()
        event.acceptProposedAction()

    # -------------------------------------------------------------- 文件夹
    def _choose_folder(self) -> None:
        start = self._folders[-1] if self._folders else ""
        folder = QFileDialog.getExistingDirectory(self, "添加待处理文件夹", start)
        if folder and self._add_folder(folder):
            self._load_folder_into_table()

    def _add_folder(self, folder: str) -> bool:
        """把一个文件夹加入待处理列表（已存在则忽略）。返回是否真的新增。"""
        norm = os.path.normcase(os.path.abspath(folder))
        if any(os.path.normcase(os.path.abspath(f)) == norm for f in self._folders):
            return False
        self._folders.append(folder)
        self._update_folder_edit()
        return True

    def _clear_folders(self) -> None:
        self._folders = []
        self._paths = []
        self._update_folder_edit()
        self._loading = True
        self.table.setRowCount(0)
        self._loading = False
        self.start_btn.setEnabled(False)
        self.log_scan_btn.setEnabled(False)
        self.progress.setValue(0)
        self.progress_label.setText("")

    def _update_folder_edit(self) -> None:
        """只读框里显示已添加文件夹的摘要。"""
        n = len(self._folders)
        if n == 0:
            self.folder_edit.setText("")
        elif n == 1:
            self.folder_edit.setText(self._folders[0])
        else:
            names = "、".join(os.path.basename(f.rstrip("/\\")) or f for f in self._folders)
            self.folder_edit.setText(f"{n} 个文件夹：{names}")
        self.folder_edit.setToolTip("\n".join(self._folders))

    def _load_folder_into_table(self) -> None:
        if not self._folders:
            return
        self._current_batch = None
        self._row_record = {}
        recursive = self.recursive_cb.isChecked()
        self._paths = scan_videos_multi(self._folders, recursive=recursive)
        ledger = Ledger()

        self._loading = True
        self.table.setRowCount(0)
        named_count = 0
        for path in self._paths:
            processed = ledger.is_processed(path)
            if processed:
                named_count += 1
            self._append_row(display_name_multi(path, self._folders), "",
                             "已命名" if processed else "未命名", dim=processed)
        self._loading = False

        self.start_btn.setEnabled(len(self._paths) > 0)
        self.log_scan_btn.setEnabled(len(self._paths) > 0)
        self.progress.setValue(0)
        if self._paths:
            self.progress_label.setText(
                f"共 {len(self._paths)} 个 · 已命名 {named_count} · 未命名 {len(self._paths) - named_count}"
            )
        else:
            self.progress_label.setText("所选文件夹没有视频")

    def _append_row(self, original: str, new_name: str, status: str, dim: bool = False) -> int:
        row = self.table.rowCount()
        self.table.insertRow(row)

        item_o = QTableWidgetItem(original)
        item_o.setFlags(item_o.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, COL_ORIGINAL, item_o)

        item_a = QTableWidgetItem("→")
        item_a.setTextAlignment(Qt.AlignCenter)
        item_a.setFlags(item_a.flags() & ~Qt.ItemIsEditable)
        item_a.setForeground(QColor("#C0C0C4"))
        self.table.setItem(row, COL_ARROW, item_a)

        item_n = QTableWidgetItem(new_name)
        item_n.setFlags(item_n.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, COL_NEW, item_n)

        item_s = QTableWidgetItem(status)
        item_s.setFlags(item_s.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, COL_STATUS, item_s)

        if dim:
            gray = QColor(150, 150, 150)
            for col in (COL_ORIGINAL, COL_STATUS):
                self.table.item(row, col).setForeground(gray)
        return row

    # ---------------------------------------------------------------- 处理
    def _start(self) -> None:
        if not self._folders:
            return
        key = self._current_engine_key()
        spec = registry.engine_spec(key)
        model = self.model_combo.currentText().strip()
        base_url = self.baseurl_edit.text().strip() if spec.get("needs_base_url") else ""

        self._persist_settings()  # 先存，确保 settings 里的 key 列表/选中项最新
        api_keys = self._settings.ordered_keys(key) if spec.get("needs_key") else []
        auto_route = self.auto_route_cb.isChecked()

        if spec.get("needs_key") and not api_keys:
            QMessageBox.warning(self, "缺少 API Key", f"{spec['name']} 需要先填写至少一个 API Key。")
            return
        if spec.get("needs_base_url") and not base_url:
            QMessageBox.warning(self, "缺少接口地址", "自定义端点需要填写接口地址（base_url）。")
            return

        self._log_scan_mode = False
        # 本人识别：加载参考照片
        reference: list[bytes] = []
        self_tag = ""
        if self.flag_self_cb.isChecked():
            self_tag = self.self_tag_edit.text().strip()
            reference = self._load_reference_bytes()
            if not reference:
                QMessageBox.information(self, "本人识别", "已开启「识别到本人时标注」，但还没添加本人照片。\n本次将不进行本人比对。")

        self._set_busy(True)
        self._load_folder_into_table()
        total = self.table.rowCount()
        if total == 0:
            self._set_busy(False)
            return
        self.progress.setMaximum(total)
        self.progress.setValue(0)
        self.progress_label.setText(f"准备中… 共 {total} 个")

        self._worker = BatchWorker(
            list(self._folders), key, model,
            self.recursive_cb.isChecked(), self.skip_named_cb.isChecked(),
            api_key=(api_keys[0] if api_keys else ""), base_url=base_url,
            api_keys=api_keys, auto_route=auto_route,
            frame_opts=self._frame_opts(), rpm=self.rpm_spin.value(),
            reference=reference, self_tag=self_tag,
            self_threshold=self.self_threshold_spin.value(),
            extract_audio=self.audio_cb.isChecked(),
            detect_log=self.detect_log_cb.isChecked(),
            log_threshold=self.log_threshold_spin.value(),
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _start_log_scan(self) -> None:
        """只扫描 Log 并加 _log 标记：纯本地、不调用 AI、不需 API Key。"""
        if not self._folders:
            return
        self._log_scan_mode = True
        self._persist_settings()
        self._set_busy(True)
        self._load_folder_into_table()
        total = self.table.rowCount()
        if total == 0:
            self._set_busy(False)
            return
        self.progress.setMaximum(total)
        self.progress.setValue(0)
        self.progress_label.setText(f"扫描 Log 中… 共 {total} 个")

        self._worker = BatchWorker(
            list(self._folders), self._current_engine_key(), "",
            self.recursive_cb.isChecked(), self.skip_named_cb.isChecked(),
            frame_opts=self._frame_opts(),
            log_only=True,
            log_threshold=self.log_threshold_spin.value(),
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, done: int, total: int, record: RenameRecord) -> None:
        row = done - 1
        self._row_record[row] = record
        self._loading = True
        score = getattr(record, "log_score", -1)
        if record.skipped:
            if self._log_scan_mode:
                txt = f"{score} 分·非 Log" if score >= 0 else "已带 log·跳过"
            else:
                txt = "已命名·跳过"
            self._set_cell(row, COL_STATUS, txt)
        elif record.error:
            self._set_cell(row, COL_NEW, "")
            self._set_cell(row, COL_STATUS, f"失败：{record.error}")
        elif self._log_scan_mode:
            self._set_cell(row, COL_NEW, record.new_name)
            self._set_cell(row, COL_STATUS, f"Log {score} 分·已标记" if score >= 0 else "已加 log")
            item = self.table.item(row, COL_NEW)
            item.setFlags(item.flags() | Qt.ItemIsEditable)
        else:
            self._set_cell(row, COL_NEW, record.new_name)
            is_self = getattr(record.tags, "is_self", False)
            score = getattr(record.tags, "self_score", -1)
            if is_self:  # 命中本人：状态标橙色提醒，并显示相似度
                txt = f"完成 · 本人⚠ {score}%" if score >= 0 else "完成 · 本人⚠"
                self._set_cell(row, COL_STATUS, txt)
                self.table.item(row, COL_STATUS).setForeground(QColor("#BA7517"))
            else:
                self._set_cell(row, COL_STATUS, "完成")
            item = self.table.item(row, COL_NEW)
            item.setFlags(item.flags() | Qt.ItemIsEditable)
        self._loading = False
        self.progress.setValue(done)
        self.progress_label.setText(f"第 {done} / 共 {total}")

    def _on_finished(self, batch: Batch) -> None:
        self._current_batch = batch
        self._set_busy(False)
        ok = sum(1 for r in batch.records if not r.error and not r.skipped and r.new_path != r.original_path)
        skipped = sum(1 for r in batch.records if r.skipped)
        fail = sum(1 for r in batch.records if r.error)
        self.progress_label.setText(f"完成 · 成功 {ok} · 跳过 {skipped} · 失败 {fail}")
        self._refresh_undo_button()

    def _on_failed(self, message: str) -> None:
        self._set_busy(False)
        self.progress_label.setText("处理出错")
        QMessageBox.critical(self, "处理失败", message)

    def _set_busy(self, busy: bool) -> None:
        self.start_btn.setEnabled(not busy and self.table.rowCount() > 0)
        self.log_scan_btn.setEnabled(not busy and self.table.rowCount() > 0)
        self.choose_btn.setEnabled(not busy)
        self.clear_folders_btn.setEnabled(not busy)
        self.engine_combo.setEnabled(not busy)
        self.model_combo.setEnabled(not busy)
        self.refresh_btn.setEnabled(not busy)
        self.recursive_cb.setEnabled(not busy)
        self.skip_named_cb.setEnabled(not busy)
        self.api_container.setEnabled(not busy)
        self.frame_mode_combo.setEnabled(not busy)
        self.frame_count_spin.setEnabled(not busy)
        self.frame_width_spin.setEnabled(not busy)
        self.frame_cand_spin.setEnabled(not busy and self.frame_mode_combo.currentData() == "smart")
        self.cand_label.setEnabled(not busy and self.frame_mode_combo.currentData() == "smart")
        self.frame_auto_cb.setEnabled(not busy)
        self.audio_cb.setEnabled(not busy)
        self.detect_log_cb.setEnabled(not busy)
        self.log_threshold_spin.setEnabled(not busy)
        self.frame_count_spin.setEnabled(not busy and not self.frame_auto_cb.isChecked())
        self.rpm_spin.setEnabled(not busy)
        self.flag_self_cb.setEnabled(not busy)
        self.self_tag_edit.setEnabled(not busy)
        self.self_threshold_spin.setEnabled(not busy)
        self.add_photos_btn.setEnabled(not busy)
        self.undo_btn.setEnabled(not busy and history_mod.has_undoable_batch())

    def _set_cell(self, row: int, col: int, text: str) -> None:
        item = self.table.item(row, col)
        if item is not None:
            item.setText(text)

    # ------------------------------------------------------ 手动修改新名
    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._loading or item.column() != COL_NEW:
            return
        row = item.row()
        rec = self._row_record.get(row)
        if rec is None or rec.error or rec.skipped:
            return
        desired = item.text().strip()
        if not desired or desired == rec.new_name:
            return
        stem = os.path.splitext(desired)[0]
        try:
            new_path, new_name = renamer_mod.rename_file(rec.new_path, stem)
        except OSError as e:
            QMessageBox.warning(self, "改名失败", str(e))
            self._loading = True
            item.setText(rec.new_name)
            self._loading = False
            return
        rec.new_path, rec.new_name = new_path, new_name
        if new_name != desired:
            self._loading = True
            item.setText(new_name)
            self._loading = False
        if self._current_batch is not None:
            history_mod.save_batch(self._current_batch)

    # ---------------------------------------------------------------- 撤销
    def _undo(self) -> None:
        if not history_mod.has_undoable_batch():
            QMessageBox.information(self, "撤销", "没有可撤销的批次。")
            return
        confirm = QMessageBox.question(
            self, "撤销上一批",
            "确定要把最近一批重命名还原回原名吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return
        ok, fail, errors = history_mod.undo_latest_batch()
        msg = f"已还原 {ok} 个文件。"
        if fail:
            msg += f"\n{fail} 个失败：\n" + "\n".join(errors[:10])
        QMessageBox.information(self, "撤销完成", msg)
        if self._folders:
            self._load_folder_into_table()
        self._refresh_undo_button()

    def _refresh_undo_button(self) -> None:
        self.undo_btn.setEnabled(history_mod.has_undoable_batch())
