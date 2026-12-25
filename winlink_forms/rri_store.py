"""On-disk queue for welfare radiograms and the batch files built from them.

Everything is plain files, deliberately:

    <root>/queue/pending/<id>.json        filed, waiting to be batched
    <root>/queue/review/<id>.json         could not be routed automatically
    <root>/queue/batched/<id>.json        in a batch file, handed to BPQ, or dropped
    <root>/spool/outbox/<batch>.json      what went into a batch still in the outbox
    <root>/spool/sent/<batch>.{txt,json}  batches that have left the outbox
    <root>/seq.txt                        next message number

    <outbox>/<group>/<file>.txt           the batch files themselves

The outbox folder holds nothing but batch files, one folder per destination,
so it can be handed to people as it stands -- opened on the server, copied to a
thumb drive, or shared on the network later -- without anyone having to tell
batch files from bookkeeping.  It defaults to ``<root>/outbox``.

Files survive a power cut, can be inspected with ``ls`` at three in the morning,
and can be copied off by hand if the network is the thing that broke.  A
database would buy nothing here.

Two rules keep it correct under load:

* Writes go through a temporary file and ``os.replace``, so a reader never sees
  a half-written record.  In the outbox the temporary file is a dotfile, which
  directory listings and file shares hide by default.
* Message numbers and batch building are serialised with ``flock()``.  Gunicorn
  runs several processes with several threads each, and without the lock two
  messages filed in the same instant could be given the same number, or two
  workers could pack the same pending messages into two different batches.
"""

import contextlib
import json
import os
import re
import shutil
import threading
import uuid
from datetime import datetime, timezone
from typing import Dict, Iterator, List, Optional

try:
    import fcntl
except ImportError:          # not POSIX: fall back to a per-process lock
    fcntl = None


PENDING = 'pending'
REVIEW = 'review'
BATCHED = 'batched'

_SAFE_ID = re.compile(r'^[A-Za-z0-9_-]+$')
_SAFE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]*$')

_process_locks: Dict[str, threading.Lock] = {}


