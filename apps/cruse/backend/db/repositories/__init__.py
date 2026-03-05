# Copyright 2024 CRUSE Contributors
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

"""CRUSE database repository layer — SQLAlchemy 2.0 async repositories."""

from apps.cruse.backend.db.repositories.api_key_repo import ApiKeyRepository
from apps.cruse.backend.db.repositories.conversation_repo import ConversationRepository
from apps.cruse.backend.db.repositories.feedback_repo import FeedbackRepository
from apps.cruse.backend.db.repositories.message_repo import MessageRepository
from apps.cruse.backend.db.repositories.preference_repo import PreferenceRepository
from apps.cruse.backend.db.repositories.request_log_repo import RequestLogRepository
from apps.cruse.backend.db.repositories.usage_repo import UsageRepository
from apps.cruse.backend.db.repositories.user_repo import UserRepository

__all__ = [
    "ApiKeyRepository",
    "ConversationRepository",
    "FeedbackRepository",
    "MessageRepository",
    "PreferenceRepository",
    "RequestLogRepository",
    "UsageRepository",
    "UserRepository",
]
