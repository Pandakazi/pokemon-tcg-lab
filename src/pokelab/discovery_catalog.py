"""Explicit process-local reuse, bounded to one read-only catalog index.

Hash both SQLite main and WAL bytes so edits with unchanged size/mtime and WAL
writes invalidate reuse. Never persist, rebuild a DB, or mutate source records.
"""
import hashlib
from pathlib import Path
from threading import Lock
from .complementary_retrieval import ComplementaryIndex


def fingerprint(path):
    digest=hashlib.sha256()
    for file in (path,Path(str(path)+'-wal')):
        digest.update(file.name.encode())
        try:
            with file.open('rb') as stream:
                while chunk:=stream.read(1024*1024):digest.update(chunk)
        except FileNotFoundError:
            if file==path:raise
            digest.update(b'absent')
    return digest.hexdigest()


class DiscoveryCatalog:
    def __init__(self):
        self._lock=Lock();self._key=None;self._index=None;self.builds=0;self.hits=0

    def get(self,path):
        path=Path(path).resolve()
        with self._lock:
            before=fingerprint(path);key=(str(path),before)
            if key==self._key:
                self.hits+=1;return self._index
            index=ComplementaryIndex.from_database(path);self.builds+=1
            # A concurrent catalog update must not make a snapshot reusable as
            # if it represented the newer contents. This call still returns its
            # valid read-transaction snapshot; the next call builds a fresh one.
            if fingerprint(path)==before:self._key=key;self._index=index
            else:self._key=None;self._index=None
            return index

    def clear(self):
        with self._lock:self._key=None;self._index=None
