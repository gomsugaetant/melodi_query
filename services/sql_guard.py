from __future__ import annotations

import re
from dataclasses import dataclass
from ..config import DEFAULT_ROW_LIMIT, MAX_ROW_LIMIT, SENSITIVE_TABLES_BLACKLIST


class SqlValidationError(ValueError):
    """Raised when a SQL query violates read-only or safety rules."""


@dataclass(frozen=True)
class ValidatedQuery:
    clean_sql: str
    wrapped_sql: str
    limit: int
    statement_kind: str  # SELECT | WITH | EXPLAIN
    parameters: list[str]


_ALLOWED_START_KEYWORDS = {"SELECT", "WITH", "EXPLAIN"}

_FORBIDDEN_KEYWORDS = {
    "DELETE",
    "PUT",
    "UPDATE",
    "INSERT",
    "UPSERT",
    "MERGE",
    "REPLACE",
    "DROP",
    "ALTER",
    "TRUNCATE",
    "CREATE",
    "GRANT",
    "REVOKE",
    "COPY",
    "CALL",
    "DO",
    "EXEC",
    "EXECUTE",
    "PREPARE",
    "DEALLOCATE",
    "PRAGMA",
    "ATTACH",
    "DETACH",
    "VACUUM",
    "REINDEX",
    "CLUSTER",
    "LOCK",
    "BEGIN",
    "COMMIT",
    "ROLLBACK",
    "SAVEPOINT",
    "SET",
    "RESET",
    "LISTEN",
    "NOTIFY",
    "UNLISTEN",
    "IMPORT",
    "COMMENT",
    "SECURITY",
    "OWNER",
    "RENAME",
}

_FORBIDDEN_FUNCTIONS = {
    "pg_sleep",
    "pg_terminate_backend",
    "pg_cancel_backend",
    "pg_read_file",
    "pg_read_binary_file",
    "pg_ls_dir",
    "pg_stat_file",
    "lo_import",
    "lo_export",
    "lo_unlink",
    "dblink",
    "dblink_exec",
    "dblink_connect",
    "query_to_xml",
}


