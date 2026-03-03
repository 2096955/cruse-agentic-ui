# Copyright © 2025-2026 Cognizant Technology Solutions Corp, www.cognizant.com.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# END COPYRIGHT

import collections
import logging
import re
import threading
from time import time

# Patterns that indicate sensitive content that should not be streamed to clients
_SENSITIVE_PATTERNS = re.compile(
    r"(api[_-]?key|secret|password|passwd|token|credential|authorization|fernet"
    r"|private.?key|access.?key|client.?secret|signing.?key|connection.?string"
    r"|DATABASE_URL|Bearer ey)"
    r"|Traceback \(most recent call last\)"
    r"|File \"/"       # Unix-style traceback paths
    r"|File \"[A-Z]:", # Windows-style traceback paths
    re.IGNORECASE,
)


class LogRingBuffer(logging.Handler):
    """A logging handler that buffers records into a fixed-size ring buffer for real-time streaming."""

    def __init__(self, maxlen: int = 500):
        super().__init__()
        self._buffer: collections.deque = collections.deque(maxlen=maxlen)
        self._lock = threading.Lock()

    @staticmethod
    def _is_sensitive(message: str) -> bool:
        """Check if a log message contains sensitive information."""
        return bool(_SENSITIVE_PATTERNS.search(message))

    def emit(self, record: logging.LogRecord):
        """Append a structured log entry to the ring buffer.

        Filters out entries that may contain sensitive data such as API keys,
        stack traces with file paths, or credentials.

        :param record: The log record to capture.
        """
        message = self.format(record)
        if self._is_sensitive(message):
            return

        entry = {
            "timestamp": time(),
            "level": record.levelname,
            "logger": record.name,
            "message": message,
        }
        with self._lock:
            self._buffer.append(entry)

    def drain(self) -> list[dict]:
        """Return and clear all buffered entries.

        :return: List of log entry dicts.
        """
        with self._lock:
            entries = list(self._buffer)
            self._buffer.clear()
        return entries