class OutboxMissing(RuntimeError):
    """The outbox folder is not there, so no batch file can be written."""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Store:
    def __init__(self, root: str, outbox_dir: Optional[str] = None):
        self.root = root
        self.queue_root = os.path.join(root, 'queue')
        self.spool_root = os.path.join(root, 'spool')
        self.outbox_dir = outbox_dir or os.path.join(root, 'outbox')
        for state in (PENDING, REVIEW, BATCHED):
            os.makedirs(os.path.join(self.queue_root, state), exist_ok=True)
        for box in ('outbox', 'sent'):
            os.makedirs(os.path.join(self.spool_root, box), exist_ok=True)
        # The outbox folder is deliberately not created here. It is made once,
        # at startup; if it later disappears -- an unmounted disk, say -- that
        # is a fault to report, and recreating it on the fly would hide it.

    # --- locking ----------------------------------------------------------

    @contextlib.contextmanager
    def _lock(self, name: str, blocking: bool = True) -> Iterator[bool]:
        """Hold an exclusive lock across every process and thread.

        ``flock`` locks belong to the open file, not the process, so two
        threads that each open the lock file exclude each other just as two
        processes do.  Yields whether the lock was taken, which is only ever
        False when ``blocking`` is off and someone else holds it.
        """
        path = os.path.join(self.root, f'.{name}.lock')
        if fcntl is None:
            lock = _process_locks.setdefault(path, threading.Lock())
            got = lock.acquire(blocking)
            try:
                yield got
            finally:
                if got:
                    lock.release()
            return

        with open(path, 'a') as handle:
            flags = fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB)
            try:
                fcntl.flock(handle.fileno(), flags)
            except BlockingIOError:
                yield False
                return
            try:
                yield True
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def queue_lock(self, blocking: bool = True):
        """Serialise anything that moves records between queues."""
        return self._lock('queue', blocking)

    # --- paths ----------------------------------------------------------

    def _queue_path(self, state: str, record_id: str) -> str:
        if not _SAFE_ID.match(record_id):
            raise ValueError(f'unsafe record id: {record_id!r}')
        return os.path.join(self.queue_root, state, f'{record_id}.json')

    def _spool_path(self, box: str, batch_id: str, ext: str) -> str:
        if not _SAFE_ID.match(batch_id):
            raise ValueError(f'unsafe batch id: {batch_id!r}')
        return os.path.join(self.spool_root, box, f'{batch_id}.{ext}')

    def batch_path(self, meta: Dict) -> str:
        """Where a batch's file sits in the outbox folder."""
        relpath = meta.get('relpath')
        if not relpath:
            # Built before batch files moved out of the spool.
            return self._spool_path('outbox', meta['batch_id'], 'txt')
        path = os.path.realpath(os.path.join(self.outbox_dir, relpath))
        outbox = os.path.realpath(self.outbox_dir)
        if os.path.commonpath([path, outbox]) != outbox:
            raise ValueError(f'batch path escapes the outbox: {relpath!r}')
        return path

    # --- message numbers -------------------------------------------------

    def next_seq(self) -> int:
        """Hand out the next message number.

        Message numbers must not repeat: the addressee's station uses them to
        service or reference a message back to us.  The counter lives in a file
        rather than in a browser's localStorage, which is what the offline batch
        creator used and which silently reissued numbers whenever the operator
        cleared their browser or moved to another machine.
        """
        path = os.path.join(self.root, 'seq.txt')
        with self._lock('seq'):
            try:
                with open(path) as f:
                    n = int(f.read().strip())
            except (FileNotFoundError, ValueError):
                n = 1
            tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
            with open(tmp, 'w') as f:
                f.write(str(n + 1))
            os.replace(tmp, path)
        return n

    def raise_seq_floor(self, next_number: int) -> None:
        """Never hand out a number below ``next_number``.

        The single-message form used to keep its own counter.  Now that both
        routes share this one, it has to start above whatever the old counter
        reached, or numbers already on the air would be issued again.  Only
        ever moves the counter up.
        """
        path = os.path.join(self.root, 'seq.txt')
        with self._lock('seq'):
            try:
                with open(path) as f:
                    current = int(f.read().strip())
            except (FileNotFoundError, ValueError):
                current = 1
            if next_number <= current:
                return
            tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
            with open(tmp, 'w') as f:
                f.write(str(int(next_number)))
            os.replace(tmp, path)

    # --- queue records ---------------------------------------------------

    def put(self, record: Dict, state: str) -> None:
        path = self._queue_path(state, record['id'])
        tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(record, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
        record['status'] = state

    def get(self, record_id: str) -> Optional[Dict]:
        for state in (PENDING, REVIEW, BATCHED):
            path = self._queue_path(state, record_id)
            if os.path.exists(path):
                with open(path, encoding='utf-8') as f:
                    record = json.load(f)
                record['status'] = state
                return record
        return None

    def list(self, state: str) -> List[Dict]:
        """Every record in one queue, oldest first."""
        folder = os.path.join(self.queue_root, state)
        records = []
        for name in sorted(os.listdir(folder)):
            if not name.endswith('.json'):
                continue
            try:
                with open(os.path.join(folder, name), encoding='utf-8') as f:
                    record = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                # Moved by another worker between the listing and the read.
                continue
            record['status'] = state
            records.append(record)
        # Filing order, with the message number breaking ties between messages
        # filed in the same second -- otherwise the order depends on the random
        # suffix in the id, and a batch comes out shuffled.
        records.sort(key=lambda r: (r.get('filed_utc', ''), r.get('seq', 0)))
        return records

    def move(self, record: Dict, to_state: str) -> None:
        from_state = record.get('status')
        self.put(record, to_state)
        if from_state and from_state != to_state:
            try:
                os.remove(self._queue_path(from_state, record['id']))
            except FileNotFoundError:
                pass

    # --- the radio station's check-ins -------------------------------------
    #
    # The station that collects traffic is on the network only some of the
    # time, so "has it been in lately?" is the question the duty operator
    # actually needs answered. Without it, a laptop that quietly stopped
    # collecting looks exactly like a quiet night.

    def record_checkin(self, waiting: int, took: Optional[str] = None) -> None:
        path = os.path.join(self.root, 'last_checkin.json')
        state = self.last_checkin() or {'first_seen': None, 'collected': 0}
        now = _now()
        state['at'] = now
        state['first_seen'] = state.get('first_seen') or now
        state['waiting'] = waiting
        if took:
            state['collected'] = state.get('collected', 0) + 1
            state['last_collected'] = took
            state['last_collected_at'] = now
        tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=2)
        os.replace(tmp, path)

    def last_checkin(self) -> Optional[Dict]:
        path = os.path.join(self.root, 'last_checkin.json')
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return None

    # --- batch files ------------------------------------------------------

    def write_batch(self, batch_id: str, content: str, meta: Dict) -> str:
        """Put a batch file in the outbox folder and record what is in it.

        Call with the queue lock held: the check that a file name is free and
        the write that takes it must not interleave with another worker's.
        """
        group, filename = meta['group'], meta['filename']
        if not _SAFE_NAME.match(group) or not _SAFE_NAME.match(filename) or '..' in filename:
            raise ValueError(f'unsafe batch file name: {group!r}/{filename!r}')
        if not os.path.isdir(self.outbox_dir):
            # Refuse rather than write into whatever is left where the folder
            # was. The messages stay pending and nothing is lost.
            raise OutboxMissing(f'outbox folder is missing: {self.outbox_dir}')

        folder = os.path.join(self.outbox_dir, group)
        os.makedirs(folder, exist_ok=True)
        final = os.path.join(folder, filename)
        if os.path.exists(final):
            stem, ext = os.path.splitext(filename)
            filename = f'{stem}_{batch_id}{ext}'
            final = os.path.join(folder, filename)

        tmp = os.path.join(folder, f'.{filename}.{os.getpid()}.tmp')
        with open(tmp, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        os.replace(tmp, final)

        meta['filename'] = filename
        meta['relpath'] = f'{group}/{filename}'
        meta_path = self._spool_path('outbox', batch_id, 'json')
        tmp = f'{meta_path}.{os.getpid()}.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)
        os.replace(tmp, meta_path)
        return final

    def _outbox_metas(self) -> List[Dict]:
        folder = os.path.join(self.spool_root, 'outbox')
        metas = []
        for name in sorted(os.listdir(folder)):
            if not name.endswith('.json'):
                continue
            try:
                with open(os.path.join(folder, name), encoding='utf-8') as f:
                    metas.append(json.load(f))
            except (FileNotFoundError, json.JSONDecodeError):
                continue
        metas.sort(key=lambda b: b.get('built_utc', ''))
        return metas

    def _meta(self, batch_id: str) -> Optional[Dict]:
        path = self._spool_path('outbox', batch_id, 'json')
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return None

    def batch_meta(self, batch_id: str) -> Optional[Dict]:
        """What is in a batch that is still in the outbox, or None."""
        return self._meta(batch_id)

    def list_outbox(self) -> List[Dict]:
        """Batches whose file is still in the outbox folder, oldest first."""
        return [m for m in self._outbox_metas() if os.path.exists(self.batch_path(m))]

    def reconcile_outbox(self) -> List[str]:
        """Account for batch files someone has taken out of the outbox folder.

        Once there is a person, a thumb drive or a file share between the
        outbox and the radio, files leave it without this code being told. A
        file that has gone is recorded as having left, so the console shows
        what is really there rather than a list of files that no longer exist.

        A file counts as taken only if the folder it was in is still there. If
        the outbox, or a region folder in it, has gone -- an unmounted disk,
        say -- that is a fault to report, not a sign that every file in it was
        collected, and those batches are left alone until it comes back.
        """
        if not os.path.isdir(self.outbox_dir):
            return []
        gone = []
        for meta in self._outbox_metas():
            path = self.batch_path(meta)
            if os.path.exists(path) or not os.path.isdir(os.path.dirname(path)):
                continue
            meta['sent_utc'] = _now()
            meta['sent_note'] = 'removed from the outbox folder'
            with open(self._spool_path('sent', meta['batch_id'], 'json'), 'w', encoding='utf-8') as f:
                json.dump(meta, f, indent=2, ensure_ascii=False)
            try:
                os.remove(self._spool_path('outbox', meta['batch_id'], 'json'))
            except FileNotFoundError:
                pass
            gone.append(meta['batch_id'])
        return gone

    def read_batch(self, batch_id: str) -> Optional[str]:
        meta = self._meta(batch_id)
        if meta is None:
            return None
        path = self.batch_path(meta)
        if not os.path.exists(path):
            return None
        with open(path, encoding='utf-8', newline='') as f:
            return f.read()

    def batch_filename(self, batch_id: str) -> Optional[str]:
        meta = self._meta(batch_id)
        return meta.get('filename') if meta else None

    def mark_batch_sent(self, batch_id: str, note: str = '') -> bool:
        """Move a batch out of the outbox once the radio station has it.

        Only called after the station confirms it has the file, so a laptop that
        drops off mid-download leaves the batch where it was and simply picks it
        up again next time.
        """
        meta = self._meta(batch_id)
        if meta is None:
            return False
        src = self.batch_path(meta)
        if not os.path.exists(src):
            return False
        # shutil.move rather than os.replace: the outbox may be on another disk.
        shutil.move(src, self._spool_path('sent', batch_id, 'txt'))

        meta['sent_utc'] = _now()
        if note:
            meta['sent_note'] = note
        with open(self._spool_path('sent', batch_id, 'json'), 'w', encoding='utf-8') as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)
        try:
            os.remove(self._spool_path('outbox', batch_id, 'json'))
        except FileNotFoundError:
            pass
        return True


    # --- batches that have been collected ----------------------------------
    #
    # A batch that has been handed over is kept, not thrown away: an operator
    # whose laptop died, or who needs the file a second time for any other
    # reason, can still get it.  It is simply no longer in the outbox, so it is
    # not handed over again by accident.

    def sent_meta(self, batch_id: str) -> Optional[Dict]:
        """What is known about a collected batch, or None."""
        path = self._spool_path('sent', batch_id, 'json')
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return None

    def read_sent_batch(self, batch_id: str) -> Optional[str]:
        """The text of a collected batch file, or None if it was not kept."""
        path = self._spool_path('sent', batch_id, 'txt')
        if not os.path.exists(path):
            return None
        with open(path, encoding='utf-8', newline='') as f:
            return f.read()

    def list_sent(self, limit: int = 25) -> List[Dict]:
        """Collected batches, most recently collected first."""
        folder = os.path.join(self.spool_root, 'sent')
        metas = []
        for name in os.listdir(folder):
            if not name.endswith('.json'):
                continue
            try:
                with open(os.path.join(folder, name), encoding='utf-8') as f:
                    meta = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                continue
            # A file someone lifted straight out of the outbox folder was never
            # ours to keep, so there is nothing to download again.
            meta['has_file'] = os.path.exists(
                os.path.join(folder, name[:-len('.json')] + '.txt'))
            metas.append(meta)
        metas.sort(key=lambda b: b.get('sent_utc', ''), reverse=True)
        return metas[:limit]


def new_id(prefix: str) -> str:
    """A sortable, collision-free id: the timestamp reads well in a listing."""
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    return f'{prefix}-{stamp}-{uuid.uuid4().hex[:6]}'
