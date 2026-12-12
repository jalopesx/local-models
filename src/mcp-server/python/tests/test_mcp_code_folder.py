"""mcp-server: the code-folder tools never leave the folder."""

import os
import tempfile
import unittest

import mcp_test_support  # noqa: F401  (puts mcp-server on the path)
from mcp_server.code_folder import CodeFolder, PathNotAllowed


class CodeFolderTest(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "code")
        os.makedirs(self.root)
        with open(os.path.join(self._tmp.name, "secret.txt"), "w") as f:
            f.write("outside")
        self.folder = CodeFolder(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_write_list_and_read(self):
        self.assertEqual({"filename": "app/main.py", "bytes": 12}, self.folder.write_file("app/main.py", "print('hi')\n"))
        self.assertEqual(["app/"], self.folder.list_files()["entries"])
        self.assertEqual(["main.py"], self.folder.list_files("app")["entries"])
        self.assertEqual("print('hi')\n", self.folder.read_file("app/main.py")["content"])
        self.assertEqual("print('hi')\n", self.folder.read_file("app\\main.py")["content"])

    def test_paths_outside_the_folder_are_refused(self):
        for path in ("../secret.txt", "app/../../secret.txt", "..", "/etc/passwd", "C:/Windows/win.ini", "c:\\x.txt", "\\\\server\\share\\x", "a\x00b"):
            with self.subTest(path):
                with self.assertRaises(PathNotAllowed):
                    self.folder.read_file(path)
                with self.assertRaises(PathNotAllowed):
                    self.folder.write_file(path, "x")
        with self.assertRaises(PathNotAllowed):
            self.folder.list_files("..")
        with open(os.path.join(self._tmp.name, "secret.txt")) as f:
            self.assertEqual("outside", f.read())

    def test_dot_dot_inside_the_folder_is_allowed(self):
        self.folder.write_file("a/b.txt", "x")
        self.assertEqual("x", self.folder.read_file("a/../a/b.txt")["content"])

    @unittest.skipIf(os.name == "nt", "symbolic links need privileges on Windows")
    def test_symbolic_link_out_of_the_folder_is_refused(self):
        os.symlink(self._tmp.name, os.path.join(self.root, "escape"))
        with self.assertRaises(PathNotAllowed):
            self.folder.read_file("escape/secret.txt")

    def test_missing_files_binary_files_and_folders(self):
        with self.assertRaises(FileNotFoundError):
            self.folder.read_file("missing.txt")
        with open(os.path.join(self.root, "image.bin"), "wb") as f:
            f.write(b"\xff\xfe\x00\x81")
        with self.assertRaises(ValueError):
            self.folder.read_file("image.bin")
        os.makedirs(os.path.join(self.root, "dir"))
        with self.assertRaises(PathNotAllowed):
            self.folder.write_file("dir", "x")
        with self.assertRaises(PathNotAllowed):
            self.folder.write_file("", "x")


if __name__ == "__main__":
    unittest.main()
