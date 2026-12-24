from pathlib import Path
import tempfile
import unittest

from dw_engine.language_validation import validate_source
from dw_engine.toolchains import detect_toolchains

class LanguageValidationTests(unittest.TestCase):
    def check(self, suffix, source, expected, language):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / ("sample" + suffix)
            path.write_text(source, encoding="utf-8")
            result = validate_source(path, root=root)
            self.assertEqual(result.status, expected, result.message)
            self.assertEqual(result.language, language)

    def test_python_ast(self):
        self.check(".py", "def add(a, b):\n    return a + b\n", "PASS", "python")

    def test_python_syntax_error(self):
        self.check(".py", "def broken(:\n", "FAIL", "python")

    def test_html_balanced_tags(self):
        self.check(".html", "<main><h1>DW</h1><img src='x'></main>", "PASS", "html")

    def test_html_mismatched_tags(self):
        self.check(".html", "<main><p>broken</main>", "FAIL", "html")

    def test_css_balanced_blocks(self):
        self.check(".css", "main { color: red; }", "PASS", "css")

    def test_css_unbalanced_blocks(self):
        self.check(".css", "main { color: red;", "FAIL", "css")

    def test_json_parse(self):
        self.check(".json", '{"ok": true}', "PASS", "json")

    def test_xml_parse(self):
        self.check(".xml", "<manifest><application /></manifest>", "PASS", "xml")

    def test_go_rust_java_and_kotlin_validators_report_real_status(self):
        cases = [
            (".go", "package main\nfunc main() {}\n", "go"),
            (".rs", "fn main() {}\n", "rust"),
            (".java", "class Sample {}\n", "java"),
            (".kt", "fun main() {}\n", "kotlin"),
        ]
        for suffix, source, language in cases:
            with self.subTest(language=language), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                path = root / ("Sample" + suffix)
                path.write_text(source, encoding="utf-8")
                result = validate_source(path, root=root)
                self.assertIn(result.status, {"PASS", "UNAVAILABLE"})
                self.assertEqual(result.language, language)

    def test_cpp_validator_is_available_or_explicitly_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "sample.cpp"
            path.write_text("int add(int a, int b) { return a + b; }\n", encoding="utf-8")
            result = validate_source(path, root=root)
            self.assertIn(result.status, {"PASS", "UNAVAILABLE"})
            self.assertEqual(result.language, "cpp")

    def test_javascript_validator_is_available_or_explicitly_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "sample.js"
            path.write_text("function add(a, b) { return a + b; }\n", encoding="utf-8")
            result = validate_source(path, root=root)
            self.assertIn(result.status, {"PASS", "UNAVAILABLE"})
            self.assertEqual(result.language, "javascript")

    def test_symlink_source_is_blocked(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            root = Path(directory)
            external = Path(outside) / "outside.py"
            external.write_text("print('outside')", encoding="utf-8")
            link = root / "linked.py"
            link.symlink_to(external)
            result = validate_source(link, root=root)
            self.assertEqual(result.status, "BLOCKED")

    def test_toolchain_detects_cpp_and_web_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "solver.cpp").write_text("int main() { return 0; }", encoding="utf-8")
            (root / "index.html").write_text("<main></main>", encoding="utf-8")
            (root / "site.css").write_text("main { display: block; }", encoding="utf-8")
            ecosystems = {item.ecosystem for item in detect_toolchains(root)}
            self.assertIn("cpp", ecosystems)
            self.assertIn("web-markup", ecosystems)

    def test_generated_javascript_and_cpp_are_validated_before_patch_acceptance(self):
        from gemini_runner import validate_generated_source
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            js_error = validate_generated_source(
                [{"path": "src/bad.js", "content": "const = ;"}], "write JavaScript", root=root
            )
            cpp_error = validate_generated_source(
                [{"path": "src/bad.cpp", "content": "int main( { return 0; }"}], "write C++", root=root
            )
            self.assertIn("javascript source failed", js_error)
            self.assertIn("cpp source failed", cpp_error)


if __name__ == "__main__":
    unittest.main()
