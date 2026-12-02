"""Read and stage JSON snapshots. A Git commit publishes the set."""
import json
import os
import tempfile


def _reject_constant(value):
    raise ValueError('Invalid JSON constant: ' + value)


def read_json(path, default, *, strict=False):
    try:
        options = {'parse_constant': _reject_constant} if strict else {}
        value = json.loads(path.read_text(encoding='utf-8'), **options)
        if strict and not isinstance(value, type(default)):
            raise ValueError('Unexpected snapshot type')
        return value
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        if strict:
            raise
        return default


def write_json(path, value):
    write_snapshots([(path, value)])


def write_snapshots(snapshots):
    """Serialize and flush every snapshot before replacing any destination."""
    staged = []
    try:
        for path, value in snapshots:
            with tempfile.NamedTemporaryFile(
                mode='w', encoding='utf-8', dir=path.parent,
                prefix=path.name + '.', suffix='.tmp', delete=False,
            ) as stream:
                staged.append((stream.name, path))
                json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
        for temporary, path in staged:
            os.replace(temporary, path)
    finally:
        for temporary, _ in staged:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
