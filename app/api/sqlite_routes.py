"""HTTP endpoints for read-only SQLite investigation and secure uploads."""

import os
import tempfile
import time
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.sqlite.registry import (
    test_database,
    register_database,
    list_databases,
    get_database_path,
    disconnect_database,
)
from app.sqlite.metadata import inspect_database
from app.sqlite.runner import investigate_database
from app.sqlite.index_advisor import advise_sqlite_index
from app.sqlite.benchmark import benchmark_sqlite_index


router = APIRouter(prefix="/api/sqlite", tags=["SQLite"])

ENABLE_SQLITE_PATH_API = (
    os.getenv("ENABLE_SQLITE_PATH_API", "true").strip().lower()
    in {"1", "true", "yes"}
)

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
UPLOAD_TTL_SECONDS = 30 * 60
SQLITE_HEADER = b"SQLite format 3\x00"

_UPLOAD_DIR = Path(tempfile.mkdtemp(prefix="querysherlock_uploads_"))
_upload_lock = RLock()
_uploads: dict[str, dict[str, Any]] = {}
_managed_connections: dict[str, Path] = {}


class SQLitePathRequest(BaseModel):
    database_path: str = Field(min_length=1, max_length=4096)


class SQLiteUploadConnectionRequest(BaseModel):
    upload_id: str = Field(min_length=1, max_length=64)


class SQLiteQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=50000)
    parameters: list[Any] = Field(default_factory=list)


class SQLiteAdviceRequest(SQLiteQueryRequest):
    query_shape: dict[str, Any]


class SQLiteBenchmarkRequest(SQLiteQueryRequest):
    table_name: str = Field(min_length=1, max_length=255)
    index_name: str = Field(min_length=1, max_length=255)
    columns: list[str | dict[str, Any]] = Field(min_length=1, max_length=20)
    repetitions: int = Field(default=7, ge=3, le=31)
    warmups: int = Field(default=2, ge=0, le=5)


def _require_local_path_api() -> None:
    if not ENABLE_SQLITE_PATH_API:
        raise HTTPException(
            status_code=404,
            detail="Path-based SQLite connections are disabled on this deployment. Upload a database file instead.",
        )


def _cleanup_expired_uploads() -> None:
    now = time.monotonic()

    with _upload_lock:
        expired = [
            upload_id
            for upload_id, item in _uploads.items()
            if item["expires_at"] <= now
        ]

        for upload_id in expired:
            path = _uploads.pop(upload_id)["path"]
            path.unlink(missing_ok=True)


def _database_path(connection_id: str) -> Path:
    try:
        return get_database_path(connection_id)
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail="Database connection not found.",
        )


def _validate_read_query(query: str) -> None:
    """Restrict investigation requests to SELECT or WITH statements."""
    first_token = query.lstrip().split(None, 1)[0].upper() if query.strip() else ""

    if first_token not in {"SELECT", "WITH"}:
        raise HTTPException(
            status_code=400,
            detail="Only SELECT or WITH queries are supported.",
        )


def _bad_request(exc: Exception):
    raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/uploads/test")
async def test_uploaded_database(file: UploadFile = File(...)):
    """Upload and validate a SQLite file without registering a connection."""
    _cleanup_expired_uploads()

    filename = Path(file.filename or "database.db").name
    suffix = Path(filename).suffix.lower()

    if suffix not in {".db", ".sqlite", ".sqlite3"}:
        raise HTTPException(
            status_code=400,
            detail="Choose a .db, .sqlite, or .sqlite3 database file.",
        )

    upload_id = str(uuid4())
    destination = _UPLOAD_DIR / f"{upload_id}.sqlite"

    total = 0
    header = b""

    try:
        with destination.open("xb") as output:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break

                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="Database file exceeds the 50 MB upload limit.",
                    )

                if len(header) < len(SQLITE_HEADER):
                    header += chunk[:len(SQLITE_HEADER) - len(header)]

                output.write(chunk)

        if total < len(SQLITE_HEADER) or header != SQLITE_HEADER:
            raise HTTPException(
                status_code=400,
                detail="The uploaded file does not have a valid SQLite database signature.",
            )

        result = test_database(destination)

        with _upload_lock:
            _uploads[upload_id] = {
                "path": destination,
                "name": filename,
                "expires_at": time.monotonic() + UPLOAD_TTL_SECONDS,
            }

        return {
            **result,
            "database_name": filename,
            "upload_id": upload_id,
            "expires_in_seconds": UPLOAD_TTL_SECONDS,
        }

    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    except (ValueError, OSError) as exc:
        destination.unlink(missing_ok=True)
        _bad_request(exc)
    finally:
        await file.close()


