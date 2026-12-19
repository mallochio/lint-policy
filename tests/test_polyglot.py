"""Exercise enabled languages through the existing hooks and baseline commands."""

import pytest

from lintpolicy import check_comments, check_docstrings, check_limits, check_suppressions, check_toplevel
from lintpolicy.config import load_config
from lintpolicy.make_baseline import main as baseline
from support import write_config, write_python

pytest.importorskip("tree_sitter_language_pack")


@pytest.mark.parametrize(
    ("path", "source", "lines"),
    [
        ("src/a.tsx", "const e = <Item<Array<string>>>// text</Item>;\nconst s = `/* text */ ${x /* real */}`;", [2]),
        ("src/a.js", "if (ok) /[//]/.test(text);\nconst total = a / 2; // real\n", [2]),
        ("src/a.go", 'package a\nconst s = `// text`\nvar t = "/* text */" // real\n', [3]),
        ("src/a.swift", 'let s = #"// text"#\n/* outer /* inner */ outer */\nlet r = #/["\']/\x23\n', [2]),
        ("src/a.sh", "#!/bin/bash\ncat <<'END'\n# text\nEND\n# real\n", [5]),
        ("src/a.rs", 'let s = r#"/* text */"#;\n/* outer /* nested */ outer */\n', [2]),
        ("src/a.html", '<div title="<!-- text -->"></div>\n<!-- real -->\n', [2]),
        ("src/a.pgsql", "SELECT $$-- text$$;\nSELECT /* real */ 1;", [2]),
        ("src/a.mmd", "flowchart LR\n%% real\nA --> B\n", [2]),
        ("src/a.scss", 'a { content: "// text";\n // real\n}', [2]),
    ],
)
def test_only_parser_comments_are_rejected(tmp_path, path, source, lines):
    write_config(tmp_path, 'languages = ["all"]\n')
    write_python(tmp_path, path, source)
    assert [f.line for f in check_comments.scan(load_config(tmp_path)).findings] == lines


def test_docs_and_spans_cover_named_arrows_and_decorated_methods(tmp_path):
    write_config(tmp_path, 'languages = ["typescript"]\n[limits]\nfunction-lines = 3\n')
    write_python(
        tmp_path,
        "src/a.ts",
        """/** Utility. */
@sealed()
export class Utility {
  /** Compute the value. */
  @trace()
  run() {
    return 1;
  }
}
export const pending = (x: number) =>
  x + 2;
""",
    )
    config = load_config(tmp_path)
    assert [f.message for f in check_docstrings.scan(config).findings] == ["missing function doc comment: pending"]
    assert check_limits.scan(config).counts == {"function:src/a.ts:Utility.run": 3}


def test_docs_attach_to_dart_methods_and_ignore_go_tool_directives(tmp_path):
    write_config(tmp_path, 'languages = ["dart", "go"]\n')
    write_python(
        tmp_path, "src/a.dart", "/// Utility.\nclass Box {\n  /// Calculates the result.\n  int run() => 1;\n}\n"
    )
    write_python(
        tmp_path,
        "src/a.go",
        "package a\n// Run calculates the result.\n//nolint:unused\nfunc Run() {}\n\n//nolint:unused\nfunc missing() {}\n",
    )
    config = load_config(tmp_path)
    assert [f.message for f in check_docstrings.scan(config).findings] == ["missing function doc comment: missing"]


def test_import_regions_keep_prologues_conditional_imports_and_runtime_loads(tmp_path):
    write_config(tmp_path, 'languages = ["typescript", "swift", "go"]\n')
    write_python(
        tmp_path, "src/a.ts", '"use client";\nimport {\n a\n} from "a";\nconst f = () => import("b");\nimport "c";\n'
    )
    write_python(tmp_path, "src/a.swift", "#if DEBUG\n@testable import App\n#endif\nlet x = 1\nimport Foundation\n")
    write_python(tmp_path, "src/a.go", 'package a\nconst x = 1\nimport "a"\n')
    findings = check_toplevel.scan(load_config(tmp_path)).findings
    assert {(f.path, f.line) for f in findings} == {("src/a.ts", 6), ("src/a.swift", 5)}


def test_polyglot_ratchet_rejects_growth_and_stale_entries(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    write_config(tmp_path, 'languages = ["python", "typescript", "go", "swift"]\n')
    write_python(tmp_path, "src/a.py", "pass  # noqa: F401 - reason: existing\n")
    ts = write_python(tmp_path, "src/a.ts", "// eslint-disable-next-line eqeqeq -- legacy\nx == y;\n")
    go = write_python(tmp_path, "src/a.go", "package a\n//nolint:unused // entry point\nfunc run() {}\n")
    write_python(tmp_path, "src/a.swift", "// swiftlint:disable force_cast - fixture\n")
    assert check_suppressions.main() == 1
    assert baseline(["--write"]) == check_suppressions.main() == baseline(["--check"]) == 0
    capsys.readouterr()
    go.write_text("package a\n")
    ts.write_text(ts.read_text() + "// @ts-ignore\nfoo();\n")
    assert check_suppressions.main() == 1
    output = capsys.readouterr()
    assert "src/a.ts:3: new suppression needs a reason" in output.out
    assert "baseline entry is stale, remove it: src/a.go|nolint: unused // entry point" in output.err


def test_rust_lint_attributes_require_reasons(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    write_config(tmp_path, 'languages = ["rust"]\n')
    write_python(
        tmp_path,
        "src/a.rs",
        '#![allow(dead_code)]\n#[expect(unused, reason = "Used in examples")]\nfn main() {}\n',
    )
    assert check_suppressions.main() == 1
    output = capsys.readouterr().out
    assert "src/a.rs:1: new suppression needs a reason" in output
    assert "src/a.rs:2: new suppression is not registered" in output


def test_file_limits_apply_without_forcing_syntax_rules_on_notebooks(tmp_path):
    write_config(tmp_path, 'languages = ["notebook"]\n[limits]\nfile-lines = 3\n')
    write_python(tmp_path, "src/a.ipynb", '{\n  "cells": []\n}\n')
    config = load_config(tmp_path)
    assert check_limits.scan(config).counts == {"file:src/a.ipynb": 3}
    assert check_comments.scan(config).findings == ()


def test_new_languages_are_opt_in_and_honor_exclusions(tmp_path):
    write_python(tmp_path, "src/a.py", "# Python prose\n")
    write_python(tmp_path, "src/a.ts", "// TypeScript prose\n")
    write_python(tmp_path, "src/vendor/b.ts", "// vendor prose\n")
    write_python(tmp_path, "src/ignore.ts", "// ignored prose\n")
    assert check_comments.scan(load_config(tmp_path)).counts == {"src/a.py": 1}
    write_config(tmp_path, 'languages = ["typescript"]\n[comments]\nexclude = ["**/ignore.ts"]\n')
    assert check_comments.scan(load_config(tmp_path)).counts == {"src/a.ts": 1}
