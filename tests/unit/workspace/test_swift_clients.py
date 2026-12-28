"""Swift HTTP request declarations, exercised through the workspace scanner."""

from pathlib import Path

from repowise.core.workspace.extractors.http import HttpExtractor


def test_swift_request_arguments_are_paired_per_call(tmp_path: Path) -> None:
    (tmp_path / "Endpoint.swift").write_text(
        r'''
switch self {
case .list:
    return .init(method: "GET",
                 path: "/api/chat/chats/")
case .create:
    return try .json(method: "POST", path: "/api/chat/chats/", value: body)
case let .detail(id):
    return Request(path: "/api/chat/chats/\(id)/", method: .patch)
case .other:
    return .init(method: .get, path: "user/company-list/")
}
// .init(method: .delete, path: "/api/fake")
/* .json(method: "POST", path: "/api/example") */
let example = """
.init(method: "DELETE", path: "/api/example")
"""
send(method: .post, body: other(path: "/api/unrelated"))
send(method: verb, path: "/api/unknown")
send(method: .delete, path: "/api/" + name)
send(method: .get, path: "\(base)/hidden")
''',
        encoding="utf-8",
    )
    rows = HttpExtractor().extract(tmp_path, "ios")
    assert sorted((c.role, c.contract_id) for c in rows) == [
        ("consumer", "http::GET::/api/chat/chats"),
        ("consumer", "http::GET::/user/company-list"),
        ("consumer", "http::PATCH::/api/chat/chats/{param}"),
        ("consumer", "http::POST::/api/chat/chats"),
    ]
