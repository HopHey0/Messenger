from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Account(ContractModel):
    id: UUID
    email: str
    email_verified: bool
    created_at: AwareDatetime


class Session(ContractModel):
    id: UUID
    access_token: str
    token_type: str
    expires_in: int


class Profile(ContractModel):
    user_id: UUID
    display_name: str
    avatar_file_id: UUID | None
    bio: str


class Contact(ContractModel):
    user_id: UUID
    created_at: AwareDatetime


class BlockedUser(ContractModel):
    user_id: UUID
    created_at: AwareDatetime


class Status(ContractModel):
    user_id: UUID
    state: Literal['online', 'offline']
    last_seen_at: AwareDatetime | None


class Typing(ContractModel):
    user_id: UUID
    is_typing: bool
    expires_at: AwareDatetime | None


class Chat(ContractModel):
    id: UUID
    type: Literal['private', 'group']
    name: str | None
    avatar_file_id: UUID | None
    created_at: AwareDatetime
    updated_at: AwareDatetime


class Member(ContractModel):
    user_id: UUID
    role: Literal['member', 'admin']
    joined_at: AwareDatetime


class Receipt(ContractModel):
    user_id: UUID
    state: Literal['sent', 'delivered', 'read']
    delivered_at: AwareDatetime | None
    read_at: AwareDatetime | None


class Message(ContractModel):
    id: UUID
    chat_id: UUID
    sender_id: UUID
    text: str
    attachment_ids: list[UUID]
    receipts: list[Receipt]
    pinned: bool
    created_at: AwareDatetime
    edited_at: AwareDatetime | None


class Reaction(ContractModel):
    user_id: UUID
    emoji: str


class Attachment(ContractModel):
    id: UUID
    file_id: UUID
    chat_id: UUID
    status: Literal['ready', 'processing', 'failed']
    operation_id: UUID | None


class Call(ContractModel):
    id: UUID
    chat_id: UUID
    initiator_id: UUID
    type: Literal['audio', 'video']
    status: Literal['active', 'finished']
    created_at: AwareDatetime
    finished_at: AwareDatetime | None


class CallParticipant(ContractModel):
    user_id: UUID
    joined_at: AwareDatetime


class File(ContractModel):
    id: UUID
    owner_id: UUID
    filename: str
    content_type: str
    size_bytes: int
    status: Literal['ready', 'processing', 'failed']
    created_at: AwareDatetime


class FileOperation(ContractModel):
    id: UUID
    status: Literal['processing', 'completed', 'failed']
    file_id: UUID
    error: str | None


class Story(ContractModel):
    id: UUID
    author_id: UUID
    file_id: UUID
    caption: str
    visibility: Literal['public', 'contacts']
    created_at: AwareDatetime
    expires_at: AwareDatetime


class Comment(ContractModel):
    id: UUID
    author_id: UUID
    text: str
    created_at: AwareDatetime


class Channel(ContractModel):
    id: UUID
    creator_id: UUID
    name: str
    description: str
    visibility: Literal['public', 'private']
    avatar_file_id: UUID | None
    created_at: AwareDatetime


class Post(ContractModel):
    id: UUID
    channel_id: UUID
    author_id: UUID
    text: str
    file_ids: list[UUID]
    created_at: AwareDatetime


class NotificationSettings(ContractModel):
    push_enabled: bool
    sound_enabled: bool
    preview_enabled: bool


class ChatNotificationSettings(ContractModel):
    chat_id: UUID
    enabled: bool


class Subscription(ContractModel):
    id: UUID
    user_id: UUID
    plan: Literal['monthly', 'yearly']
    status: Literal['pending', 'active', 'cancelled', 'expired', 'failed']
    auto_renew: bool
    starts_at: AwareDatetime | None
    expires_at: AwareDatetime | None


class PremiumAccess(ContractModel):
    user_id: UUID
    active: bool
    expires_at: AwareDatetime | None


class Payment(ContractModel):
    id: UUID
    subscription_id: UUID
    amount_minor: int
    currency: str
    status: Literal['pending', 'success', 'failed']
    created_at: AwareDatetime


class Error(ContractModel):
    code: str
    message: str


T = TypeVar('T')


class Page(ContractModel, Generic[T]):
    items: list[T]
    offset: int
    count: int
    total: int


def view(model, item):
    return model.model_validate({key: item[key] for key in model.model_fields}).model_dump(mode="json")
