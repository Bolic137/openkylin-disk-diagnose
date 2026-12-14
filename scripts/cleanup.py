"""Explicitly selected old installers, system Trash and recoverable operation log."""
import json
import os
from pathlib import Path
import sqlite3
import stat
import time
import uuid
from contextlib import contextmanager

EXTENSIONS = {'.deb', '.rpm', '.iso'}


def checked_path(path, home=None):
    home = Path(home or Path.home()).resolve()
    path = Path(os.path.abspath(os.path.expanduser(str(path))))
    relative = path.relative_to(home)
    if not relative.parts or any(p.startswith('.') for p in relative.parts):
        raise ValueError('清理仅限主文件夹内的非隐藏子目录，保护配置和回收站。')
    current = home
    for part in relative.parts:
        current /= part
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('清理不接受符号链接或重解析路径。')
    return path


def identity(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def candidates(root, days=30, minimum=0, cancel=None, home=None, limit=100000, timeout=30):
    if not 0 <= days <= 36500 or minimum < 0:
        raise ValueError('保留天数或最小大小无效。')
    root = checked_path(root, home)
    if not root.is_dir():
        raise ValueError('请选择文件夹。')
    now, started = time.time(), time.monotonic()
    result = {'root': str(root), 'days': days, 'minimum': minimum, 'rows': [], 'partial': False, 'errors': [], 'entries': 0}
    def error(exc):
        result['partial'] = True
        if len(result['errors']) < 20:
            result['errors'].append(str(exc))
    device = root.stat().st_dev
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=error):
        result['entries'] += 1
        if result['entries'] > limit or time.monotonic() - started > timeout or (cancel and cancel()):
            result['partial'] = True
            return result
        kept = []
        for name in dirs:
            try:
                child = checked_path(Path(directory) / name, home)
                info = child.lstat()
                if info.st_dev == device and len(child.relative_to(root).parts) < 64:
                    kept.append(name)
            except (OSError, ValueError):
                pass
        dirs[:] = kept
        for name in files:
            result['entries'] += 1
            if result['entries'] > limit or time.monotonic() - started > timeout or (cancel and cancel()):
                result['partial'] = True
                return result
            if Path(name).suffix.lower() not in EXTENSIONS or name.startswith('.'):
                continue
            try:
                path = checked_path(Path(directory) / name, home)
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_dev != device or info.st_nlink != 1:
                    continue
                age = (now - info.st_mtime) / 86400
                if age >= days and info.st_size >= minimum:
                    result['rows'].append({'path': str(path), 'bytes': info.st_size, 'age_days': int(age),
                        'identity': identity(info), 'reason': '{} 安装介质，已 {} 天未修改；需人工确认用途'.format(path.suffix.lower(), int(age))})
                if len(result['rows']) >= 2000:
                    result['partial'] = True
                    return result
            except (OSError, ValueError) as exc:
                error(exc)
    result['rows'].sort(key=lambda row: (-row['bytes'], row['path']))
    return result


class GioTrash:
    def __init__(self):
        if os.name != 'posix':
            raise RuntimeError('系统回收站操作仅在Linux桌面支持。')
        import gi
        gi.require_version('Gio', '2.0')
        from gi.repository import Gio
        self.Gio = Gio

    def entries(self):
        Gio = self.Gio
        trash = Gio.File.new_for_uri('trash:///')
        items = trash.enumerate_children('standard::name,standard::size,trash::orig-path', Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, None)
        result = {}
        try:
            while True:
                item = items.next_file(None)
                if item is None:
                    break
                original = item.get_attribute_byte_string('trash::orig-path')
                if isinstance(original, bytes):
                    original = os.fsdecode(original)
                result[trash.get_child(item.get_name()).get_uri()] = (original, item.get_size())
        finally:
            items.close(None)
        return result

    def trash(self, path):
        before = self.entries()
        if not self.Gio.File.new_for_path(path).trash(None):
            raise OSError('系统回收站未确认操作成功。')
        try:
            matches = [uri for uri, (original, _) in self.entries().items() if uri not in before and original == path]
            return matches[0] if len(matches) == 1 else ''
        except Exception:
            return ''  # Still in system Trash; restore via the file manager.

    def restore(self, uri, path, size):
        if self.entries().get(uri) != (path, size):
            raise ValueError('回收站记录已变化或已被清空，请在系统回收站核对。')
        if not self.Gio.File.new_for_uri(uri).move(self.Gio.File.new_for_path(path), self.Gio.FileCopyFlags.NONE, None, None, None):
            raise OSError('系统未确认恢复成功，请在回收站核对。')


class CleanupStore:
    def __init__(self, database=None, backend=None, home=None):
        self.home = Path(home or Path.home()).resolve()
        self.database = Path(database or self.home / '.local/share/openkylin-disk-diagnose/operations.sqlite3')
        self.database.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.backend = backend
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS operations (id TEXT PRIMARY KEY, path TEXT, size INTEGER, uri TEXT, state TEXT, created REAL, message TEXT)')

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(str(self.database), timeout=5)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def records(self):
        with self.connect() as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute('SELECT * FROM operations ORDER BY created DESC LIMIT 500')]

    def record(self, record_id):
        with self.connect() as db:
            db.row_factory = sqlite3.Row
            row = db.execute('SELECT * FROM operations WHERE id=?', (record_id,)).fetchone()
            return dict(row) if row else None

    def clear_records(self):
        """Remove all history rows, without accessing original or trashed files."""
        with self.connect() as db:
            return db.execute('DELETE FROM operations').rowcount

    def trash(self, row, root, days, minimum=0):
        root = checked_path(root, self.home)
        path = checked_path(row['path'], self.home)
        path.relative_to(root)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or identity(info) != row['identity']:
            raise ValueError('文件在扫描后已变化，请重新扫描。')
        if path.suffix.lower() not in EXTENSIONS or info.st_size < minimum or time.time() - info.st_mtime < days * 86400:
            raise ValueError('文件不再满足清理条件。')
        backend = self.backend or GioTrash()
        record_id = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('INSERT INTO operations VALUES (?,?,?,?,?,?,?)', (record_id, str(path), info.st_size, '', 'pending', time.time(), '操作已记录；若程序中断，请在系统回收站核对'))
            db.commit()
            try:
                uri = backend.trash(str(path))
                db.execute('UPDATE operations SET uri=?,state=?,message=? WHERE id=?', (uri, 'trashed' if uri else 'system-trash', '已移入系统回收站' if uri else '已移入回收站，请通过系统回收站恢复', record_id))
            except Exception as exc:
                db.execute('UPDATE operations SET state=?,message=? WHERE id=?', ('failed', str(exc), record_id))
        return record_id

    def restore(self, record_id):
        with self.connect() as db:
            row = db.execute('SELECT path,size,uri,state FROM operations WHERE id=?', (record_id,)).fetchone()
            if not row or row[3] != 'trashed':
                raise ValueError('这条记录不可自动恢复，请检查系统回收站。')
            path, size, uri, _ = row
            if os.path.lexists(path):
                raise ValueError('原位置已有同名文件，恢复不会覆盖它。')
            checked_path(Path(path).parent, self.home)
            (self.backend or GioTrash()).restore(uri, path, size)
            db.execute('UPDATE operations SET state=?,message=? WHERE id=?', ('restored', '已恢复到原位置', record_id))
