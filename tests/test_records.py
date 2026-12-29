"""Tests for CRUD operations, validation, defaults, and filters on /records."""

from fastapi.testclient import TestClient


def test_crud_lifecycle_and_filters(client: TestClient) -> None:
    # Create task (default status -> pending)
    r_task = client.post(
        "/records",
        json={
            "type": "task",
            "title": "Collect fest permission letter",
            "content": "Get HOD signature before 4 PM.",
            "due_date": "2026-01-10",
        },
    )
    assert r_task.status_code == 201
    task = r_task.json()
    assert task["status"] == "pending"
    assert task["due_date"] == "2026-01-10"
    assert task["created_at"]
    assert task["updated_at"]

    # Create notice (default status -> active)
    r_notice = client.post(
        "/records",
        json={
            "type": "notice",
            "title": "DBMS Lab Test",
            "content": "Bring record books to Lab 2.",
        },
    )
    assert r_notice.status_code == 201
    assert r_notice.json()["status"] == "active"

    # GET all
    r_all = client.get("/records")
    assert r_all.status_code == 200
    assert len(r_all.json()) == 2

    # GET with combined filters
    r_filtered = client.get("/records?type=task&status=pending")
    assert r_filtered.status_code == 200
    assert [item["id"] for item in r_filtered.json()] == [task["id"]]

    r_empty = client.get("/records?type=task&status=done")
    assert r_empty.status_code == 200
    assert r_empty.json() == []

    # GET by id
    r_get = client.get(f"/records/{task['id']}")
    assert r_get.status_code == 200
    assert r_get.json()["title"] == "Collect fest permission letter"

    # PUT update status and clear due_date
    r_put = client.put(
        f"/records/{task['id']}",
        json={"status": "done", "due_date": None},
    )
    assert r_put.status_code == 200
    updated = r_put.json()
    assert updated["status"] == "done"
    assert updated["due_date"] is None
    assert updated["title"] == "Collect fest permission letter"

    # DELETE
    r_del = client.delete(f"/records/{task['id']}")
    assert r_del.status_code == 204

    # Missing after delete -> 404
    assert client.get(f"/records/{task['id']}").status_code == 404


def test_validation_and_missing_record_errors(client: TestClient) -> None:
    # Bad type -> 422
    assert (
        client.post(
            "/records",
            json={"type": "invalid", "title": "x", "content": "y"},
        ).status_code
        == 422
    )

    # Blank title -> 422
    assert (
        client.post(
            "/records",
            json={"type": "note", "title": "   ", "content": "hello"},
        ).status_code
        == 422
    )

    # Invalid due_date -> 422
    assert (
        client.post(
            "/records",
            json={
                "type": "task",
                "title": "Submit form",
                "content": "Room 101",
                "due_date": "not-a-date",
            },
        ).status_code
        == 422
    )

    # Invalid filter value -> 422
    assert client.get("/records?type=unknown").status_code == 422

    # Missing record -> 404 for GET, PUT, DELETE
    assert client.get("/records/9999").status_code == 404
    assert client.put("/records/9999", json={"status": "done"}).status_code == 404
    assert client.delete("/records/9999").status_code == 404

    # Null required field on PUT -> 422
    created = client.post(
        "/records",
        json={"type": "note", "title": "Room map", "content": "Block B"},
    ).json()
    assert client.put(f"/records/{created['id']}", json={"title": None}).status_code == 422
