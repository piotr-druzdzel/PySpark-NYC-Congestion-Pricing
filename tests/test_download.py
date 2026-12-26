"""Downloads from a server on this computer that has bad days."""

import threading
import urllib.error
from collections import Counter
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar

import pytest

from congestion import download, settings


class BadServer(BaseHTTPRequestHandler):
    """/busy answers at the third try, /short breaks off at the first one, /never always breaks off, /gone does not exist."""

    seen: ClassVar[Counter[str]] = Counter()

    def do_GET(self) -> None:
        self.seen[self.path] += 1
        tries = self.seen[self.path]
        if self.path == "/gone":
            self.send_error(404)
        elif self.path == "/busy" and tries < 3:
            self.send_error(503)
        else:
            cut = self.path == "/never" or (self.path == "/short" and tries == 1)
            self.send_response(200)
            self.send_header("Content-Length", "8")
            self.end_headers()
            self.wfile.write(b"taxi" if cut else b"taxidata")

    def log_message(self, *_: object) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    BadServer.seen.clear()
    with HTTPServer(("127.0.0.1", 0), BadServer) as running:
        threading.Thread(target=running.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{running.server_port}"
        running.shutdown()


@pytest.mark.parametrize(("path", "breaks"), [("/fine", []), ("/busy", [5, 20]), ("/short", [5])])
def test_temporary_trouble_is_overcome(server: str, tmp_path: Path, path: str, breaks: list[int]) -> None:
    waited: list[float] = []
    download.fetch(server + path, tmp_path / "file", wait=waited.append)
    assert (tmp_path / "file").read_bytes() == b"taxidata"
    assert waited == breaks


def test_half_a_file_is_never_taken_for_a_whole_one(server: str, tmp_path: Path) -> None:
    with pytest.raises(ConnectionError, match="4 of 8 bytes"):
        download.fetch(server + "/never", tmp_path / "file", wait=lambda _: None)
    assert list(tmp_path.iterdir()) == []


def test_a_month_that_is_not_published_is_not_asked_for_again(server: str, tmp_path: Path) -> None:
    with pytest.raises(urllib.error.HTTPError):
        download.fetch(server + "/gone", tmp_path / "file", wait=lambda _: None)
    assert BadServer.seen["/gone"] == 1


def test_only_missing_files_are_downloaded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fetched: list[str] = []
    monkeypatch.setattr(download, "fetch", lambda _, target: fetched.append(target.name))
    names = list(download.wanted())
    assert len(names) == 2 * len(settings.months()) + 3
    for name in names[1:]:
        (tmp_path / name).touch()
    assert download.run(tmp_path, say=lambda _: None) == 1
    assert fetched == names[:1]
