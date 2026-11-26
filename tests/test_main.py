"""Tests for the Invent a Word We Need entry program.

Covers the competition gate (1-140 characters, one clean line), the output
directory contract, and the harness run exactly as the grader invokes it.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main


class TestLine(unittest.TestCase):
    def test_line_is_exact(self):
        self.assertEqual(
            main.LINE,
            "scrollvoid: A scroller loses forty minutes online, "
            "recalls no posts, and feels oddly blank.",
        )

    def test_line_length_within_gate(self):
        self.assertGreaterEqual(len(main.LINE), 1)
        self.assertLessEqual(len(main.LINE), 140)
        self.assertEqual(len(main.LINE), 91)

    def test_line_is_ascii(self):
        self.assertTrue(main.LINE.isascii())

    def test_line_is_single_line(self):
        self.assertNotIn("\n", main.LINE)
        self.assertNotIn("\r", main.LINE)

    def test_line_has_one_word_then_definition(self):
        word, _, definition = main.LINE.partition(": ")
        self.assertEqual(word, "scrollvoid")
        self.assertTrue(definition)
        self.assertFalse(definition.startswith(" "))
        # The word is one token: no space, no hyphen inside it.
        self.assertNotIn(" ", word)
        self.assertNotIn("-", word)

    def test_line_is_single_sentence(self):
        # Consistent with validate(): every terminator counts, not just ".".
        terminators = sum(main.LINE.count(m) for m in (".", "!", "?"))
        self.assertEqual(terminators, 1)
        self.assertTrue(main.LINE.endswith("."))


class TestValidate(unittest.TestCase):
    def test_valid_line_passes(self):
        self.assertEqual(main.validate(main.LINE), main.LINE)

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("")

    def test_whitespace_only_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("   ")

    def test_too_long_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("x" * 141)

    def test_exactly_140_accepted(self):
        line = "a" * 139 + "."
        self.assertEqual(main.validate(line), line)

    def test_leading_whitespace_rejected(self):
        with self.assertRaises(ValueError):
            main.validate(" scrollvoid: x.")

    def test_trailing_whitespace_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: x. ")

    def test_newline_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: first line.\nsecond line.")

    def test_carriage_return_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: x.\ry.")

    def test_tab_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("scrollvoid:\tx.")

    def test_two_sentences_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: first. second.")

    def test_two_sentences_exclamation_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: first! second!")

    def test_two_sentences_question_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: first? second?")

    def test_mixed_terminators_rejected(self):
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: first. second!")

    def test_non_string_rejected(self):
        with self.assertRaises(ValueError):
            main.validate(123)  # type: ignore[arg-type]

    def test_emoji_counts_toward_140_limit(self):
        # Emoji are valid UTF-8 and count as characters; the entry itself
        # uses none. Call validate() for real: 139 + 1 emoji = 140 passes,
        # 140 + 1 emoji = 141 is rejected.
        self.assertEqual(main.validate("a" * 139 + "\U0001F600"), "a" * 139 + "\U0001F600")
        with self.assertRaises(ValueError):
            main.validate("a" * 140 + "\U0001F600")

    def test_minimum_one_character_accepted(self):
        # Lower bound of the gate: a single character with no terminator
        # still passes validate().
        self.assertEqual(main.validate("a"), "a")

    def test_forbidden_character_categories(self):
        # One sample per forbidden class validate() guards: C0/C1 control,
        # format (Cf), line/paragraph separators (Zl/Zp), lone surrogate
        # (Cs), and non-ASCII spaces (Zs).
        samples = {
            "C0 NUL": "a\x00b.",
            "C0 BEL": "a\x07b.",
            "C1 DEL": "a\x7fb.",
            "C1 NEL": "a\x85b.",
            "Cf ZWSP": "a\u200bb.",
            "Cf BOM": "a\ufeffb.",
            "Cf RLO": "a\u202eb.",
            "Zl line sep": "a\u2028b.",
            "Zp para sep": "a\u2029b.",
            "Cs surrogate": "a\ud800b.",
            "Zs NBSP": "a\u00a0b.",
            "Zs em-space": "a\u2003b.",
            "Zs hair space": "a\u200ab.",
        }
        for label, line in samples.items():
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    main.validate(line)

    def test_single_period_mid_line_rejected(self):
        # One terminator in the middle is two unfinished clauses, not one
        # sentence — it must fail even though there is only one terminator.
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: first. second")

    def test_terminator_must_be_last_character(self):
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: first! second")
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: first. second!")
        # A Unicode terminator mid-line fails the same way.
        with self.assertRaises(ValueError):
            main.validate("scrollvoid: first… second")

    def test_unicode_terminator_at_end_accepted(self):
        self.assertEqual(main.validate("scrollvoid: x…"), "scrollvoid: x…")


class TestOutputDir(unittest.TestCase):
    def setUp(self):
        # Save and restore the caller's value: the tests must not leak
        # environment changes into the rest of the suite.
        self._saved = os.environ.get("MAKEFUN_OUTPUT_DIR")

    def tearDown(self):
        if self._saved is None:
            os.environ.pop("MAKEFUN_OUTPUT_DIR", None)
        else:
            os.environ["MAKEFUN_OUTPUT_DIR"] = self._saved

    def test_env_value_used_as_given(self):
        os.environ["MAKEFUN_OUTPUT_DIR"] = "/tmp/somewhere"
        self.assertEqual(main.output_dir(), "/tmp/somewhere")

    def test_empty_env_falls_back(self):
        os.environ["MAKEFUN_OUTPUT_DIR"] = ""
        self.assertEqual(main.output_dir(), "/output")

    def test_unset_env_falls_back(self):
        os.environ.pop("MAKEFUN_OUTPUT_DIR", None)
        self.assertEqual(main.output_dir(), "/output")


class TestHarnessRun(unittest.TestCase):
    def run_entry(self, out_dir: str) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["MAKEFUN_OUTPUT_DIR"] = out_dir
        return subprocess.run(
            [sys.executable, "main.py"],
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_harness_run_writes_entry_txt(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_entry(tmp)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, "")
            self.assertEqual(proc.stdout, "")
            with open(os.path.join(tmp, "entry.txt"), encoding="utf-8") as fh:
                content = fh.read()
            self.assertEqual(content, main.LINE)

    def test_harness_run_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            proc1 = self.run_entry(tmp1)
            proc2 = self.run_entry(tmp2)
            self.assertEqual(proc1.returncode, 0)
            self.assertEqual(proc2.returncode, 0)
            with open(os.path.join(tmp1, "entry.txt"), "rb") as fh:
                first = fh.read()
            with open(os.path.join(tmp2, "entry.txt"), "rb") as fh:
                second = fh.read()
            self.assertEqual(first, second)

    def test_no_trailing_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_entry(tmp)
            self.assertEqual(proc.returncode, 0)
            with open(os.path.join(tmp, "entry.txt"), "rb") as fh:
                raw = fh.read()
            self.assertFalse(raw.endswith((b"\n", b"\r")))
            self.assertEqual(len(raw.decode("utf-8")), 91)

    def test_overwrites_longer_existing_entry_txt(self):
        # A stale, longer entry.txt must be truncated cleanly, not left
        # trailing behind the new 91-byte entry.
        with tempfile.TemporaryDirectory() as tmp:
            stale = os.path.join(tmp, "entry.txt")
            with open(stale, "w", encoding="utf-8") as fh:
                fh.write("x" * 140)
            proc = self.run_entry(tmp)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(stale, "rb") as fh:
                raw = fh.read()
            self.assertEqual(raw.decode("utf-8"), main.LINE)
            self.assertEqual(len(raw), 91)

    def test_creates_nested_output_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            nested = os.path.join(tmp, "a", "b")
            proc = self.run_entry(nested)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(os.path.exists(os.path.join(nested, "entry.txt")))


if __name__ == "__main__":
    unittest.main()
