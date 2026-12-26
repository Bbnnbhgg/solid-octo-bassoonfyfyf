"""An offline check of AnimForge's own Luau (no Luau tools on this machine): tokens, block structure (function/if/for/while/do/
repeat ... end/until), brackets, names used but never declared (typos), assignments to globals, and require(script.X) /
require(script.Parent.X) that name a module file that does not exist. Not a full Luau parser: AnimForge's Luau keeps to what this
checks (no type annotations, no if-expressions, no string interpolation), so a clean result means the structure is right.

    problems = check_file(path)          -> ["file:line: message", ...]
    problems = check_tree(folder)        -> every .luau file below it
"""
import os
import re

KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local", "nil", "not", "or",
            "repeat", "return", "then", "true", "until", "while", "continue"}
GLOBALS = set("""game workspace script plugin shared _G Enum Instance Vector3 Vector2 Vector3int16 Vector2int16 CFrame Color3
ColorSequence ColorSequenceKeypoint NumberSequence NumberSequenceKeypoint NumberRange UDim UDim2 Rect Ray RaycastParams
OverlapParams Region3 Region3int16 TweenInfo Random BrickColor PhysicalProperties Font DateTime Axes Faces PathWaypoint
SharedTable Content buffer bit32 utf8 math string table task coroutine os debug typeof type pairs ipairs next select tostring
tonumber print warn error pcall xpcall require setmetatable getmetatable rawget rawset rawequal rawlen assert unpack newproxy
gcinfo tick time wait delay spawn elapsedTime settings UserSettings version collectgarbage stats""".split())
OPS = ["...", "..=", "//=", "..", "==", "~=", "<=", ">=", "+=", "-=", "*=", "/=", "%=", "^=", "//", "::", "->"]
SINGLE = set("+-*/%^#&|~<>=(){}[];:,.")
EXPR_BEFORE_IF = {"=", "(", ",", "{", "[", "return", "and", "or", "not", "..", "+", "-", "*", "/", "==", "~=", "<", ">", "<=", ">="}
NUM = re.compile(r"0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[\d_]*(\.[\d_]*)?([eE][+-]?\d+)?|\.\d[\d_]*([eE][+-]?\d+)?")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def tokens(src, problems, label):
    """[(kind, text, line)]; kind: name, kw, num, str, op"""
    out, i, line, n = [], 0, 1, len(src)
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
        elif c in " \t\r":
            i += 1
        elif src.startswith("--", i):
            m = re.match(r"--\[(=*)\[", src[i:])
            if m:
                close = "]" + m.group(1) + "]"
                j = src.find(close, i)
                if j < 0:
                    problems.append("%s:%d: unclosed long comment" % (label, line))
                    return out
                line += src.count("\n", i, j)
                i = j + len(close)
            else:
                j = src.find("\n", i)
                i = n if j < 0 else j
        elif c in "\"'":
            j, start = i + 1, line
            while j < n and src[j] != c:
                if src[j] == "\\":
                    if src[j + 1:j + 2] == "\n":
                        line += 1
                    j += 1
                elif src[j] == "\n":
                    problems.append("%s:%d: string not closed on its line" % (label, line))
                    break
                j += 1
            out.append(("str", src[i:j + 1], start))
            i = j + 1
        elif c == "`":
            problems.append("%s:%d: string interpolation (`...`) is not checked here: use string.format" % (label, line))
            j = src.find("`", i + 1)
            i = n if j < 0 else j + 1
        elif c == "[" and re.match(r"\[=*\[", src[i:]):
            m = re.match(r"\[(=*)\[", src[i:])
            close = "]" + m.group(1) + "]"
            j = src.find(close, i)
            if j < 0:
                problems.append("%s:%d: unclosed long string" % (label, line))
                return out
            out.append(("str", src[i:j + len(close)], line))
            line += src.count("\n", i, j)
            i = j + len(close)
        elif c.isdigit() or (c == "." and src[i + 1:i + 2].isdigit()):
            m = NUM.match(src, i)
            out.append(("num", m.group(0), line))
            i = m.end()
        elif c.isalpha() or c == "_":
            m = NAME.match(src, i)
            w = m.group(0)
            out.append(("kw" if w in KEYWORDS else "name", w, line))
            i = m.end()
        else:
            op = next((o for o in OPS if src.startswith(o, i)), None)
            if op:
                out.append(("op", op, line))
                i += len(op)
            elif c in SINGLE:
                out.append(("op", c, line))
                i += 1
            else:
                problems.append("%s:%d: unexpected character %r" % (label, line, c))
                i += 1
    return out


