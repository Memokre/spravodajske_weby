import os
import sqlite3


def rename_db_to_old(path):
    if not path or not os.path.exists(path):
        return None
    root, ext = os.path.splitext(path)
    candidate = f"{root}_old{ext}"
    counter = 2
    while os.path.exists(candidate):
        candidate = f"{root}_old_{counter}{ext}"
        counter += 1
    os.replace(path, candidate)
    return candidate


def migrate_db_selective(
    src_path,
    dst_path=None,
    include_articles=True,
    include_ner_rules=True,
    include_stanza_cache=False,
    include_model_cache=False,
    progress_cb=None,
):
    from .core import DB_PATH, ensure_schema
    if dst_path is None:
        dst_path = DB_PATH

    def _emit(msg):
        if progress_cb is not None:
            progress_cb(msg)

    if not src_path or not os.path.exists(src_path):
        return False, {}, f"Source database not found: {src_path}"
    if os.path.abspath(src_path) == os.path.abspath(dst_path):
        return False, {}, "Source and destination database paths are identical."
    src_conn = None
    dst_conn = None
    try:
        _emit(f"Opening source DB: {os.path.basename(src_path)}")
        src_conn = sqlite3.connect(src_path, timeout=30.0)
        src_conn.row_factory = sqlite3.Row
        _emit("Running integrity check on source DB...")
        check = src_conn.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise sqlite3.DatabaseError(f"Integrity check failed: {check}")

        _emit(f"Ensuring schema on target DB: {os.path.basename(dst_path)}")
        os.makedirs(os.path.dirname(dst_path), exist_ok=True)
        dst_conn = sqlite3.connect(dst_path, timeout=30.0)
        dst_conn.row_factory = sqlite3.Row
        ensure_schema(dst_conn)

        src_tables = {
            r[0] for r in src_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

        def _copy_table(tbl_name, where_sql=""):
            if tbl_name not in src_tables:
                _emit(f"Skipping '{tbl_name}' (not present in source DB).")
                return 0
            src_cols = [r[1] for r in src_conn.execute(f"PRAGMA table_info({tbl_name})").fetchall()]
            dst_cols = {r[1] for r in dst_conn.execute(f"PRAGMA table_info({tbl_name})").fetchall()}
            common_cols = [c for c in src_cols if c in dst_cols]
            if not common_cols:
                _emit(f"Skipping '{tbl_name}' (no matching columns).")
                return 0
            cols_sql = ", ".join(common_cols)
            ph_sql = ", ".join(["?"] * len(common_cols))
            rows = src_conn.execute(f"SELECT {cols_sql} FROM {tbl_name} {where_sql}").fetchall()
            _emit(f"Copying {len(rows)} row(s) from '{tbl_name}'...")
            before = dst_conn.execute(f"SELECT COUNT(*) FROM {tbl_name}").fetchone()[0]
            if rows:
                dst_conn.executemany(
                    f"INSERT OR IGNORE INTO {tbl_name} ({cols_sql}) VALUES ({ph_sql})",
                    [tuple(r[c] for c in common_cols) for r in rows],
                )
            after = dst_conn.execute(f"SELECT COUNT(*) FROM {tbl_name}").fetchone()[0]
            added = max(0, after - before)
            _emit(f"Finished '{tbl_name}': {added} new row(s) inserted.")
            return added

        migrated_articles = _copy_table("articles") if include_articles else 0

        migrated_rules = 0
        if include_ner_rules:
            _emit("Migrating NER cleaner rules...")
            before_rules = dst_conn.execute("SELECT COUNT(*) FROM ner_cleaner_rules").fetchone()[0]
            _copy_table("ner_cleaner_rules")
            if "model_cache" in src_tables:
                legacy_rows = src_conn.execute(
                    "SELECT url, outputs FROM model_cache WHERE task_type = 'NER_RULES'"
                ).fetchall()
                if legacy_rows:
                    _emit(f"Copying {len(legacy_rows)} legacy NER_RULES row(s) from 'model_cache'...")
                    dst_conn.executemany(
                        "INSERT OR IGNORE INTO ner_cleaner_rules (main_entity, rules_json) VALUES (?, ?)",
                        [(r["url"], r["outputs"]) for r in legacy_rows],
                    )
            after_rules = dst_conn.execute("SELECT COUNT(*) FROM ner_cleaner_rules").fetchone()[0]
            migrated_rules = max(0, after_rules - before_rules)
            _emit(f"Finished NER rules: {migrated_rules} new rule(s) inserted.")

        migrated_stanza = _copy_table("stanza_cache") if include_stanza_cache else 0
        migrated_model = _copy_table("model_cache", "WHERE task_type != 'NER_RULES'") if include_model_cache else 0

        _emit("Committing changes to target DB...")
        dst_conn.commit()
        _emit("Migration completed successfully.")
        return True, {
            "articles": migrated_articles,
            "rules": migrated_rules,
            "stanza_cache": migrated_stanza,
            "model_cache": migrated_model,
        }, ""
    except Exception as exc:
        if dst_conn is not None:
            try:
                dst_conn.close()
            except Exception:
                pass
            dst_conn = None
        if src_conn is not None:
            try:
                src_conn.close()
            except Exception:
                pass
            src_conn = None
        renamed_to = None
        try:
            renamed_to = rename_db_to_old(src_path)
        except Exception:
            pass
        return False, {"renamed_to": renamed_to}, str(exc)
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()


def _migrate_legacy_package_db():
    from .core import DB_PATH, LEGACY_DB_PATH
    if os.path.exists(DB_PATH):
        return
    if not os.path.exists(LEGACY_DB_PATH):
        return
    if os.path.abspath(LEGACY_DB_PATH) == os.path.abspath(DB_PATH):
        return
    tmp_path = f"{DB_PATH}.migrating.tmp"
    if os.path.exists(tmp_path):
        try:
            os.remove(tmp_path)
        except Exception:
            pass
    src_conn = None
    dst_conn = None
    try:
        src_conn = sqlite3.connect(LEGACY_DB_PATH, timeout=30.0)
        dst_conn = sqlite3.connect(tmp_path, timeout=30.0)
        src_conn.backup(dst_conn)
        check = dst_conn.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise sqlite3.DatabaseError(f"Integrity check failed: {check}")
        has_articles = dst_conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='articles'"
        ).fetchone()
        if has_articles:
            dst_conn.execute("SELECT COUNT(*) FROM articles").fetchone()
        dst_conn.close()
        dst_conn = None
        src_conn.close()
        src_conn = None
        os.replace(tmp_path, DB_PATH)
    except Exception as e:
        print(f"Legacy DB migration warning: {e}")
        if dst_conn is not None:
            try:
                dst_conn.close()
            except Exception:
                pass
            dst_conn = None
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()
