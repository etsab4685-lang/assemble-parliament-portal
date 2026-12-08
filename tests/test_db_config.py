import logging

import mysql.connector
import pytest

import db_config


class QueryCursor:
    def __init__(self, *, with_rows=False, error=None):
        self.with_rows = with_rows
        self.error = error
        self.closed = False

    def execute(self, query, params):
        if self.error:
            raise self.error

    def fetchall(self):
        return [{"id": 1}]

    def fetchone(self):
        return {"id": 1}

    def close(self):
        self.closed = True


class QueryConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self, **kwargs):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def test_execute_query_returns_rows_and_closes_connection(monkeypatch):
    cursor = QueryCursor(with_rows=True)
    connection = QueryConnection(cursor)
    monkeypatch.setattr(db_config, "get_connection", lambda: connection)

    result = db_config.execute_query("SELECT id FROM example")

    assert result == [{"id": 1}]
    assert connection.committed
    assert connection.closed
    assert cursor.closed


def test_execute_query_logs_and_propagates_database_errors(monkeypatch, caplog):
    error = mysql.connector.Error("query failed")
    cursor = QueryCursor(error=error)
    connection = QueryConnection(cursor)
    monkeypatch.setattr(db_config, "get_connection", lambda: connection)

    with caplog.at_level(logging.ERROR, logger="db_config"):
        with pytest.raises(mysql.connector.Error, match="query failed"):
            db_config.execute_query("SELECT id FROM example")

    assert connection.rolled_back
    assert connection.closed
    assert cursor.closed
    assert "Unable to execute database query" in caplog.text