class Frame:
    def __init__(self, kind, line, scope=True):
        self.kind, self.line = kind, line
        self.names = set() if scope else None


def check_source(src, label="<luau>", siblings=None, is_init=False):
    problems = []
    toks = tokens(src, problems, label)
    stack = [Frame("chunk", 1)]

    def declared(w):
        return any(f.names is not None and w in f.names for f in stack)

    def declare(w):
        for f in reversed(stack):
            if f.names is not None:
                f.names.add(w)
                return

    def pop(kinds, tok):
        if len(stack) <= 1 or stack[-1].kind not in kinds:
            top = stack[-1]
            problems.append("%s:%d: '%s' does not close '%s' from line %d" % (label, tok[2], tok[1], top.kind, top.line))
            return False
        stack.pop()
        return True

    def function_header(i, frame):
        """after `function`: the name path (first part must exist), then the parameters; returns the index after ')'"""
        j = i + 1
        if j < len(toks) and toks[j][0] == "name":
            first = toks[j][1]
            if not declared(first) and first not in GLOBALS:
                problems.append("%s:%d: function %s...: '%s' is not declared (global function?)" % (label, toks[j][2], first, first))
            j += 1
            while j + 1 < len(toks) and toks[j][1] in (".", ":") and toks[j + 1][0] == "name":
                if toks[j][1] == ":":
                    frame.names.add("self")
                j += 2
        if j >= len(toks) or toks[j][1] != "(":
            problems.append("%s:%d: function without a parameter list" % (label, toks[min(j, len(toks) - 1)][2]))
            return j
        j += 1
        while j < len(toks) and toks[j][1] != ")":
            if toks[j][0] == "name":
                frame.names.add(toks[j][1])
            elif toks[j][1] not in (",", "..."):
                problems.append("%s:%d: unexpected %r in a parameter list (no type annotations here)" % (label, toks[j][2], toks[j][1]))
            j += 1
        return j + 1

    i = 0
    while i < len(toks):
        kind, w, ln = toks[i]
        prev = toks[i - 1][1] if i else ""
        if kind == "kw":
            if w == "function":
                f = Frame("function", ln)
                local_name = prev == "local"
                stack.append(f)
                i = function_header(i, f) if not local_name else function_header(i, f)
                continue
            if w == "local":
                if i + 1 < len(toks) and toks[i + 1][1] == "function":
                    if i + 2 < len(toks) and toks[i + 2][0] == "name":
                        declare(toks[i + 2][1])
                        f = Frame("function", ln)
                        stack.append(f)
                        j = i + 3
                        if toks[j][1] != "(":
                            problems.append("%s:%d: local function without parameters" % (label, ln))
                        j += 1
                        while j < len(toks) and toks[j][1] != ")":
                            if toks[j][0] == "name":
                                f.names.add(toks[j][1])
                            j += 1
                        i = j + 1
                        continue
                j = i + 1
                while j < len(toks) and toks[j][0] == "name":
                    declare(toks[j][1])
                    if j + 1 < len(toks) and toks[j + 1][1] == ",":
                        j += 2
                    else:
                        j += 1
                        break
                i = j
                continue
            if w == "if":
                if prev in EXPR_BEFORE_IF:
                    problems.append("%s:%d: if-expression: write an if statement (not checked here)" % (label, ln))
                stack.append(Frame("if-head", ln))
            elif w == "then":
                if stack[-1].kind != "if-head":
                    problems.append("%s:%d: 'then' without 'if'" % (label, ln))
                else:
                    stack[-1].kind = "if"
            elif w == "elseif":
                if stack[-1].kind != "if":
                    problems.append("%s:%d: 'elseif' outside an if" % (label, ln))
                else:
                    stack[-1].kind, stack[-1].names = "if-head", set()
            elif w == "else":
                if stack[-1].kind != "if":
                    problems.append("%s:%d: 'else' outside an if" % (label, ln))
                else:
                    stack[-1].names = set()
            elif w in ("for", "while"):
                f = Frame(w + "-head", ln)
                stack.append(f)
                if w == "for":
                    j = i + 1
                    while j < len(toks) and toks[j][1] not in ("=", "in"):
                        if toks[j][0] == "name":
                            f.names.add(toks[j][1])
                        j += 1
                    i = j
                    continue
            elif w == "do":
                if stack[-1].kind in ("for-head", "while-head"):
                    stack[-1].kind = "loop"
                else:
                    stack.append(Frame("do", ln))
            elif w == "repeat":
                stack.append(Frame("repeat", ln))
            elif w == "until":
                pop(("repeat",), toks[i])
            elif w == "end":
                pop(("function", "if", "loop", "do"), toks[i])
            elif w == "in" and stack[-1].kind != "for-head":
                problems.append("%s:%d: 'in' outside a for" % (label, ln))
        elif kind == "op":
            if w in "({[" and len(w) == 1:
                stack.append(Frame(w, ln, scope=False))
            elif w in ")}]" and len(w) == 1:
                pop(({")": "(", "}": "{", "]": "["}[w],), toks[i])
        elif kind == "name":
            nxt = toks[i + 1][1] if i + 1 < len(toks) else ""
            if prev in (".", ":") and not (prev == ":" and i > 1 and toks[i - 2][1] == ":"):
                pass                                              # a field or a method
            elif stack[-1].kind == "{" and nxt == "=" and prev in ("{", ",", ";"):
                pass                                              # a table key
            elif not declared(w) and w not in GLOBALS:
                if nxt in ("=", "+=", "-=", "*=", "/=", "..=") and stack[-1].kind not in ("(", "{", "["):
                    problems.append("%s:%d: assigns global '%s' (missing local?)" % (label, ln, w))
                else:
                    problems.append("%s:%d: unknown name '%s'" % (label, ln, w))
            if w == "require" and nxt == "(" and siblings is not None:
                path = [t[1] for t in toks[i + 2:i + 8]]
                if path[:2] == ["script", "."] and is_init and len(path) > 2 and path[2] not in ("Parent",):
                    if path[2] not in siblings:
                        problems.append("%s:%d: require(script.%s): no %s.luau next to it" % (label, ln, path[2], path[2]))
                elif path[:4] == ["script", ".", "Parent", "."] and not is_init and len(path) > 4:
                    if path[4] not in siblings:
                        problems.append("%s:%d: require(script.Parent.%s): no %s.luau next to it" % (label, ln, path[4], path[4]))
        i += 1
    for f in stack[1:]:
        problems.append("%s:%d: '%s' is never closed" % (label, f.line, f.kind))
    return problems


def check_file(path):
    with open(path, encoding="utf8") as fh:
        src = fh.read()
    folder = os.path.dirname(path)
    sib = {os.path.splitext(f)[0].split(".")[0] for f in os.listdir(folder) if f.endswith(".luau")}
    base = os.path.basename(path)
    return check_source(src, base, sib, is_init=base == "init.luau")


def check_tree(folder):
    out = []
    for d, _, files in os.walk(folder):
        for f in sorted(files):
            if f.endswith(".luau"):
                out += check_file(os.path.join(d, f))
    return out


def lines_of(folder):
    """{file: line count} (the ~500-line rule)"""
    out = {}
    for d, _, files in os.walk(folder):
        for f in files:
            if f.endswith(".luau"):
                with open(os.path.join(d, f), encoding="utf8") as fh:
                    out[os.path.relpath(os.path.join(d, f), folder)] = sum(1 for _ in fh)
    return out


if __name__ == "__main__":
    import sys
    from ..core import paths
    found = check_tree(sys.argv[1] if len(sys.argv) > 1 else paths.LUAU)
    print("\n".join(found) or "luau_check: clean")
    sys.exit(1 if found else 0)
