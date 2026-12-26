import hashlib
import tempfile
import unittest
from pathlib import Path
from dw_engine.graph import build_repository_graph
from dw_engine.review_chunks import chunk_diff

class RepositoryGraphTests(unittest.TestCase):
    def test_builds_module_and_symbol_edges(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/"pkg").mkdir()
            (root/"pkg"/"__init__.py").write_text("")
            (root/"pkg"/"core.py").write_text("def calculate():\n    return 7\n")
            (root/"consumer.py").write_text("from pkg.core import calculate\nVALUE = calculate()\n")
            graph=build_repository_graph(root)
            edges={(e.source,e.target,e.kind) for e in graph.edges}
            self.assertIn(("file:consumer.py","file:pkg/core.py","imports"),edges)
            self.assertIn(("file:consumer.py","symbol:pkg/core.py:calculate","uses_symbol"),edges)
    def test_indexes_package_submodule_imports_and_symbol_definitions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "pkg"
            package.mkdir()
            (package / "__init__.py").write_text("from . import core\\n", encoding="utf-8")
            (package / "core.py").write_text(
                "def calculate():\\n    return 7\\n", encoding="utf-8"
            )
            (root / "consumer.py").write_text(
                "from pkg import core\\nVALUE = core.calculate()\\n", encoding="utf-8"
            )
            (root / "qualified.py").write_text(
                "import pkg.core as core\\nVALUE = core.calculate()\\n", encoding="utf-8"
            )

            graph = build_repository_graph(root)
            edges = {(edge.source, edge.target, edge.kind) for edge in graph.edges}
            self.assertIn(("file:pkg/__init__.py", "file:pkg/core.py", "imports"), edges)
            self.assertIn(("file:consumer.py", "file:pkg/core.py", "imports"), edges)
            self.assertIn(("file:qualified.py", "file:pkg/core.py", "imports"), edges)
            self.assertIn(("file:pkg/core.py", "symbol:pkg/core.py:calculate", "defines"), edges)
            self.assertIn(("file:consumer.py", "symbol:pkg/core.py:calculate", "uses_symbol"), edges)
            self.assertIn(("file:qualified.py", "symbol:pkg/core.py:calculate", "uses_symbol"), edges)

    def test_graph_is_bounded_and_deterministic(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/"a.py").write_text("VALUE=1\n"); (root/"b.py").write_text("VALUE=2\n")
            a=build_repository_graph(root,max_files=1); b=build_repository_graph(root,max_files=1)
            self.assertTrue(a.truncated); self.assertEqual(a.to_dict(),b.to_dict())

class DiffChunkTests(unittest.TestCase):
    def test_chunks_are_lossless_and_hash_verified(self):
        diff="diff --git a/a.py b/a.py\n"+"".join(f"+line {i}\n" for i in range(2000))
        chunks=chunk_diff(diff,max_chars=512)
        self.assertGreater(len(chunks),1); self.assertEqual("".join(x.content for x in chunks),diff)
        for chunk in chunks: self.assertEqual(chunk.sha256,hashlib.sha256(chunk.content.encode()).hexdigest())
    def test_oversized_line_is_preserved(self):
        line="+"+"x"*1000+"\n"; self.assertEqual(chunk_diff(line,max_chars=256)[0].content,line)
    def test_rejects_small_chunk_size(self):
        with self.assertRaises(ValueError): chunk_diff("diff",max_chars=10)

if __name__=="__main__": unittest.main()
