"""
Integration tests for Fast DDF.

Starts master + workers, runs searches, and validates results.
Run from the repo root:
    python tests/test_integration.py
"""

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
import urllib.error

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

PYTHON = sys.executable
MASTER_DIR = os.path.join(os.path.dirname(__file__), "..", "master")
WORKER_DIR = os.path.join(os.path.dirname(__file__), "..", "worker")
TEST_DATA = os.path.join(os.path.dirname(__file__), "test_data")
MASTER_URL = "http://localhost:8000"
WS_URL = "ws://localhost:8000"

# Expected matches for the query "bomb" (case-insensitive) in test_data.
# Maps filename -> set of 1-based line numbers.
EXPECTED_MATCHES = {
    "data.csv": {4, 6},
    "errors.log": {4},
    "glossary.txt": {3},
    "inventory.csv": {5},
    "readme.md": {4},
    "report.md": {7},
    "research.md": {5},
    "script.txt": {4},
    "server.log": {4},
}
EXPECTED_TOTAL = sum(len(v) for v in EXPECTED_MATCHES.values())  # 10

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def api(method: str, path: str, body: dict | None = None) -> dict:
    """Make a REST call to the master."""
    url = f"{MASTER_URL}{path}"
    data = json.dumps(body).encode() if body else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} -> {e.code}: {e.read().decode()}")


def wait_for_master(timeout: float = 15.0) -> None:
    """Block until the master API responds."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            api("GET", "/api/workers")
            return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError("Master did not start in time")


def wait_for_workers(count: int, timeout: float = 15.0) -> None:
    """Block until at least `count` workers are registered."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        workers = api("GET", "/api/workers")
        alive = [w for w in workers if w["status"] != "dead"]
        if len(alive) >= count:
            return
        time.sleep(0.5)
    raise RuntimeError(f"Expected {count} workers, only got {len(workers)}")


