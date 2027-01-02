"""Store complete transcripts and their compacted model context as local JSON."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from model_library import download_lock


def history_for_workspace(history, workspace):
    if workspace is None:
        return history
    key = sha256(os.fsencode(os.path.normcase(workspace))).hexdigest()
    return history.parent / ".workspace-cache" / key


def new_chat():
    return {
        "version": 1, "id": str(uuid4()), "title": "New chat",
        "created": datetime.now(timezone.utc).isoformat(), "updated": None, "model": "",
        "messages": [], "context": {"summary": "", "turns": []},
    }


def fork_before_prompt(chat, index):
    messages = deepcopy(chat["messages"][:index])
    turns = [(user["content"], reply["content"]) for user, reply in zip(messages, messages[1:])
             if user["role"] == "user" and reply["role"] == "assistant" and reply["content"]
             and reply.get("status") not in ("error", "queued", "pending")]
    branch = new_chat()
    branch.update(title=chat["title"][:78] + " (restored)", model=chat.get("model", ""), messages=messages,
                  context={"summary": "", "turns": turns})
    return branch


def chat_path(directory, chat_id):
    if not isinstance(chat_id, str) or str(UUID(chat_id)) != chat_id:
        raise ValueError("Invalid chat ID.")
    return directory / f"{chat_id}.json"


def text_list(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def text_pairs(value):
    return isinstance(value, list) and all(text_list(item) and len(item) == 2 for item in value)


def load_chat(directory, chat_id):
    path = chat_path(directory, chat_id)
    with path.open(encoding="utf-8") as source:
        chat = json.load(source)
    try:
        if chat["version"] != 1 or chat["id"] != chat_id or not isinstance(chat["title"], str):
            raise ValueError
        datetime.fromisoformat(chat["created"])
        datetime.fromisoformat(chat["updated"])
        context = chat["context"]
        if not isinstance(context["summary"], str) or not text_pairs(context["turns"]):
            raise ValueError
        if not isinstance(chat["messages"], list):
            raise ValueError
        for message in chat["messages"]:
            if message["role"] not in ("user", "assistant") or not isinstance(message["content"], str):
                raise ValueError
            if not (text_list(message.get("files", [])) and text_list(message.get("notices", []))
                    and text_pairs(message.get("sources", []))):
                raise ValueError
            if any(not isinstance(message.get(key, ""), str)
                   for key in ("model", "approach", "skill", "agent", "status", "error", "topic", "query", "speed")):
                raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError("This chat file is unreadable.") from error
    return chat


def list_chats(directory):
    entries = []
    for path in directory.glob("*.json"):
        try:
            chat = load_chat(directory, path.stem)
            updated = datetime.fromisoformat(chat["updated"]).astimezone()
        except (OSError, ValueError, RecursionError, OverflowError):
            continue
        entries.append((chat["id"], chat["title"], updated))
    return sorted(entries, key=lambda item: item[2], reverse=True)


def chat_groups(entries, today):
    groups = {"Today": [], "Yesterday": [], "Older": []}
    yesterday = today - timedelta(days=1)
    for chat_id, title, updated in entries:
        date = updated.date()
        label = "Today" if date >= today else "Yesterday" if date == yesterday else "Older"
        groups[label].append((chat_id, title))
    return groups


def check_current(directory, chat, path):
    if chat["updated"] is None:
        if not path.exists():
            return
    elif path.is_file() and load_chat(directory, chat["id"])["updated"] == chat["updated"]:
        return
    raise RuntimeError("This chat changed in another window. Reopen it before editing.")


def save_chat(directory, chat):
    path = chat_path(directory, chat["id"])
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    updated = datetime.now(timezone.utc).isoformat()
    staging = None
    with download_lock(directory / ".lock", "History is being saved in another window. Try again."):
        check_current(directory, chat, path)
        try:
            with NamedTemporaryFile("w", encoding="utf-8", dir=directory, prefix=".chat-", delete=False) as output:
                staging = output.name
                json.dump({**chat, "updated": updated}, output, ensure_ascii=False)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            os.replace(staging, path)
        finally:
            if staging is not None and os.path.exists(staging):
                os.unlink(staging)
    chat["updated"] = updated


def delete_chat(directory, chat):
    path = chat_path(directory, chat["id"])
    with download_lock(directory / ".lock", "History is being saved in another window. Try again."):
        check_current(directory, chat, path)
        path.unlink()


def move_chat(directory, destination, chat):
    path = chat_path(directory, chat["id"])
    target = destination / path.name
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    with download_lock(directory / ".lock", "Chat history is busy."), download_lock(destination / ".lock", "Destination is busy."):
        check_current(directory, chat, path)
        if target.exists():
            raise RuntimeError("This chat already exists at the destination.")
        path.rename(target)
