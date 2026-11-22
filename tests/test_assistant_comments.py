from __future__ import annotations

import json

from tools.project.assistant_comments import collect_assistant_comments
from tools.webapi.file_browser import _build_file_response


def test_collects_only_standalone_comments_with_current_file_revision(tmp_path):
    source = tmp_path / "file name.py"
    source.write_bytes(b"first\r\nsecond\r\nthird\r\n")
    body = 'A quoted "value" with a closing } brace.'
    directive = (
        f'::code-comment{{title="Finding" body={json.dumps(body)} '
        'file="file name.py" start=2 end=3 priority=2}'
    )
    response = f"Example:\r\n````text\r\n```\r\n{directive}\r\n````\r\n\r\n{directive}"

    assert collect_assistant_comments(response, str(tmp_path)) == [
        {
            "title": "Finding",
            "body": body,
            "path": str(source.resolve()),
            "file": source.name,
            "start_line": 2,
            "end_line": 3,
            "priority": 2,
            "revision": _build_file_response(source)["revision"],
            "directive": directive,
        }
    ]


def test_rejects_outside_paths_and_invalid_line_anchors(tmp_path):
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    (worktree / "file.py").write_text("one\n", encoding="utf-8")
    (tmp_path / "outside.py").write_text("secret\n", encoding="utf-8")
    directives = [
        '::code-comment{title="Outside" body="Body" file="../outside.py" start=1}',
        '::code-comment{title="Past EOF" body="Body" file="file.py" start=2}',
        '::code-comment{title="Invalid" body="Body" file="file.py" start=1 start=2}',
        '    ::code-comment{title="Example" body="Body" file="file.py" start=1}',
        '> ::code-comment{title="Quoted" body="Body" file="file.py" start=1}',
        "~~~text",
        '::code-comment{title="Fenced" body="Body" file="file.py" start=1}',
        "~~~",
    ]

    assert collect_assistant_comments("\n".join(directives), str(worktree)) == []