class SqlGuardService:
    """
    Pure-Python SQL lexical analyzer & read-only guardrail.
    Complements DB-level `SET TRANSACTION READ ONLY` / `PRAGMA query_only = ON`.
    """

    @classmethod
    def validate(
        cls,
        raw_sql: str,
        requested_limit: int | None = None,
        extra_blacklisted_tables: set[str] | None = None,
    ) -> ValidatedQuery:
        if not raw_sql or not isinstance(raw_sql, str):
            raise SqlValidationError("La requête SQL ne peut pas être vide.")

        stripped_for_exec = raw_sql.strip()
        if not stripped_for_exec:
            raise SqlValidationError("La requête SQL ne peut pas être vide.")

        # Tokenize / sanitize comments and string literals to inspect actual SQL syntax
        skeleton = cls._strip_comments_and_strings(stripped_for_exec)
        skeleton_trimmed = skeleton.strip()

        if not skeleton_trimmed:
            raise SqlValidationError("La requête SQL ne contient aucune instruction valide.")

        # Reject multiple statements (allow a single optional trailing semicolon)
        if skeleton_trimmed.endswith(";"):
            skeleton_without_trailing = skeleton_trimmed[:-1].strip()
            clean_sql = cls._strip_trailing_semicolon(stripped_for_exec)
        else:
            skeleton_without_trailing = skeleton_trimmed
            clean_sql = stripped_for_exec

        if ";" in skeleton_without_trailing:
            raise SqlValidationError(
                "Les requêtes multi-instructions (';') sont interdites en mode lecture seule."
            )

        # Extract word tokens from the sanitized SQL skeleton
        tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_$]*", skeleton_without_trailing)
        if not tokens:
            raise SqlValidationError("Impossible d'analyser l'instruction SQL.")

        first_kw = tokens[0].upper()
        if first_kw not in _ALLOWED_START_KEYWORDS:
            raise SqlValidationError(
                f"Instruction '{first_kw}' interdite. Seules les requêtes de lecture (SELECT, WITH, EXPLAIN) sont autorisées."
            )

        upper_tokens = {t.upper() for t in tokens}
        forbidden_found = sorted(upper_tokens.intersection(_FORBIDDEN_KEYWORDS))
        if forbidden_found:
            raise SqlValidationError(
                f"Mot-clé interdit en mode lecture seule : {', '.join(forbidden_found)}."
            )

        lower_tokens = {t.lower() for t in tokens}
        forbidden_funcs = sorted(lower_tokens.intersection(_FORBIDDEN_FUNCTIONS))
        if forbidden_funcs:
            raise SqlValidationError(
                f"Fonction système interdite : {', '.join(forbidden_funcs)}."
            )

        # Check blacklisted sensitive tables
        blacklist = set(SENSITIVE_TABLES_BLACKLIST)
        if extra_blacklisted_tables:
            blacklist.update({t.lower() for t in extra_blacklisted_tables})

        cls._check_blacklisted_tables(skeleton_without_trailing, blacklist)

        # Extract :param_name placeholders (ignoring ::type_cast)
        params = cls.extract_parameters(skeleton_without_trailing)

        # Enforce row limit
        effective_limit = DEFAULT_ROW_LIMIT if requested_limit is None else int(requested_limit)
        effective_limit = max(1, min(effective_limit, MAX_ROW_LIMIT))

        if first_kw == "EXPLAIN":
            wrapped_sql = clean_sql
        else:
            wrapped_sql = f"SELECT * FROM ({clean_sql}) AS _melodi_query_sub LIMIT {effective_limit}"

        return ValidatedQuery(
            clean_sql=clean_sql,
            wrapped_sql=wrapped_sql,
            limit=effective_limit,
            statement_kind=first_kw,
            parameters=params,
        )

    @staticmethod
    def extract_parameters(sql_skeleton: str) -> list[str]:
        # Match :param_name not preceded by ':' (so PostgreSQL ::cast is ignored)
        matches = re.findall(r"(?<!:):([A-Za-z_][A-Za-z0-9_]*)", sql_skeleton)
        seen: list[str] = []
        for m in matches:
            if m not in seen:
                seen.append(m)
        return seen

    @staticmethod
    def _strip_trailing_semicolon(sql: str) -> str:
        s = sql.rstrip()
        if s.endswith(";"):
            return s[:-1].rstrip()
        return s

    @staticmethod
    def _strip_comments_and_strings(sql: str) -> str:
        """
        Replaces SQL comments (--..., /*...*/) with spaces and string literals ('...')
        or dollar-quoted blocks ($$...$$) with safe placeholders ('__STR__').
        Preserves quoted identifiers ("...") so table names remain inspectable.
        """
        out: list[str] = []
        i = 0
        n = len(sql)
        while i < n:
            ch = sql[i]

            # Line comment --
            if ch == "-" and i + 1 < n and sql[i + 1] == "-":
                i += 2
                while i < n and sql[i] != "\n":
                    i += 1
                out.append(" ")
                continue

            # Block comment /* ... */
            if ch == "/" and i + 1 < n and sql[i + 1] == "*":
                i += 2
                while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                    i += 1
                i += 2
                out.append(" ")
                continue

            # Single-quoted string literal '...'
            if ch == "'":
                i += 1
                while i < n:
                    if sql[i] == "'" and i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    if sql[i] == "'":
                        i += 1
                        break
                    i += 1
                out.append(" '__STR__' ")
                continue

            # Dollar-quoted string $$...$$
            if ch == "$" and i + 1 < n and sql[i + 1] == "$":
                end = sql.find("$$", i + 2)
                if end != -1:
                    i = end + 2
                    out.append(" '__STR__' ")
                    continue

            out.append(ch)
            i += 1

        return "".join(out)

    @staticmethod
    def _check_blacklisted_tables(sql_skeleton: str, blacklist: set[str]) -> None:
        if not blacklist:
            return
        # Inspect identifiers after FROM or JOIN
        refs = re.findall(
            r'\b(?:FROM|JOIN)\s+([A-Za-z0-9_."]+)',
            sql_skeleton,
            flags=re.IGNORECASE,
        )
        for ref in refs:
            clean_ref = ref.replace('"', "").strip().lower()
            table_only = clean_ref.split(".")[-1]
            for blocked in blacklist:
                blocked_l = blocked.lower()
                if table_only == blocked_l or table_only.endswith(f"_{blocked_l}"):
                    raise SqlValidationError(
                        f"Accès refusé à la table sensible '{table_only}'."
                    )
