"""The two true children: a chat's messages, and an artifact's versions with the artifacts read by them.

`Children` is one part of `objects.ObjectStore`: its lock and its other methods are that class's.
"""
from __future__ import annotations

from collections.abc import Iterable

from django.db.models import Count, F, Max, Q

from .models import objects as tables
from .models.objects import ARTIFACT_KINDS
from .objects_rows import _VERSION_COLUMNS, _artifact, _cut, _limit, _message, _rows, _version_of
from .objects_types import Artifact, ArtifactVersion, Message, _kind, _new_id, _one_of, _text


class Children:
    """What was said in a chat, and every body an artifact has had."""

    def add_message(self, chat_id: str, role: str, body: str = "", *,
                    seq: int | None = None) -> Message:
        """One turn in a chat. Numbered after the last one unless told which.

        Goes when the chat goes: this is one of the two things in this module
        that cascade. A `seq` the chat already has is refused by the database
        with Django's `IntegrityError`, and nothing is written.
        """
        with self._writing():
            self._must_be_there("chat", chat_id)
            if seq is None:
                top = tables.ChatMessage.objects.filter(chat_id=chat_id).aggregate(
                    top=Max("seq"))["top"]
                seq = int(top or 0) + 1
            made = Message(id=_new_id("message"), chat_id=chat_id, seq=seq,
                           role=role, body=body)
            tables.ChatMessage.objects.create(
                id=made.id, chat_id=made.chat_id, seq=made.seq, role=_text(made.role),
                body=_text(made.body))
        return made

    def messages(self, chat_id: str, *, limit: int = 500) -> list[Message]:
        """A chat's turns, in the order they were said."""
        rows = tables.ChatMessage.objects.filter(chat_id=chat_id).order_by("seq").values()
        return [_message(r) for r in _cut(rows, limit)]

    def last_said(self, chat_ids: Iterable[str]) -> dict[str, str]:
        """Who said the last thing in each of these chats (its role), by chat id.

        One query for a handful of chats, for the Control Room's "Left off"
        line, which says whether the person or Rouh spoke last.
        """
        ids = [str(one) for one in chat_ids if one]
        if not ids:
            return {}
        rows = (tables.ChatMessage.objects.filter(chat_id__in=ids)
                .order_by("chat_id", "-seq").distinct("chat_id")
                .values_list("chat_id", "role"))
        return {chat: str(role or "") for chat, role in rows}

    def message_counts(self, chat_ids=None) -> dict[str, int]:
        """How many turns each chat has, as one query rather than one per chat.

        The list of conversations says how much was said in each, and asking
        that chat by chat is a query per row of a list that is drawn on every
        change to any of them. `chat_ids` counts only those chats.
        """
        found = tables.ChatMessage.objects.order_by()
        if chat_ids is not None:
            found = found.filter(chat_id__in=list(chat_ids))
        rows = (found.values("chat_id")
                .annotate(said=Count("id")).values_list("chat_id", "said"))
        return {chat: int(said) for chat, said in rows}

    def add_version(self, artifact_id: str, *, body: str | None = None,
                    made_by_run: str | None = None,
                    version: int | None = None) -> ArtifactVersion:
        """A new version of an artifact, and the head moves to it.

        `made_by_run` is a note of which run wrote it and holds nothing in
        place: deleting that run leaves this version with its body and without
        a name against it.
        """
        with self._writing():
            self._must_be_there("artifact", artifact_id)
            if made_by_run is not None:
                self._must_be_there("run", made_by_run)
            if version is None:
                top = tables.ArtifactVersion.objects.filter(
                    artifact_id=artifact_id).aggregate(top=Max("version"))["top"]
                version = int(top or 0) + 1
            made = ArtifactVersion(artifact_id=artifact_id, version=version, body=body,
                                   made_by_run=made_by_run)
            tables.ArtifactVersion.objects.create(
                artifact_id=made.artifact_id, version=made.version, body=_text(made.body),
                made_by_run_id=made.made_by_run)
            tables.Artifact.objects.filter(id=artifact_id, head_version__lt=version).update(
                head_version=version)
        return made

    def rewrite_version(self, artifact_id: str, *, body: str,
                        version: int | None = None) -> ArtifactVersion | None:
        """Write over a version where it stands, adding none.

        The one thing `add_version` is wrong for: a card the person is typing
        into (`rouh/composing.py`), where every second of typing would
        otherwise be a revision of its own and the card's history would be a
        reel of keystrokes rather than what it said. Everything else that
        changes a card adds a version, because everything else is a change
        somebody would want to look back at.
        """
        with self._writing():
            self._must_be_there("artifact", artifact_id)
            if version is None:
                row = tables.Artifact.objects.filter(id=artifact_id).values("head_version").first()
                version = int((row or {}).get("head_version") or 0)
            if not version:
                return None
            changed = tables.ArtifactVersion.objects.filter(
                artifact_id=artifact_id, version=version).update(body=_text(body))
            if not changed:
                return None
        return ArtifactVersion(artifact_id=artifact_id, version=version, body=body,
                               made_by_run=None)

    def versions(self, artifact_id: str) -> list[ArtifactVersion]:
        """Every version of an artifact, oldest first."""
        rows = (tables.ArtifactVersion.objects.filter(artifact_id=artifact_id)
                .order_by("version").values(*_VERSION_COLUMNS))
        return [_version_of(r) for r in rows]

    def version(self, artifact_id: str, version: int | None = None) -> ArtifactVersion | None:
        """One version of an artifact, or its head when none is named.

        The head is a column on the artifact rather than "the highest one", so
        a head that has been moved back to an earlier revision is answered
        with that revision and not with the newest body on file.
        """
        rows = tables.ArtifactVersion.objects.filter(artifact_id=artifact_id)
        if version is None:
            rows = rows.filter(version=F("artifact__head_version"))
        else:
            rows = rows.filter(version=version)
        row = rows.values(*_VERSION_COLUMNS).first()
        return _version_of(row) if row else None

    def head_bodies(self, artifact_ids: Iterable[str]) -> dict[str, str]:
        """The head version's body of each of these artifacts, in one query.

        For a reader that already has the artifacts and wants what a few
        hundred of them say without a query each: a task's page, deciding
        which of the cards under it are only a page it already lists.
        """
        ids = [str(one) for one in artifact_ids if one]
        if not ids:
            return {}
        rows = (tables.ArtifactVersion.objects
                .filter(artifact_id__in=ids, version=F("artifact__head_version"))
                .values_list("artifact_id", "body"))
        return {str(ident): body or "" for ident, body in rows}

    def artifact_at(self, path: str) -> Artifact | None:
        """The artifact whose bytes are that file, if one of them is.

        One file, one row. A step folder that is already an artifact's - the
        card that was written out into it - must not become a second artifact
        the first time somebody opens it, which would be two records of one
        thing all over again.
        """
        row = (tables.Artifact.objects.filter(path=path).order_by("created_at", "id")
               .values().first())
        return _artifact(row) if row else None

    def artifacts_under(self, folder: str) -> list[Artifact]:
        """Every artifact whose file is that folder, or is inside it.

        A folder that moves takes its files with it, so every row naming one of
        them has to follow. A task's folder is in `task.folder` and moves with
        the task; a page it built is in `artifact.path` and had nothing moving
        it at all, which is how a project page came to list a page whose address
        answered 404 (`objecttree.move`).

        The prefix is matched as the characters it is: a folder called
        `10%.something` does not match every path on the workspace. And it is
        matched with its case, as the folders on disk are: until 23 September
        2026 SQLite's LIKE matched `Tasks/` and `tasks/` as one prefix, which
        was never what a move meant.
        """
        rel = str(folder or "").strip().strip("/")
        if not rel:
            return []
        rows = (tables.Artifact.objects
                .filter(Q(path=rel) | Q(path__startswith=rel + "/"))
                .order_by("created_at", "id").values())
        return [_artifact(row) for row in rows]

    def heads(self, *, kind: str | None = None, owner: tuple[str, str] | None = None,
              unowned: bool = False, matching: str | None = None,
              before: str | None = None, limit: int = 200
              ) -> list[tuple[Artifact, ArtifactVersion | None]]:
        """Artifacts with the body of their head version, newest first.

        One query rather than one per artifact, because every reader of this
        table wants both halves: a canvas draws what a card says, a search
        matches the words in it, and a page written out to disk is the head's
        body. Asking for the artifacts and then asking again for each body is
        a page of the screen costing a query a card.

        `owner` narrows to what that object owns, through the link table, and
        is how "this chat's canvas" and "this task's steps" are asked for.
        `unowned` is the other side of it: the orphans, owned by nobody.
        `matching` matches the title or the head body, which is where a card's
        description is, whatever the case. `before` is an artifact's id and
        means everything older than it, so a reader scrolls back through the
        screen a page at a time rather than asking for the whole of it; an id
        that is not here is ignored rather than answered with nothing.

        SQL rather than the ORM, because the join and the row value below are
        the whole of what this is and are clearer written out.
        """
        where = ["TRUE"]
        params: list = []
        if kind is not None:
            where.append("a.kind = %s")
            params.append(_one_of(kind, ARTIFACT_KINDS, "an artifact's kind"))
        if owner is not None:
            owner_type, owner_id = owner
            where.append(
                "EXISTS (SELECT 1 FROM link l WHERE l.rel = 'owns'"
                " AND l.dst_type = 'artifact' AND l.dst_id = a.id"
                " AND l.src_type = %s AND l.src_id = %s)")
            params += [_kind(owner_type, "an owner's type"), owner_id]
        if unowned:
            where.append(
                "NOT EXISTS (SELECT 1 FROM link l WHERE l.rel = 'owns'"
                " AND l.dst_type = 'artifact' AND l.dst_id = a.id)")
        if matching and matching.strip():
            # A pattern as it always was, with its `%` and `_` meaning what
            # they mean in one, and with no escape character, as SQLite had
            # none: a backslash in what the person typed is a backslash.
            where.append("(a.title ILIKE %s ESCAPE '' OR v.body ILIKE %s ESCAPE '')")
            like = f"%{matching.strip()}%"
            params += [like, like]
        if before:
            edge = (tables.Artifact.objects.filter(id=before)
                    .values_list("created_at", "id").first())
            if edge is not None:
                # A row value, so two cards drawn in the same instant are
                # still strictly ordered and a page can never repeat one.
                where.append("(a.created_at, a.id) < (%s, %s)")
                params += [edge[0], edge[1]]
        top = _limit(limit)
        rows = _rows(
            "SELECT a.id, a.kind, a.title, a.path, a.mime, a.head_version, a.pinned,"
            " a.created_at, v.version AS head_v, v.body AS head_body,"
            " v.made_by_run AS head_run"
            " FROM artifact a LEFT JOIN artifact_version v"
            "   ON v.artifact_id = a.id AND v.version = a.head_version"
            " WHERE " + " AND ".join(where)
            + " ORDER BY a.created_at DESC, a.id DESC"
            + (" LIMIT %s" if top is not None else ""),
            (*params, *([top] if top is not None else [])))
        out: list[tuple[Artifact, ArtifactVersion | None]] = []
        for row in rows:
            head = None
            if row["head_v"] is not None:
                head = ArtifactVersion(artifact_id=row["id"], version=row["head_v"],
                                       body=row["head_body"], made_by_run=row["head_run"])
            out.append((_artifact(row), head))
        return out
