"""
Ejecuta código del usuario dentro de un subproceso aislado.
Uso: python -I code_runner.py <directorio_de_trabajo>
Lee config.json y input.parquet del directorio; escribe result.parquet y output.json.
"""
import builtins
import contextlib
import io
import json
import os
import sys
import traceback

work = os.path.realpath(sys.argv[1])
config = json.load(open(os.path.join(work, "config.json"), encoding="utf-8"))

import numpy as np
import pandas as pd

for name in config["allowed_imports"]:
    try:
        __import__(name)
    except ImportError:
        pass

read_roots = {work}
read_roots.update(os.path.realpath(p) for p in sys.path if p and os.path.isdir(p))
read_roots.update(os.path.realpath(p) for p in (sys.prefix, sys.base_prefix))
read_roots.update(os.path.realpath(p) for p in config["read_paths"] if os.path.exists(p))
write_root = work
blocked = tuple(config["blocked_events"])
writing = ("w", "a", "x", "+")


def inside(path, root):
    return path == root or path.startswith(root + os.sep)


def hook(event, args):
    if event.startswith(blocked):
        raise PermissionError(f"Operación no permitida: {event}")
    if event == "open":
        path, mode = args[0], args[1]
        if isinstance(path, int):
            return
        real = os.path.realpath(os.fsdecode(path))
        flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
        is_write = any(c in str(mode or "") for c in writing) or bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        if is_write and not inside(real, write_root):
            raise PermissionError("Solo se puede escribir en el directorio temporal.")
        if not is_write and not any(inside(real, root) for root in read_roots):
            raise PermissionError("Lectura de archivos fuera de las rutas permitidas.")
    elif event in ("os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "shutil.copyfile", "shutil.rmtree"):
        for arg in args:
            if isinstance(arg, (str, bytes, os.PathLike)) and not inside(os.path.realpath(os.fsdecode(arg)), write_root):
                raise PermissionError("Solo se puede modificar el directorio temporal.")


real_import = builtins.__import__
allowed = set(config["allowed_imports"])


def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
    if globals is not None and globals.get("__name__") == "__user__" and level == 0:
        if name.split(".")[0] not in allowed:
            raise ImportError(f"Módulo no permitido: {name.split('.')[0]}")
    return real_import(name, globals, locals, fromlist, level)


df = pd.read_parquet(os.path.join(work, "input.parquet"))
namespace = {"__name__": "__user__", "__builtins__": builtins, config["dataset_var"]: df, "pd": pd, "np": np}
code = open(os.path.join(work, "code.py"), encoding="utf-8").read()
compiled = compile(code, "<codigo>", "exec")

buffer = io.StringIO()
error = ""
builtins.__import__ = guarded_import
sys.addaudithook(hook)
try:
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        exec(compiled, namespace)
except BaseException:
    lines = traceback.format_exc().splitlines()
    error = "\n".join(line for line in lines if "code_runner.py" not in line)
finally:
    builtins.__import__ = real_import

result = namespace.get(config["result_var"])
has_result = isinstance(result, pd.DataFrame)
out = {"stdout": buffer.getvalue()[: config["max_output_chars"]], "error": error, "has_result": has_result}
if has_result:
    result.columns = [str(c) for c in result.columns]
    path = os.path.join(work, "result.parquet")
    try:
        result.to_parquet(path, index=False)
    except Exception:
        text = result.copy()
        for column in text.columns:
            if text[column].dtype == object:
                text[column] = text[column].map(lambda v: None if pd.isna(v) else v if isinstance(v, (int, float)) else str(v)).astype("string")
        text.to_parquet(path, index=False)
json.dump(out, open(os.path.join(work, "output.json"), "w", encoding="utf-8"))
