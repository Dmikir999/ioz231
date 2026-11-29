"""Local JSON snapshot access. Git commits publish the set."""
import json
import os
import tempfile

def read_json(path,default,*,strict=False):
    try:
        def reject_constant(value):
            raise ValueError('Invalid JSON constant: '+value)
        value=json.loads(path.read_text(encoding='utf-8'), **({'parse_constant':reject_constant} if strict else {}))
        if strict and not isinstance(value,type(default)):
            raise ValueError('Unexpected snapshot type')
        return value
    except FileNotFoundError:
        return default
    except (OSError,ValueError):
        if strict:
            raise
        return default

def write_json(path,value):
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,
                                         prefix=path.name+'.',suffix='.tmp',delete=False) as stream:
            temporary=stream.name
            json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:
        if temporary is not None:
            try:os.unlink(temporary)
            except FileNotFoundError:pass


def write_snapshots(snapshots):
    """Stage all JSON before replacing files; Git commit is the publication boundary."""
    staged=[]
    try:
        for path,value in snapshots:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,
                                             prefix=path.name+'.',suffix='.tmp',delete=False) as stream:
                staged.append((stream.name,path))
                json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
        for temporary,path in staged:
            os.replace(temporary,path)
    finally:
        for temporary,_ in staged:
            try:os.unlink(temporary)
            except FileNotFoundError:pass
