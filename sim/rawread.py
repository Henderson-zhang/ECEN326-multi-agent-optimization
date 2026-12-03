"""Minimal LTspice .raw reader (binary, real or complex). Returns (names, dict name->numpy array)."""
import numpy as np


def read_raw(path):
    data = open(path, "rb").read()
    # header is UTF-16LE text up to 'Binary:\n'
    marker = "Binary:\n".encode("utf-16-le")
    i = data.find(marker)
    header = data[:i].decode("utf-16-le")
    body = data[i + len(marker):]
    lines = header.splitlines()
    nvars = npts = 0
    flags = ""
    names = []
    for k, ln in enumerate(lines):
        if ln.startswith("No. Variables:"):
            nvars = int(ln.split(":")[1])
        elif ln.startswith("No. Points:"):
            npts = int(ln.split(":")[1])
        elif ln.startswith("Flags:"):
            flags = ln.lower()
        elif ln.startswith("Variables:"):
            for j in range(nvars):
                parts = lines[k + 1 + j].split()
                names.append(parts[1])
    out = {}
    if "complex" in flags:
        arr = np.frombuffer(body, dtype=np.complex128, count=nvars * npts).reshape(npts, nvars)
        for j, n in enumerate(names):
            out[n] = arr[:, j]
    elif "double" in flags:
        arr = np.frombuffer(body, dtype=np.float64, count=nvars * npts).reshape(npts, nvars)
        for j, n in enumerate(names):
            out[n] = arr[:, j]
    else:  # time double, rest float32
        rec = np.dtype([("t", np.float64)] + [(f"v{j}", np.float32) for j in range(1, nvars)])
        arr = np.frombuffer(body, dtype=rec, count=npts)
        out[names[0]] = np.abs(arr["t"])
        for j in range(1, nvars):
            out[names[j]] = arr[f"v{j}"].astype(np.float64)
    return names, out
