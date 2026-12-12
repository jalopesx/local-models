"""Code-folder tools: every path stays inside the configured folder."""

import os

MAX_READ_BYTES = 1024 * 1024


class PathNotAllowed(Exception):
    pass


class CodeFolder:

    def __init__(self, root):
        self._root = os.path.realpath(root)

    @property
    def root(self):
        return self._root

    def resolve(self, relative):
        """Absolute path of a path given by the model; refuses anything outside the folder."""
        relative = (relative or "").strip()
        if "\x00" in relative:
            raise PathNotAllowed("invalid path")
        normalised = relative.replace("\\", "/")
        if normalised.startswith("/") or (len(normalised) > 1 and normalised[1] == ":"):
            raise PathNotAllowed("absolute paths are not allowed: use a path relative to the code folder")
        path = os.path.realpath(os.path.join(self._root, normalised))
        if path != self._root and os.path.commonpath([self._root, path]) != self._root:
            raise PathNotAllowed("the path leaves the code folder")
        return path

    def relative(self, path):
        return os.path.relpath(path, self._root).replace(os.sep, "/")

    def list_files(self, subfolder=""):
        folder = self.resolve(subfolder)
        if not os.path.isdir(folder):
            raise FileNotFoundError("folder not found: " + (subfolder or "."))
        entries = []
        for name in sorted(os.listdir(folder)):
            full = os.path.join(folder, name)
            entries.append(name + "/" if os.path.isdir(full) else name)
        return {"folder": self.relative(folder), "entries": entries}

    def read_file(self, filename):
        path = self.resolve(filename)
        if not os.path.isfile(path):
            raise FileNotFoundError("file not found: " + filename)
        if os.path.getsize(path) > MAX_READ_BYTES:
            raise ValueError("the file is larger than {} bytes".format(MAX_READ_BYTES))
        with open(path, "rb") as f:
            data = f.read()
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("the file is not a UTF-8 text file")
        return {"filename": self.relative(path), "content": content}

    def write_file(self, filename, content):
        path = self.resolve(filename)
        if path == self._root or os.path.isdir(path):
            raise PathNotAllowed("the path is a folder")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = content.encode("utf-8")
        with open(path, "wb") as f:
            f.write(data)
        return {"filename": self.relative(path), "bytes": len(data)}
