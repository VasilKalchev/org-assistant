"""Tests for org_assistant.decision (the "Help me decide" tree loader)."""

import tempfile
import unittest
from pathlib import Path

from org_assistant.decision import load_tree

VALID = """
root = "start"

[nodes.start]
question = "What is it?"
choices = [
  { label = "Doc", goto = "doc" },
  { label = "Photo", target = "~/Media/Photos" },
]

[nodes.doc]
question = "Which?"
choices = [ { label = "Invoice", target = "~/Docs/Invoices" } ]
"""


class LoadTreeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def _write(self, text: str) -> Path:
        p = self.tmp / "tree.toml"
        p.write_text(text)
        return p

    def test_valid(self):
        tree, errors = load_tree(self._write(VALID))
        self.assertEqual(errors, [])
        self.assertEqual(tree.root, "start")
        self.assertEqual(set(tree.nodes), {"start", "doc"})
        photo = tree.nodes["start"].choices[1]
        self.assertEqual(photo.target, Path.home() / "Media" / "Photos")
        self.assertTrue(photo.target.is_absolute())
        self.assertEqual(tree.nodes["start"].choices[0].goto, "doc")

    def test_missing_and_none(self):
        self.assertEqual(load_tree(None), (None, []))
        self.assertEqual(load_tree(self.tmp / "nope.toml"), (None, []))

    def _errors(self, text: str) -> str:
        tree, errors = load_tree(self._write(text))
        self.assertIsNone(tree)
        self.assertTrue(errors)
        return " | ".join(errors)

    def test_missing_root(self):
        msg = self._errors('[nodes.a]\nquestion="q"\nchoices=[{label="x",target="~/a"}]')
        self.assertIn("root", msg)

    def test_unknown_goto(self):
        msg = self._errors('root="a"\n[nodes.a]\nquestion="q"\nchoices=[{label="x",goto="z"}]')
        self.assertIn("goto", msg)

    def test_both_goto_and_target(self):
        msg = self._errors('root="a"\n[nodes.a]\nquestion="q"\nchoices=[{label="x",goto="a",target="~/a"}]')
        self.assertIn("exactly one", msg)

    def test_neither_goto_nor_target(self):
        msg = self._errors('root="a"\n[nodes.a]\nquestion="q"\nchoices=[{label="x"}]')
        self.assertIn("exactly one", msg)

    def test_missing_question(self):
        msg = self._errors('root="a"\n[nodes.a]\nchoices=[{label="x",target="~/a"}]')
        self.assertIn("question", msg)

    def test_empty_choices(self):
        msg = self._errors('root="a"\n[nodes.a]\nquestion="q"\nchoices=[]')
        self.assertIn("choices", msg)

    def test_no_nodes(self):
        msg = self._errors('root="a"')
        self.assertIn("nodes", msg)

    def test_root_not_a_defined_node(self):
        msg = self._errors('root="bogus"\n[nodes.a]\nquestion="q"\nchoices=[{label="x",target="~/a"}]')
        self.assertIn("not a defined node", msg)

    def test_choice_missing_label(self):
        msg = self._errors('root="a"\n[nodes.a]\nquestion="q"\nchoices=[{target="~/a"}]')
        self.assertIn("missing 'label'", msg)

    def test_invalid_toml_syntax(self):
        tree, errors = load_tree(self._write("not = [valid toml"))
        self.assertIsNone(tree)
        self.assertTrue(errors)

    def test_node_lookup(self):
        tree, _ = load_tree(self._write(VALID))
        self.assertEqual(tree.node("doc").id, "doc")


if __name__ == "__main__":
    unittest.main()
