"""Recomputes the arithmetic printed in a text: every "400/1.08 = 370.37" is worked out again. Used by guide.py validate."""
import ast
import math
import operator
import re

NUM = r"\d+(?:\.\d+)?"


def _group(s, i):
    """The {...} group that starts at s[i], and the position after it."""
    if i >= len(s) or s[i] != "{":
        return None, i
    depth = 0
    for j in range(i, len(s)):
        depth += (s[j] == "{") - (s[j] == "}")
        if depth == 0:
            return s[i + 1:j], j + 1
    return None, i


def _py(tex):
    """A purely numeric LaTeX expression as Python, or None."""
    s = tex.replace("{,}", "").replace("\\,", " ").replace("\\;", " ").replace("\\ ", " ").replace("\\!", "").replace("\\%", "%")
    s = re.sub(r"\\(?:left|right|displaystyle|big|Big|bigl|bigr|Bigl|Bigr)(?![a-z])", "", s).replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    s = re.sub(r"\\(?:mathbf|boxed|bm)\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    s = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", s)
    s = s.replace("\\times", "*").replace("\\cdot", "*").replace("×", "*").replace("−", "-").replace("·", "*").replace("[", "(").replace("]", ")").replace("÷", "/")
    out, i = "", 0
    while i < len(s):
        if s.startswith("\\frac", i):
            a, j = _group(s, i + 5)
            b, k = _group(s, j) if a is not None else (None, j)
            if a is None or b is None:
                return None
            pa, pb = _py(a), _py(b)
            if pa is None or pb is None:
                return None
            out, i = out + f"(({pa})/({pb}))", k
        elif s.startswith("\\sqrt", i):
            root = re.match(r"\\sqrt\((\d+)\)", s[i:])
            j = i + (root.end() if root else 5)
            a, k = _group(s, j)
            pa = _py(a) if a is not None else None
            if pa is None:
                return None
            out, i = out + f"(({pa})**(1/{root.group(1) if root else 2}))", k
        elif s.startswith("\\ln", i) or s.startswith("\\exp", i):
            f = "log" if s.startswith("\\ln", i) else "exp"
            j = i + (3 if f == "log" else 4)
            m = re.match(r"\s*(" + NUM + ")", s[j:])
            if m:
                out, i = out + f"math.{f}({m.group(1)})", j + m.end()
            elif re.match(r"\s*\(", s[j:]):
                out, i = out + f"math.{f}", j + len(re.match(r"\s*", s[j:]).group())
            else:
                return None
        elif s[i] == "^":
            a, k = _group(s, i + 1)
            if a is None:
                m = re.match(r"\^(\d)", s[i:])
                if not m:
                    return None
                a, k = m.group(1), i + 2
            pa = _py(a)
            if pa is None:
                return None
            out, i = out + f"**({pa})", k
        elif s[i] == "e" and i + 1 < len(s) and s[i + 1] == "^" and not (out.rstrip()[-1:].isalnum() and s[i - 1:i].isalpha()):
            out, i = out + "math.e", i + 1
        elif s[i] == "%":
            out, i = out + "*0.01", i + 1
        elif s[i] in "0123456789.+-*/() ":
            out, i = out + s[i], i + 1
        elif s[i] in "{}":
            out, i = out + ("(" if s[i] == "{" else ")"), i + 1
        else:
            return None
    out = re.sub(r"(?<=[\d)])\s*(?=\(|math)", "*", out)
    out = re.sub(r"(?<=\))\s*(?=\d)", "*", out)
    return re.sub(r"math\.(log|exp)\*\(", r"math.\1(", out)


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}


def _work_out(node):
    """Only numbers, + - * / **, math.log, math.exp and math.e. Decimals throughout, so a huge power stops at once."""
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_work_out(node.left), _work_out(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _work_out(node.operand)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "math" and node.attr == "e":
        return math.e
    if isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords and isinstance(node.func, ast.Attribute) \
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "math" and node.func.attr in ("log", "exp"):
        return getattr(math, node.func.attr)(_work_out(node.args[0]))
    raise ValueError("not plain arithmetic")


def _value(tex):
    tex = re.sub(r"\((?:\\text\{[^{}]*\}\s*[\d.,\\%\s]*)\)", " ", tex)
    tex = re.sub(r"\\(?:text|mathrm)\{[^{}]*\}(?:\^\{?[23]\}?)?|[✓]|\\checkmark", " ", tex).strip().rstrip(".,;: \\")
    p = _py(tex) if re.search(r"\d", tex) else None
    if p is None or len(p) > 700 or re.search(r"\d\s+\d", p):
        return None
    try:
        v = _work_out(ast.parse(p.strip(), mode="eval").body)
        return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None
    except Exception:
        return None


def _slack(tex):
    """Half a unit of the last printed digit of a plain number, else 0."""
    m = re.fullmatch(r"\s*-?\s*([\d{},. ]+?)\s*(\\?%)?\s*", re.sub(r"\\(?:text|mathrm)\{[^{}]*\}", "", tex).strip().rstrip(".,;: \\"))
    if not m:
        return 0.0
    dec = len(m.group(1).split(".")[1].strip()) if "." in m.group(1) else 0
    return 0.55 * 10 ** -dec * (0.01 if m.group(2) else 1)


def arithmetic_problems(md: str) -> list:
    """["400/1.08 = 380.37: gives 370.37", ...] for equalities between two printed numbers or calculations."""
    out = []
    pieces = [m.group(1) or m.group(2) for m in re.finditer(r"\$\$(.+?)\$\$|(?<![\\$])\$((?:\\.|[^$\\\n])+?)\$", md, flags=re.S)]
    for piece in pieces:
        for part in re.split(r"\\q?quad|\\\\|;|\\Rightarrow|\\implies|\\Longrightarrow|\\to(?![a-z])|\\iff|,(?=\s)|&\s*(?!=)", re.sub(r"\n>?\s*", " ", piece)):
            sides = re.split(r"(?<![<>!\\])=|\\approx|\\simeq", part.replace("&", ""))
            for a, b in zip(sides, sides[1:]):
                if re.search(r"[<>]|\\[lg]eq?(?![a-z])|\\pm|\\mp", a + b):
                    continue
                if not re.search(r"[-+*/^]|\\(?:times|cdot|div|d?frac|sqrt|ln|log|exp)", a.strip().lstrip("-+")):
                    continue  # a label or an account number such as 1111 = 7011: nothing is calculated
                x, y = _value(a), _value(b)
                if x is None or y is None:
                    continue
                room = max(_slack(a), _slack(b), 0.0) + 4e-3 * max(abs(x), abs(y))
                if abs(x - y) > room and not any(abs(x * k - y) <= max(_slack(b), 4e-3 * abs(y)) for k in (100, 0.01, 1000, 0.001)):
                    out.append(f"{a.strip()[:90]} = {b.strip()[:60]}: works out to {x:.6g}")
    return out
