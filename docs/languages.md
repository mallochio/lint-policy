# Language coverage

Python retains all seven hooks. Other file types opt in to the same baseline
and receive rules that have a useful counterpart in their syntax.

| Enabled type | Checks beyond file length |
|---|---|
| `typescript`, `javascript` (including TSX/JSX) | Prose comments, declaration docs, named function length, suppression directives, static import placement |
| `go` | Prose comments, declaration docs, named function length, suppression directives. Go's syntax already constrains import placement. |
| `swift`, `dart` | Prose comments, declaration docs, named function length, suppression directives, static import placement |
| `rust`, `csharp`, `kotlin` | Prose comments, declaration docs, named function length. Rust also ratchets direct `allow` and `expect` lint attributes. |
| `shell` (Bash/POSIX), `c`, `cpp`, `cuda`, `objc`, `matlab`, `ruby`, `perl`, `php`, `fortran`, `powershell`, `glsl` | Prose comments and named function length. Recognized tool directives also ratchet in Shell, C/C++/CUDA, MATLAB, Ruby, and PHP. |
| `html`, `css` (including SCSS), `svelte`, `latex` (including BibTeX), `sql` (including PL/pgSQL file extensions), `hcl`, `dockerfile`, `cmake`, `make`, `meson`, `mermaid` | Prose comments where the grammar exposes a comment node. CSS/SCSS also ratchets Stylelint directives. |
| `cython`, `notebook`, `just`, `fluent`, `lean`, `templates`, `roff`, BibTeX `.bst` files | File length only. These format families have no configured offline grammar or require separate treatment for mixed or embedded content. |

Shell files are found by suffix and also, when they have no suffix, by an
`sh`, `bash`, or `dash` interpreter on their `#!` line, so Git hooks and
scripts such as `.agents/setup` are checked. Shell has no doc comment syntax,
so the comment block that opens a script, directly after any `#!` line, and a
comment group directly above a function count as its documentation. A blank
line ends either block; any other comment is prose. Shell does not require
these docs.

Function length measures the declaration through the end of its body. Leading
documentation and separate decorators are outside the span. Declaration docs
use JSDoc, Swift/Dart `///`, Rust doc comments, Kotlin KDoc, C# XML doc comments,
or a Go comment group directly above the declaration. The hook does not require
non-Python module docs. Explicit test roots are exempt by default, as are
common names such as `*.test.ts`, `*_test.go` and `*Tests.swift`. Static imports
are distinct from runtime calls such as `import()` and `require()`. The Python
rule for module-level assignments does not apply to other languages.

Numeric guards stay Python-only: the rule catches `bool` matching Python's
`isinstance(value, int)`. Reinvention guards also stay Python-only: the current
patterns depend on Python types and library semantics. A syntactic object-copy
loop in JavaScript, for example, is not necessarily equivalent to `Object.assign`.

### Suppressions

Use native directive syntax and add the reason, for example:

- `// eslint-disable-next-line eqeqeq -- Required for legacy input.`
- `//nolint:unused // Called by the test harness.`
- `// swiftlint:disable force_cast - Fixture inputs are typed.`
- `# shellcheck disable=SC1091 # CI supplies this file.`
- `// biome-ignore lint/style/useConst: Assigned by the test harness.` (Biome's own reason syntax)
- `#[expect(dead_code, reason = "Used by downstream macros")]`

Build and editor directives are not prose: Swift's `// swift-tools-version:`
and LaTeX's `% !TEX` and `% !BIB` magic comments are allowed.

The version 1 baseline records the normalized directive and its occurrence in
the file; it does not pin line numbers. `comments.directives.<language>` replaces
that language's list of permitted, non-ratcheted comment directives.
`suppressions.directives.<language>` replaces its list of ratcheted comment
directives. These keys do not change Python's `comments.allow` or Rust lint
attributes. The hooks check policy, not whether the underlying tool still needs
the suppression.

### Parser choice and limits

Python uses the same standard-library AST and tokenizer as before. The optional
`polyglot` extra installs Tree-sitter and a pinned wheel containing the native
grammars. The grammar wheel was a 19 MiB download on Linux x86-64. The hooks
do not download grammars, invoke a compiler or language server, or make
network calls at runtime. Python-only installations do not need the extra.

Regexes cannot distinguish code from comment-like text in heredocs, Swift raw
strings, nested comments, or interpolated JSX and templates. Maintaining our
own lexer across the inventory would duplicate language parsers. Running each
language's own toolchain would require several runtimes. Tree-sitter shares
one interface and one install across languages, at the cost of a larger native
wheel and grammar versions that can lag their compilers. The hooks use valid
nodes the parser recovers and skip malformed declarations. They do not validate
syntax, type-check, inspect notebook cells, expand macros or templates, or
recursively lint embedded languages such as scripts inside HTML and Svelte.
Dialect coverage depends on the grammar: SQL does not have a dedicated
PL/pgSQL parser here, and `.mm` files use the Objective-C grammar.