def wait_for_search(search_id: str, timeout: float = 30.0) -> dict:
    """Poll until the search is no longer active."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = api("GET", f"/api/search/{search_id}")
        if status["status"] in ("completed", "cancelled", "failed"):
            return status
        time.sleep(0.5)
    raise RuntimeError(f"Search {search_id} did not complete in time")


def start_master() -> subprocess.Popen:
    return subprocess.Popen(
        [PYTHON, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=MASTER_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


def start_worker(name: str) -> subprocess.Popen:
    return subprocess.Popen(
        [PYTHON, "-m", "agent.main", "--master", WS_URL, "--name", name],
        cwd=WORKER_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


def kill_proc(proc: subprocess.Popen) -> None:
    """Kill a subprocess forcefully."""
    try:
        proc.kill()
    except OSError:
        pass
    proc.wait(timeout=5)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_basic_search(test_data_abs: str) -> None:
    """Submit a search for 'bomb' and verify all expected matches are found."""
    print("\n=== Test: Basic Search ===")

    resp = api("POST", "/api/search", {
        "path": test_data_abs,
        "query": "bomb",
        "mode": "exact",
        "case_sensitive": False,
    })
    search_id = resp["search_id"]
    print(f"  Search started: {search_id}")

    status = wait_for_search(search_id)
    assert status["status"] == "completed", f"Expected completed, got {status['status']}"

    results = api("GET", f"/api/search/{search_id}/results")
    print(f"  Got {len(results)} results")

    # Build actual matches map
    actual: dict[str, set[int]] = {}
    for r in results:
        fname = r["file_name"]
        actual.setdefault(fname, set()).add(r["line_number"])

    # Verify totals
    assert len(results) == EXPECTED_TOTAL, (
        f"Expected {EXPECTED_TOTAL} results, got {len(results)}"
    )

    # Verify each file's matches
    for fname, expected_lines in EXPECTED_MATCHES.items():
        actual_lines = actual.get(fname, set())
        assert actual_lines == expected_lines, (
            f"{fname}: expected lines {expected_lines}, got {actual_lines}"
        )

    # Verify context is present
    for r in results:
        assert "context_before" in r, "Missing context_before"
        assert "context_after" in r, "Missing context_after"
        assert "bomb" in r["match_text"].lower(), (
            f"match_text doesn't contain 'bomb': {r['match_text']}"
        )

    print("  PASSED")


def test_cancellation(test_data_abs: str) -> None:
    """Start a search on a large synthetic dataset and cancel it mid-flight."""
    print("\n=== Test: Cancellation ===")

    import tempfile, shutil
    tmpdir = tempfile.mkdtemp(prefix="ddf_canceltest_")
    try:
        # Create enough files so the search takes a while
        for i in range(500):
            with open(os.path.join(tmpdir, f"pad_{i:03d}.txt"), "w") as f:
                for ln in range(200):
                    f.write(f"Padding line {ln} in file {i}\n")

        resp = api("POST", "/api/search", {
            "path": tmpdir,
            "query": "zzz_nonexistent_zzz",
            "mode": "exact",
            "case_sensitive": False,
        })
        search_id = resp["search_id"]
        print(f"  Search started: {search_id}")

        # Wait for search to enter 'searching' status, then cancel
        deadline = time.time() + 10
        while time.time() < deadline:
            status = api("GET", f"/api/search/{search_id}")
            if status["status"] == "searching":
                break
            time.sleep(0.1)

        cancel_resp = api("DELETE", f"/api/search/{search_id}")
        print(f"  Cancel response: {cancel_resp}")

        final_status = cancel_resp["status"]
        # Accept both 'cancelled' (we beat the search) and 'completed'
        # (search finished before our cancel arrived)
        assert final_status in ("cancelled", "completed"), (
            f"Expected cancelled or completed, got {final_status}"
        )
        if final_status == "cancelled":
            print("  Cancel arrived before completion")
        else:
            print("  Search completed before cancel (fast machine) — still valid")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    print("  PASSED")


def test_worker_failure(test_data_abs: str) -> None:
    """Kill a worker mid-search and verify the search still completes.

    Uses a larger synthetic dataset so there's time to kill a worker.
    """
    print("\n=== Test: Worker Failure Recovery ===")

    # Create a temp dir with many files to slow down the search
    import tempfile
    tmpdir = tempfile.mkdtemp(prefix="ddf_failtest_")
    try:
        for i in range(200):
            with open(os.path.join(tmpdir, f"file_{i:03d}.txt"), "w") as f:
                for line_no in range(50):
                    if i == 100 and line_no == 25:
                        f.write(f"Line {line_no}: this contains bomb for testing\n")
                    else:
                        f.write(f"Line {line_no}: filler content for file {i}\n")

        # Start a third worker so we have 3 total, then kill one
        worker3 = start_worker("worker-fail-3")
        wait_for_workers(3, timeout=10)
        print("  3 workers registered")

        resp = api("POST", "/api/search", {
            "path": tmpdir,
            "query": "bomb",
            "mode": "exact",
            "case_sensitive": False,
        })
        search_id = resp["search_id"]
        print(f"  Search started: {search_id}")

        # Wait a moment for work to begin, then kill worker-fail-3
        time.sleep(1.0)
        kill_proc(worker3)
        print("  Killed worker-fail-3")

        # Search should still complete via the surviving 2 workers
        status = wait_for_search(search_id, timeout=60)
        assert status["status"] == "completed", (
            f"Expected completed after failure recovery, got {status['status']}"
        )

        results = api("GET", f"/api/search/{search_id}/results")
        # Should find the one "bomb" match in file_100.txt line 26
        bomb_results = [r for r in results if "bomb" in r["match_text"].lower()]
        assert len(bomb_results) >= 1, (
            f"Expected at least 1 bomb result after recovery, got {len(bomb_results)}"
        )
        print(f"  Search completed with {len(results)} results after worker failure")

    finally:
        # Cleanup temp dir
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)
        # Clean up worker3 if still alive
        try:
            kill_proc(worker3)
        except Exception:
            pass

    print("  PASSED")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    test_data_abs = os.path.abspath(TEST_DATA)
    print(f"Test data directory: {test_data_abs}")
    print(f"Expected {EXPECTED_TOTAL} 'bomb' matches across {len(EXPECTED_MATCHES)} files")

    master = None
    workers = []

    try:
        # Start infrastructure
        print("\nStarting master server...")
        master = start_master()
        wait_for_master()
        print("Master is up")

        print("Starting 2 workers...")
        workers.append(start_worker("worker-1"))
        workers.append(start_worker("worker-2"))
        wait_for_workers(2)
        print("2 workers registered")

        # Run tests
        test_basic_search(test_data_abs)
        test_cancellation(test_data_abs)
        test_worker_failure(test_data_abs)

        print("\n" + "=" * 40)
        print("ALL TESTS PASSED")
        print("=" * 40)

    except Exception as e:
        print(f"\nTEST FAILED: {e}")
        # Dump master output for debugging
        if master and master.stdout:
            master.stdout.flush()
        raise
    finally:
        # Cleanup
        print("\nCleaning up processes...")
        for w in workers:
            kill_proc(w)
        if master:
            kill_proc(master)
        print("Done")


if __name__ == "__main__":
    main()
