import keyword
import builtins
import pkgutil
import importlib
import os

"""
THIS SCRIPT GENERATES PY.PAW FOR AUTOCOMPLETE, DO NOT RUN IT AGAIN!! unless you want to, go ahead lol
"""

entries = set()

# python keywords
entries.update(keyword.kwlist)

# built-in functions & types
entries.update(dir(builtins))

# standard library modules recursively
stdlib_path = os.path.dirname(os.__file__)  # path to py stdlib

def add_stdlib_modules(path, prefix=""):
    for finder, name, ispkg in pkgutil.iter_modules([path]):
        full_name = f"{prefix}{name}" if prefix else name
        try:
            spec = importlib.util.find_spec(full_name)
            if spec and spec.origin and spec.origin.startswith(stdlib_path):
                if not name.startswith("_"):
                    entries.add(full_name)
                # oo recursion scary
                if ispkg and spec.submodule_search_locations:
                    for loc in spec.submodule_search_locations:
                        add_stdlib_modules(loc, prefix=f"{full_name}.")
        except Exception:
            pass

add_stdlib_modules(stdlib_path)

# yoink some common modules aswell why not, im not making a language server... 
common_modules = ["os", "sys", "math", "json", "pathlib", "re", "itertools", "functools"]
for name in common_modules:
    try:
        m = importlib.import_module(name)
        for attr in dir(m):
            if not attr.startswith("_"):
                entries.add(f"{name}.{attr}")
    except Exception:
        pass

# give methods for built in types 
builtin_types = [list, dict, str, set, tuple, int, float, bool]
for t in builtin_types:
    type_name = t.__name__
    for attr in dir(t):
        if not attr.startswith("_"):
            entries.add(f"{type_name}.{attr}")

# also methods for built in constants too 
for name in dir(builtins):
    obj = getattr(builtins, name)
    if isinstance(obj, (int, float, str, bool, complex)):
        entries.add(repr(obj))

# write ts to py.paw
with open("py.paw", "w", encoding="utf-8") as f:
    for w in sorted(entries):
        f.write(w + "\n")

print(f"Generated py.paw with {len(entries)} entries.")
