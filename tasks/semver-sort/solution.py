import re
from dataclasses import dataclass

IDENT_RE = re.compile(r"^[0-9A-Za-z-]+$")
OPERATORS = ("<=", ">=", "!=", "=", "<", ">", "^", "~")


@dataclass(frozen=True)
class _PrePart:
    is_num: bool
    num: int
    text: str

    def key(self) -> tuple[int, int | str]:
        if self.is_num:
            return (0, self.num)
        return (1, self.text)


@dataclass(frozen=True)
class _SemVer:
    major: int
    minor: int
    patch: int
    prerelease: tuple[_PrePart, ...]

    @property
    def core(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    def compare_key(self) -> tuple[int, int, int, int, tuple[tuple[int, int | str], ...]]:
        is_release = 1 if not self.prerelease else 0
        return (
            self.major,
            self.minor,
            self.patch,
            is_release,
            tuple(part.key() for part in self.prerelease),
        )


def _parse_uint(text: str) -> int:
    if not (text and text.isascii() and text.isdigit()):
        raise ValueError(f"invalid number: {text!r}")
    if len(text) > 1 and text[0] == "0":
        raise ValueError(f"leading zero not allowed: {text!r}")
    return int(text)


def _parse_version(raw: str) -> _SemVer:
    if not isinstance(raw, str) or not raw:
        raise ValueError("version must be a non-empty string")

    main_and_pre = raw
    if "+" in main_and_pre:
        main_and_pre, build = main_and_pre.split("+", 1)
        if not build:
            raise ValueError("empty build metadata")
        for ident in build.split("."):
            if not ident or not IDENT_RE.match(ident):
                raise ValueError(f"invalid build identifier: {ident!r}")

    prerelease: tuple[_PrePart, ...] = ()
    if "-" in main_and_pre:
        core_text, pre_text = main_and_pre.split("-", 1)
        if not pre_text:
            raise ValueError("empty prerelease")
        parts: list[_PrePart] = []
        for ident in pre_text.split("."):
            if not ident or not IDENT_RE.match(ident):
                raise ValueError(f"invalid prerelease identifier: {ident!r}")
            if ident.isdigit():
                val = _parse_uint(ident)
                parts.append(_PrePart(True, val, ident))
            else:
                parts.append(_PrePart(False, 0, ident))
        prerelease = tuple(parts)
    else:
        core_text = main_and_pre

    core_parts = core_text.split(".")
    if len(core_parts) != 3:
        raise ValueError(f"expected MAJOR.MINOR.PATCH, got {core_text!r}")
    major = _parse_uint(core_parts[0])
    minor = _parse_uint(core_parts[1])
    patch = _parse_uint(core_parts[2])
    return _SemVer(major, minor, patch, prerelease)


def _parse_clause(token: str) -> tuple[str, _SemVer]:
    for op in OPERATORS:
        if token.startswith(op):
            return op, _parse_version(token[len(op) :])
    return "=", _parse_version(token)


def _parse_spec(spec: str) -> list[tuple[str, _SemVer]]:
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("spec must be a non-empty string")
    if any(ch in spec for ch in "\t\n\r"):
        raise ValueError("spec clauses must be separated by ASCII spaces")
    tokens = [tok for tok in spec.split(" ") if tok]
    if not tokens:
        raise ValueError("spec must contain at least one clause")
    return [_parse_clause(tok) for tok in tokens]


def _satisfies_clause(ver: _SemVer, op: str, target: _SemVer) -> bool:
    vk = ver.compare_key()
    tk = target.compare_key()
    if op == "=":
        return vk == tk
    if op == "!=":
        return vk != tk
    if op == "<":
        return vk < tk
    if op == "<=":
        return vk <= tk
    if op == ">":
        return vk > tk
    if op == ">=":
        return vk >= tk
    if op == "~":
        upper = _SemVer(target.major, target.minor + 1, 0, ()).compare_key()
        return tk <= vk < upper
    # op == "^"
    if target.major > 0:
        upper_core = (target.major + 1, 0, 0)
    elif target.minor > 0:
        upper_core = (0, target.minor + 1, 0)
    else:
        upper_core = (0, 0, target.patch + 1)
    upper = _SemVer(upper_core[0], upper_core[1], upper_core[2], ()).compare_key()
    return tk <= vk < upper


def matches(version: str, spec: str) -> bool:
    ver = _parse_version(version)
    clauses = _parse_spec(spec)
    if ver.prerelease:
        opted_in = any(
            op != "!=" and target.prerelease and target.core == ver.core
            for op, target in clauses
        )
        if not opted_in:
            return False
    return all(_satisfies_clause(ver, op, target) for op, target in clauses)


def latest_matching(versions: list[str], spec: str) -> str | None:
    clauses = _parse_spec(spec)
    parsed = [(raw, _parse_version(raw)) for raw in versions]
    best_raw: str | None = None
    best_ver: _SemVer | None = None
    for raw, ver in parsed:
        if ver.prerelease:
            opted_in = any(
                op != "!=" and target.prerelease and target.core == ver.core
                for op, target in clauses
            )
            if not opted_in:
                continue
        if all(_satisfies_clause(ver, op, target) for op, target in clauses):
            if best_ver is None or ver.compare_key() > best_ver.compare_key():
                best_raw = raw
                best_ver = ver
    return best_raw
