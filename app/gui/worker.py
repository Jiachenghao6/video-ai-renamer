"""后台批处理线程：在 QThread 里跑 processor.run_batch，通过信号回传进度，避免阻塞 UI。"""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from ..core import processor
from ..engines import registry
from ..models import Batch, RenameRecord


class ModelListWorker(QThread):
    """后台拉取模型列表，避免网络请求阻塞 UI。"""
    done = Signal(list)
    failed = Signal(str)

    def __init__(self, engine_key: str, api_key: str = "", base_url: str = "", parent=None):
        super().__init__(parent)
        self._engine_key = engine_key
        self._api_key = api_key
        self._base_url = base_url

    def run(self) -> None:
        try:
            models = registry.list_models(self._engine_key, api_key=self._api_key, base_url=self._base_url)
            self.done.emit(models)
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


class BatchWorker(QThread):
    # (已完成数, 总数, 当前记录)
    progress = Signal(int, int, RenameRecord)
    # 整批完成: 传回 Batch
    finished_ok = Signal(Batch)
    # 出错（如 Ollama 未启动 / 模型缺失）: 错误信息
    failed = Signal(str)

    def __init__(self, folders: list[str], engine_key: str, model: str,
                 recursive: bool, skip_named: bool,
                 api_key: str = "", base_url: str = "",
                 api_keys: list[str] | None = None, auto_route: bool = False,
                 frame_opts: dict | None = None, rpm: int = 0,
                 reference: list[bytes] | None = None, self_tag: str = "",
                 self_threshold: int = 60, extract_audio: bool = False,
                 detect_log: bool = False, log_only: bool = False,
                 log_threshold: int = 60, parent=None):
        super().__init__(parent)
        self._folders = folders
        self._engine_key = engine_key
        self._model = model
        self._recursive = recursive
        self._skip_named = skip_named
        self._api_key = api_key
        self._base_url = base_url
        self._api_keys = api_keys or ([api_key] if api_key else [])
        self._auto_route = auto_route
        self._frame_opts = frame_opts or {}
        self._rpm = rpm
        self._reference = reference or []
        self._self_tag = self_tag
        self._self_threshold = self_threshold
        self._extract_audio = extract_audio
        self._detect_log = detect_log
        self._log_only = log_only
        self._log_threshold = log_threshold
        self._stop = False

    def request_stop(self) -> None:
        self._stop = True

    def run(self) -> None:  # 在子线程执行
        try:
            if self._log_only:
                # 只扫描 Log：纯本地、不需要引擎/API Key
                batch = processor.run_log_scan(
                    self._folders,
                    recursive=self._recursive,
                    frame_opts=self._frame_opts,
                    log_threshold=self._log_threshold,
                    progress_cb=lambda done, total, rec: self.progress.emit(done, total, rec),
                    should_stop=lambda: self._stop,
                )
                self.finished_ok.emit(batch)
                return
            engine = registry.get_engine(
                self._engine_key, model=self._model,
                api_key=self._api_key, base_url=self._base_url,
                api_keys=self._api_keys, auto_route=self._auto_route,
            )
            batch = processor.run_batch(
                self._folders,
                engine,
                recursive=self._recursive,
                skip_named=self._skip_named,
                frame_opts=self._frame_opts,
                rpm=self._rpm,
                reference=self._reference,
                self_tag=self._self_tag,
                self_threshold=self._self_threshold,
                extract_audio=self._extract_audio,
                detect_log=self._detect_log,
                log_threshold=self._log_threshold,
                progress_cb=lambda done, total, rec: self.progress.emit(done, total, rec),
                should_stop=lambda: self._stop,
            )
            self.finished_ok.emit(batch)
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))
