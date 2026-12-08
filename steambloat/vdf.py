"""Lightweight Valve Data Format (.vdf / .acf) parser."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class VDFParseError(ValueError):
    """Raised when a VDF/ACF file cannot be parsed."""


def _tokenize(text: str) -> list[str]:
    """Tokenize VDF text into strings, '{', and '}' tokens."""
    tokens: list[str] = []
    i = 0
    n = len(text)

    while i < n:
        ch = text[i]

        if ch.isspace():
            i += 1
            continue

        # Line comment: // ...
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            newline = text.find("\n", i + 2)
            if newline == -1:
                break
            i = newline + 1
            continue

        if ch in ("{", "}"):
            tokens.append(ch)
            i += 1
            continue

        if ch == '"':
            i += 1
            buf: list[str] = []
            closed = False
            while i < n:
                c = text[i]
                if c == "\\":
                    if i + 1 < n:
                        nxt = text[i + 1]
                        if nxt == "n":
                            buf.append("\n")
                        elif nxt == "t":
                            buf.append("\t")
                        elif nxt in ('"', "\\"):
                            buf.append(nxt)
                        else:
                            buf.append(nxt)
                        i += 2
                        continue
                if c == '"':
                    closed = True
                    i += 1
                    break
                buf.append(c)
                i += 1
            if not closed:
                raise VDFParseError("Unterminated quoted string in VDF.")
            tokens.append("".join(buf))
            continue

        # Unquoted token
        start = i
        while i < n and not text[i].isspace() and text[i] not in ("{", "}", '"'):
            i += 1
        tokens.append(text[start:i])

    return tokens


def loads(text: str) -> dict[str, Any]:
    """Parse VDF/ACF text into nested Python dictionaries."""
    tokens = _tokenize(text)
    pos = 0
    n = len(tokens)

    def parse_block() -> dict[str, Any]:
        nonlocal pos
        result: dict[str, Any] = {}
        while pos < n:
            tok = tokens[pos]
            if tok == "}":
                pos += 1
                return result
            if tok == "{":
                raise VDFParseError(f"Unexpected '{{' at token index {pos}.")

            key = tok
            pos += 1
            if pos >= n:
                raise VDFParseError(f"Unexpected end of VDF after key {key!r}.")

            val_tok = tokens[pos]
            if val_tok == "{":
                pos += 1
                result[key] = parse_block()
            elif val_tok == "}":
                raise VDFParseError(f"Unexpected '}}' after key {key!r}.")
            else:
                pos += 1
                result[key] = val_tok

        return result

    return parse_block()


def load(path: str | Path, encoding: str = "utf-8") -> dict[str, Any]:
    """Read and parse a VDF/ACF file from disk."""
    p = Path(path)
    text = p.read_text(encoding=encoding, errors="replace")
    return loads(text)


def get_ci(mapping: dict[str, Any], key: str, default: Any = None) -> Any:
    """Case-insensitive dictionary lookup for VDF keys."""
    if key in mapping:
        return mapping[key]
    lower_key = key.lower()
    for k, v in mapping.items():
        if k.lower() == lower_key:
            return v
    return default