@router.post("/connections/upload")
def connect_uploaded_database(request: SQLiteUploadConnectionRequest):
    """Register a previously validated upload using its opaque upload ID."""
    _cleanup_expired_uploads()

    with _upload_lock:
        upload = _uploads.get(request.upload_id)

    if upload is None:
        raise HTTPException(
            status_code=404,
            detail="Upload not found or expired. Please upload the database again.",
        )

    path = upload["path"]

    try:
        result = register_database(path)
    except (ValueError, OSError) as exc:
        _bad_request(exc)

    with _upload_lock:
        _uploads.pop(request.upload_id, None)
        _managed_connections[result["connection_id"]] = path

    result["database_name"] = upload["name"]
    return result


@router.post("/connections/test")
def test_connection(request: SQLitePathRequest):
    _require_local_path_api()
    try:
        return test_database(request.database_path)
    except (ValueError, OSError) as exc:
        _bad_request(exc)


@router.post("/connections")
def create_connection(request: SQLitePathRequest):
    _require_local_path_api()
    try:
        return register_database(request.database_path)
    except (ValueError, OSError) as exc:
        _bad_request(exc)


@router.get("/connections")
def get_connections():
    return {"connections": list_databases()}


@router.delete("/connections/{connection_id}")
def delete_connection(connection_id: str):
    if not disconnect_database(connection_id):
        raise HTTPException(status_code=404, detail="Database connection not found.")

    with _upload_lock:
        managed_path = _managed_connections.pop(connection_id, None)

    if managed_path is not None:
        managed_path.unlink(missing_ok=True)

    return {"status": "disconnected", "connection_id": connection_id}


@router.get("/connections/{connection_id}/metadata")
def get_metadata(connection_id: str):
    path = _database_path(connection_id)

    try:
        metadata = inspect_database(path)
        metadata.pop("database", None)
        return metadata
    except (ValueError, OSError) as exc:
        _bad_request(exc)


@router.post("/connections/{connection_id}/investigate")
def investigate(connection_id: str, request: SQLiteQueryRequest):
    _validate_read_query(request.query)
    path = _database_path(connection_id)

    try:
        result = investigate_database(
            database_path=path,
            query=request.query,
            parameters=request.parameters,
        )
        result.pop("database", None)
        return result
    except (ValueError, OSError) as exc:
        _bad_request(exc)


@router.post("/connections/{connection_id}/advise")
def advise(connection_id: str, request: SQLiteAdviceRequest):
    _validate_read_query(request.query)
    path = _database_path(connection_id)

    try:
        metadata = inspect_database(path)
        investigation = investigate_database(
            database_path=path,
            query=request.query,
            parameters=request.parameters,
        )

        return {
            "engine": "querysherlock-sqlite-advisor",
            "candidates": advise_sqlite_index(
                metadata=metadata,
                investigation=investigation,
                query_shape=request.query_shape,
            ),
            "safety": {
                "read_only": True,
                "ddl_executed": False,
                "original_database_modified": False,
            },
        }
    except (ValueError, OSError) as exc:
        _bad_request(exc)


@router.post("/connections/{connection_id}/benchmark")
def benchmark(connection_id: str, request: SQLiteBenchmarkRequest):
    _validate_read_query(request.query)
    path = _database_path(connection_id)

    try:
        return benchmark_sqlite_index(
            database_path=path,
            query=request.query,
            parameters=request.parameters,
            table_name=request.table_name,
            index_name=request.index_name,
            columns=request.columns,
            repetitions=request.repetitions,
            warmups=request.warmups,
        )
    except (ValueError, OSError) as exc:
        _bad_request(exc)
