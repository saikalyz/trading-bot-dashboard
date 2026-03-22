"""
core/state_log_handler.py
Custom logging handler that feeds all log records into SharedState.recent_logs.
Installed by config/logging_config.install_state_log_handler() after state is ready.
"""
import logging
from datetime import datetime, timezone


class StateLogHandler(logging.Handler):
    """
    A logging.Handler subclass that calls state.add_log() on every log record.
    Attached to the root logger so every module's logger auto-populates recent_logs.
    """

    def __init__(self, state_instance) -> None:
        super().__init__()
        self._state = state_instance

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = record.levelname  # INFO | WARNING | ERROR | DEBUG | CRITICAL
            module = record.name
            message = self.format(record)
            self._state.add_log(level, module, message)
        except Exception:
            # Never let a logging handler crash the process
            self.handleError(record)
