"""Regenerate the committed grammar from the spec text, with negative controls.

Needs the Perl toolchain in docs/BUILD_CONTRACT.md, so it lives in smoke/ and is
not part of the standard-library suite in tests/. Every tool runs as a
subprocess, so Devel::Cover (PERL5OPT) measures the real scripts.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = ROOT / "yaml-spec-1.2.txt"
YAML = ROOT / "yaml-spec-1.2.yaml"
JSON = ROOT / "yaml-spec-1.2.json"
COMMENTS = ROOT / "yaml-spec-1.2-comments.yaml"
SUMS = ROOT / "SHA256SUMS"


def run(*args: object) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], cwd=ROOT, capture_output=True, check=False)


def digest_errors(sums: str, root: Path = ROOT) -> list[str]:
    """Problems with a SHA256SUMS text: bad digest, missing file or uncovered grammar file."""
    listed = dict(reversed(line.split("  ", 1)) for line in sums.splitlines() if line)
    want = {p.name for p in root.glob("yaml-spec-1.2*")}
    errors = [f"not listed: {n}" for n in sorted(want - set(listed))]
    for name, digest in sorted(listed.items()):
        path = root / name
        if not path.is_file():
            errors.append(f"missing: {name}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            errors.append(f"digest mismatch: {name}")
    return errors


class ToolCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def write(self, name: str, text: str) -> Path:
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path


class Regeneration(ToolCase):
    def html_to_yaml(self, text: Path) -> subprocess.CompletedProcess:
        return run("bin/yaml-grammar-html-to-yaml", text, COMMENTS)

    def test_grammar_yaml_is_rebuilt_byte_for_byte_from_the_spec_text(self):
        done = self.html_to_yaml(TEXT)
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        self.assertEqual(done.stdout, YAML.read_bytes())

    def test_comments_are_rebuilt_byte_for_byte_from_the_grammar(self):
        done = run("bin/yaml-grammar-to-comments", YAML)
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        self.assertEqual(done.stdout, COMMENTS.read_bytes())

    def test_a_changed_production_in_the_spec_text_changes_the_grammar(self):
        source = TEXT.read_text("utf-8")
        old = "c-sequence-entry ::= “-”"
        self.assertEqual(source.count(old), 1)
        done = self.html_to_yaml(self.write("spec.txt", source.replace(old, "c-sequence-entry ::= “+”")))
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        self.assertNotEqual(done.stdout, YAML.read_bytes())
        self.assertIn(b"c-sequence-entry: '+'", done.stdout)

    def test_missing_input_files_are_refused(self):
        self.assertNotEqual(self.html_to_yaml(self.tmp / "absent.txt").returncode, 0)
        done = run("bin/yaml-grammar-html-to-yaml", TEXT, self.tmp / "absent.yaml")
        self.assertNotEqual(done.returncode, 0)


class Parity(ToolCase):
    def parity(self, data: object = None, minimum: str = "211") -> subprocess.CompletedProcess:
        path = JSON if data is None else self.write("grammar.json", json.dumps(data))
        return run("perl", "smoke/yaml_json_parity.pl", YAML, path, minimum)

    def rejected(self, message: str, done: subprocess.CompletedProcess) -> None:
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn(message.encode(), done.stdout)

    def test_committed_json_equals_the_grammar(self):
        done = self.parity()
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn(b"rules=211", done.stdout)

    def test_every_kind_of_difference_is_rejected(self):
        good = json.loads(JSON.read_text("utf-8"))
        lists = next(k for k, v in good.items() if isinstance(v, dict) and isinstance(v.get("(any)"), list))
        cases = {
            "value yaml=-": {**good, "c-sequence-entry": "+"},
            "json=null": {**good, "c-sequence-entry": None},
            "type yaml=scalar json=ARRAY": {**good, "c-sequence-entry": ["-"]},
            "key sets differ": {k: v for k, v in good.items() if k != "c-sequence-entry"},
            "length yaml=": {**good, lists: {**good[lists], "(any)": good[lists]["(any)"][:-1]}},
        }
        for message, data in cases.items():
            with self.subTest(message=message):
                self.rejected(message, self.parity(data))

    def test_a_flood_of_differences_is_capped_but_counted(self):
        good = json.loads(JSON.read_text("utf-8"))
        done = self.parity({k: ("changed" if isinstance(v, str) else v) for k, v in good.items()})
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout.count(b"::error"), 21)

    def test_too_few_rules_and_bad_calls_are_rejected(self):
        self.rejected("Zero-test guard", self.parity(minimum="212"))
        self.assertNotEqual(run("perl", "smoke/yaml_json_parity.pl").returncode, 0)
        absent = run("perl", "smoke/yaml_json_parity.pl", YAML, self.tmp / "absent.json", "211")
        self.assertNotEqual(absent.returncode, 0)


class Digests(unittest.TestCase):
    def test_committed_digests_cover_every_grammar_file(self):
        self.assertEqual(digest_errors(SUMS.read_text("utf-8")), [])

    def test_a_wrong_missing_or_uncovered_entry_is_reported(self):
        lines = SUMS.read_text("utf-8").splitlines()
        wrong = "\n".join(["0" * 64 + lines[0][64:], *lines[1:]])
        self.assertEqual(len(digest_errors(wrong)), 1)
        self.assertEqual(len(digest_errors("\n".join(lines[1:]))), 1)
        self.assertEqual(digest_errors("\n".join([*lines, "0" * 64 + "  gone.yaml"])), ["missing: gone.yaml"])


if __name__ == "__main__":
    os.environ.setdefault("LC_ALL", "C.UTF-8")
    unittest.main()
