"""Swift request builders with explicit method: and path: arguments."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..base import line_at
from ..calls import code_matches
from ..langs import SWIFT
from ..strings import call_arguments
from .dialect import build_consumer_contract

if TYPE_CHECKING:
    from repowise.core.workspace.contracts import Contract

    from ..base import ScanContext

_CALL = re.compile(r"\b[A-Za-z_]\w*\s*\(\s*(?=(?:method|path)\s*:)")
_METHOD = re.compile(r'(?:"([A-Za-z]+)"|\.(\w+))')
_VERBS = {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"}
_PATH = re.compile(r'"([^"\n]+)"')
_PARAM = re.compile(r"(?<=/)\\\(\s*\w+(?:\.\w+)*\s*\)(?=/|[?#]|$)")


class SwiftClientsDialect:
    name = "swift-clients"
    extensions = SWIFT
    requires = ("method",)

    def extract(self, ctx: ScanContext) -> list[Contract]:
        contracts = []
        for hit in code_matches(ctx, _CALL):
            if ctx.in_string(hit.start()):
                continue
            args = call_arguments(ctx.content, ctx.content.index("(", hit.start(), hit.end()))
            if not args:
                continue
            # Never mix labels across switch arms or nested payload constructors.
            fields = {}
            for arg in args:
                label, _, value = arg.partition(":")
                fields[label.strip()] = value.strip()
            verb = _METHOD.fullmatch(fields.get("method", ""))
            path = _PATH.fullmatch(fields.get("path", ""))
            if not verb or not path:
                continue
            method = (verb[1] or verb[2]).upper()
            url = _PARAM.sub("{param}", path[1])
            if method not in _VERBS or "\\" in url or "/" not in url:
                continue
            contract = build_consumer_contract(
                ctx, method=method, url=url, client="swift", line=line_at(ctx.content, hit.start())
            )
            if contract is not None:
                contracts.append(contract)
        return contracts
