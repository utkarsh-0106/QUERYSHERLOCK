"""HTTP endpoints for read-only SQLite investigation."""

from typing import Any

from fastapi import APIRouter, HTTPException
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


class SQLitePathRequest(BaseModel):
    database_path: str = Field(min_length=1, max_length=4096)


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


def _database_path(connection_id: str):
    try:
        return get_database_path(connection_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Database connection not found.")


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


@router.post("/connections/test")
def test_connection(request: SQLitePathRequest):
    try:
        return test_database(request.database_path)
    except (ValueError, OSError) as exc:
        _bad_request(exc)


@router.post("/connections")
def create_connection(request: SQLitePathRequest):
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
