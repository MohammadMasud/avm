"""AVM assembler: JVM assembly text (a Jasmin-style dialect) -> .class bytes.

Pure Python, standard library only. No javac, no ASM library, no Java source.

Design notes
------------
* Emits class-file version 49.0 (Java 5). Version 49 is the newest format
  that does not require a StackMapTable attribute; the JVM verifies it with
  the type-inferencing verifier. Every modern JVM (8, 11, 17, 21, 25) still
  loads and verifies 49.0 classes. This keeps the assembler small and lets the
  agent write raw bytecode without computing stack-map frames.
* max_stack is computed by data-flow analysis; max_locals is computed from
  the method descriptor and the locals the code touches. `.limit` directives
  are accepted and honoured when they are larger.
* A public no-arg constructor is added to any class that declares no <init>.
* Several classes may be written in one listing; each `.class`/`.interface`
  directive starts a new class.

See docs/AVM-ASM.md for the full dialect reference.
"""

import re
import struct

CLASS_VERSION = (49, 0)  # (major, minor)


class AsmError(Exception):
    def __init__(self, message, line=None, text=None):
        self.message = message
        self.line = line
        self.text = text
        where = ""
        if line is not None:
            where = "line %d: " % line
            if text is not None:
                where = "line %d (%s): " % (line, text.strip())
        Exception.__init__(self, where + message)


# --------------------------------------------------------------------------
# Opcode table: name -> (opcode, operand_kind, pops, pushes)
# pops/pushes are in JVM stack slots (long/double = 2). None = computed.
# --------------------------------------------------------------------------
OPS = {}


def _op(name, code, kind="none", pops=0, pushes=0):
    OPS[name] = (code, kind, pops, pushes)


_op("nop", 0)
_op("aconst_null", 1, pushes=1)
for _i, _n in enumerate(["iconst_m1", "iconst_0", "iconst_1", "iconst_2",
                         "iconst_3", "iconst_4", "iconst_5"]):
    _op(_n, 2 + _i, pushes=1)
_op("lconst_0", 9, pushes=2)
_op("lconst_1", 10, pushes=2)
_op("fconst_0", 11, pushes=1)
_op("fconst_1", 12, pushes=1)
_op("fconst_2", 13, pushes=1)
_op("dconst_0", 14, pushes=2)
_op("dconst_1", 15, pushes=2)
_op("bipush", 16, "byte", 0, 1)
_op("sipush", 17, "short", 0, 1)
_op("ldc", 18, "ldc")
_op("ldc_w", 19, "ldc")
_op("ldc2_w", 20, "ldc2")

_WIDTH = {"i": 1, "l": 2, "f": 1, "d": 2, "a": 1}
for _p, _base, _sbase in [("i", 21, 26), ("l", 22, 30), ("f", 23, 34),
                          ("d", 24, 38), ("a", 25, 42)]:
    _op(_p + "load", _base, "local", 0, _WIDTH[_p])
    for _k in range(4):
        _op("%sload_%d" % (_p, _k), _sbase + _k, "none", 0, _WIDTH[_p])
for _p, _base, _sbase in [("i", 54, 59), ("l", 55, 63), ("f", 56, 67),
                          ("d", 57, 71), ("a", 58, 75)]:
    _op(_p + "store", _base, "local", _WIDTH[_p], 0)
    for _k in range(4):
        _op("%sstore_%d" % (_p, _k), _sbase + _k, "none", _WIDTH[_p], 0)

for _n, _c, _push in [("iaload", 46, 1), ("laload", 47, 2), ("faload", 48, 1),
                      ("daload", 49, 2), ("aaload", 50, 1), ("baload", 51, 1),
                      ("caload", 52, 1), ("saload", 53, 1)]:
    _op(_n, _c, pops=2, pushes=_push)
for _n, _c, _pop in [("iastore", 79, 3), ("lastore", 80, 4), ("fastore", 81, 3),
                     ("dastore", 82, 4), ("aastore", 83, 3), ("bastore", 84, 3),
                     ("castore", 85, 3), ("sastore", 86, 3)]:
    _op(_n, _c, pops=_pop)

_op("pop", 87, pops=1)
_op("pop2", 88, pops=2)
_op("dup", 89, pops=1, pushes=2)
_op("dup_x1", 90, pops=2, pushes=3)
_op("dup_x2", 91, pops=3, pushes=4)
_op("dup2", 92, pops=2, pushes=4)
_op("dup2_x1", 93, pops=3, pushes=5)
_op("dup2_x2", 94, pops=4, pushes=6)
_op("swap", 95, pops=2, pushes=2)

_code = 96
for _arith in ["add", "sub", "mul", "div", "rem"]:
    for _p in "ilfd":
        _w = _WIDTH[_p]
        _op(_p + _arith, _code, pops=2 * _w, pushes=_w)
        _code += 1
for _p, _c in [("i", 116), ("l", 117), ("f", 118), ("d", 119)]:
    _op(_p + "neg", _c, pops=_WIDTH[_p], pushes=_WIDTH[_p])
_op("ishl", 120, pops=2, pushes=1)
_op("lshl", 121, pops=3, pushes=2)
_op("ishr", 122, pops=2, pushes=1)
_op("lshr", 123, pops=3, pushes=2)
_op("iushr", 124, pops=2, pushes=1)
_op("lushr", 125, pops=3, pushes=2)
_op("iand", 126, pops=2, pushes=1)
_op("land", 127, pops=4, pushes=2)
_op("ior", 128, pops=2, pushes=1)
_op("lor", 129, pops=4, pushes=2)
_op("ixor", 130, pops=2, pushes=1)
_op("lxor", 131, pops=4, pushes=2)
_op("iinc", 132, "iinc")
for _n, _c, _a, _b in [("i2l", 133, 1, 2), ("i2f", 134, 1, 1), ("i2d", 135, 1, 2),
                       ("l2i", 136, 2, 1), ("l2f", 137, 2, 1), ("l2d", 138, 2, 2),
                       ("f2i", 139, 1, 1), ("f2l", 140, 1, 2), ("f2d", 141, 1, 2),
                       ("d2i", 142, 2, 1), ("d2l", 143, 2, 2), ("d2f", 144, 2, 1),
                       ("i2b", 145, 1, 1), ("i2c", 146, 1, 1), ("i2s", 147, 1, 1)]:
    _op(_n, _c, pops=_a, pushes=_b)
_op("lcmp", 148, pops=4, pushes=1)
_op("fcmpl", 149, pops=2, pushes=1)
_op("fcmpg", 150, pops=2, pushes=1)
_op("dcmpl", 151, pops=4, pushes=1)
_op("dcmpg", 152, pops=4, pushes=1)
for _i, _n in enumerate(["ifeq", "ifne", "iflt", "ifge", "ifgt", "ifle"]):
    _op(_n, 153 + _i, "branch", 1, 0)
for _i, _n in enumerate(["if_icmpeq", "if_icmpne", "if_icmplt", "if_icmpge",
                         "if_icmpgt", "if_icmple", "if_acmpeq", "if_acmpne"]):
    _op(_n, 159 + _i, "branch", 2, 0)
_op("goto", 167, "branch")
_op("tableswitch", 170, "tableswitch", 1, 0)
_op("lookupswitch", 171, "lookupswitch", 1, 0)
_op("ireturn", 172, pops=1)
_op("lreturn", 173, pops=2)
_op("freturn", 174, pops=1)
_op("dreturn", 175, pops=2)
_op("areturn", 176, pops=1)
_op("return", 177)
for _n, _c in [("getstatic", 178), ("putstatic", 179), ("getfield", 180), ("putfield", 181)]:
    _op(_n, _c, "field")
for _n, _c in [("invokevirtual", 182), ("invokespecial", 183),
               ("invokestatic", 184), ("invokeinterface", 185)]:
    _op(_n, _c, "method")
_op("new", 187, "class", 0, 1)
_op("newarray", 188, "atype", 1, 1)
_op("anewarray", 189, "class", 1, 1)
_op("arraylength", 190, pops=1, pushes=1)
_op("athrow", 191, pops=1)
_op("checkcast", 192, "class", 1, 1)
_op("instanceof", 193, "class", 1, 1)
_op("monitorenter", 194, pops=1)
_op("monitorexit", 195, pops=1)
_op("multianewarray", 197, "multianewarray")
_op("ifnull", 198, "branch", 1, 0)
_op("ifnonnull", 199, "branch", 1, 0)
_op("goto_w", 200, "branch_w")

TERMINAL = {"goto", "goto_w", "tableswitch", "lookupswitch", "ireturn", "lreturn",
            "freturn", "dreturn", "areturn", "return", "athrow"}

UNSUPPORTED = {
    "invokedynamic": "invokedynamic is not available in class-file version 49; "
                     "build strings with java/lang/StringBuilder and write "
                     "callbacks as small classes implementing an interface",
    "jsr": "jsr/ret are not supported; duplicate the finally code instead",
    "jsr_w": "jsr/ret are not supported; duplicate the finally code instead",
    "ret": "jsr/ret are not supported; duplicate the finally code instead",
    "wide": "do not write `wide`; the assembler widens instructions automatically",
}

ATYPES = {"boolean": 4, "char": 5, "float": 6, "double": 7,
          "byte": 8, "short": 9, "int": 10, "long": 11}

ACCESS = {"public": 0x0001, "private": 0x0002, "protected": 0x0004,
          "static": 0x0008, "final": 0x0010, "synchronized": 0x0020,
          "super": 0x0020, "volatile": 0x0040, "bridge": 0x0040,
          "transient": 0x0080, "varargs": 0x0080, "native": 0x0100,
          "interface": 0x0200, "abstract": 0x0400, "strict": 0x0800,
          "strictfp": 0x0800, "synthetic": 0x1000, "annotation": 0x2000,
          "enum": 0x4000}


# --------------------------------------------------------------------------
# Descriptors
# --------------------------------------------------------------------------
def _field_type_end(desc, i):
    """Return index just past the field type starting at desc[i]."""
    while i < len(desc) and desc[i] == "[":
        i += 1
    if i >= len(desc):
        raise ValueError("truncated descriptor %r" % desc)
    c = desc[i]
    if c in "BCDFIJSZ":
        return i + 1
    if c == "L":
        j = desc.find(";", i)
        if j < 0:
            raise ValueError("missing ';' in descriptor %r" % desc)
        return j + 1
    raise ValueError("bad type %r in descriptor %r" % (c, desc))


def type_slots(t):
    if t == "V":
        return 0
    return 2 if t in ("J", "D") else 1


def parse_method_desc(desc):
    """'(ILjava/lang/String;)V' -> (['I','Ljava/lang/String;'], 'V')."""
    if not desc.startswith("("):
        raise ValueError("method descriptor must start with '(' : %r" % desc)
    close = desc.find(")")
    if close < 0:
        raise ValueError("method descriptor missing ')' : %r" % desc)
    args = []
    i = 1
    while i < close:
        j = _field_type_end(desc, i)
        args.append(desc[i:j])
        i = j
    ret = desc[close + 1:]
    if ret != "V":
        if _field_type_end(ret, 0) != len(ret):
            raise ValueError("bad return type in %r" % desc)
    return args, ret


def check_field_desc(desc):
    if _field_type_end(desc, 0) != len(desc):
        raise ValueError("bad field descriptor %r" % desc)


# --------------------------------------------------------------------------
# Constant pool
# --------------------------------------------------------------------------
def mutf8(s):
    out = bytearray()
    for ch in s:
        c = ord(ch)
        if c > 0xFFFF:  # encode as surrogate pair, each in 3 bytes
            c -= 0x10000
            for u in (0xD800 + (c >> 10), 0xDC00 + (c & 0x3FF)):
                out += bytes([0xE0 | (u >> 12), 0x80 | ((u >> 6) & 0x3F), 0x80 | (u & 0x3F)])
        elif c != 0 and c < 0x80:
            out.append(c)
        elif c < 0x800:
            out += bytes([0xC0 | (c >> 6), 0x80 | (c & 0x3F)])
        else:
            out += bytes([0xE0 | (c >> 12), 0x80 | ((c >> 6) & 0x3F), 0x80 | (c & 0x3F)])
    return bytes(out)


class ConstantPool(object):
    def __init__(self):
        self.entries = [None]  # index 0 unused
        self.index = {}

    def _add(self, key, data, wide=False):
        if key in self.index:
            return self.index[key]
        idx = len(self.entries)
        if idx + (1 if wide else 0) > 0xFFFF:
            raise AsmError("constant pool overflow")
        self.entries.append(data)
        if wide:
            self.entries.append(None)
        self.index[key] = idx
        return idx

    def utf8(self, s):
        b = mutf8(s)
        if len(b) > 0xFFFF:
            raise AsmError("string constant too long")
        return self._add(("utf8", s), b"\x01" + struct.pack(">H", len(b)) + b)

    def int_(self, v):
        return self._add(("int", v), b"\x03" + struct.pack(">i", v))

    def float_(self, v):
        raw = struct.pack(">f", v)
        return self._add(("float", raw), b"\x04" + raw)

    def long_(self, v):
        return self._add(("long", v), b"\x05" + struct.pack(">q", v), wide=True)

    def double_(self, v):
        raw = struct.pack(">d", v)
        return self._add(("double", raw), b"\x06" + raw, wide=True)

    def class_(self, name):
        return self._add(("class", name), b"\x07" + struct.pack(">H", self.utf8(name)))

    def string(self, s):
        return self._add(("string", s), b"\x08" + struct.pack(">H", self.utf8(s)))

    def name_type(self, name, desc):
        return self._add(("nt", name, desc), b"\x0c" + struct.pack(
            ">HH", self.utf8(name), self.utf8(desc)))

    def ref(self, tag, owner, name, desc):
        kind = {9: "field", 10: "method", 11: "imethod"}[tag]
        return self._add((kind, owner, name, desc), bytes([tag]) + struct.pack(
            ">HH", self.class_(owner), self.name_type(name, desc)))

    def to_bytes(self):
        out = bytearray(struct.pack(">H", len(self.entries)))
        for e in self.entries[1:]:
            if e is not None:
                out += e
        return bytes(out)


# --------------------------------------------------------------------------
# Lexing
# --------------------------------------------------------------------------
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f",
            '"': '"', "'": "'", "\\": "\\", "0": "\0"}


class Str(str):
    """A token that was a quoted string literal."""


def tokenize(line, lineno):
    """Split a source line into tokens; strip comments.

    Comments start with ';' or '//' or '#' when at the start of a token
    (so descriptors like Ljava/lang/String; are safe).
    """
    toks = []
    i, n = 0, len(line)
    while i < n:
        c = line[i]
        if c.isspace():
            i += 1
            continue
        if c == ";" or c == "#" or line.startswith("//", i):
            break
        if c == '"':
            i += 1
            buf = []
            while True:
                if i >= n:
                    raise AsmError("unterminated string literal", lineno, line)
                c = line[i]
                if c == '"':
                    i += 1
                    break
                if c == "\\":
                    if i + 1 >= n:
                        raise AsmError("bad escape at end of line", lineno, line)
                    e = line[i + 1]
                    if e == "u":
                        hexs = line[i + 2:i + 6]
                        if not re.match(r"^[0-9a-fA-F]{4}$", hexs):
                            raise AsmError("bad \\u escape", lineno, line)
                        buf.append(chr(int(hexs, 16)))
                        i += 6
                        continue
                    if e not in _ESCAPES:
                        raise AsmError("unknown escape \\%s" % e, lineno, line)
                    buf.append(_ESCAPES[e])
                    i += 2
                    continue
                buf.append(c)
                i += 1
            toks.append(Str("".join(buf)))
            continue
        j = i
        while j < n and not line[j].isspace():
            j += 1
        toks.append(line[i:j])
        i = j
    return toks


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------
class Insn(object):
    __slots__ = ("op", "args", "line", "text", "pc", "size", "cp", "wide")

    def __init__(self, op, args, line, text):
        self.op = op
        self.args = args
        self.line = line
        self.text = text
        self.pc = 0
        self.size = 0
        self.cp = None
        self.wide = False


class Method(object):
    def __init__(self, access, name, desc, line):
        self.access = access
        self.name = name
        self.desc = desc
        self.line = line
        self.items = []  # Insn or ("label", name, line)
        self.catches = []  # (type, from, to, using, line)
        self.limit_stack = 0
        self.limit_locals = 0
        self.throws = []


class Field(object):
    def __init__(self, access, name, desc, value, line):
        self.access = access
        self.name = name
        self.desc = desc
        self.value = value
        self.line = line


class ClassDef(object):
    def __init__(self, access, name, is_interface, line):
        self.access = access
        self.name = name
        self.is_interface = is_interface
        self.super_name = "java/lang/Object"
        self.interfaces = []
        self.fields = []
        self.methods = []
        self.line = line
        self.source = None


def internal(name):
    return name.replace(".", "/")


def _flags(tokens, lineno, text):
    acc = 0
    for t in tokens:
        if t not in ACCESS:
            raise AsmError("unknown access flag %r" % t, lineno, text)
        acc |= ACCESS[t]
    return acc


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------
_LABEL_RE = re.compile(r"^([A-Za-z_$][\w$]*):$")
_LABEL_PREFIX_RE = re.compile(r"^([A-Za-z_$][\w$]*):(.*)$")


def parse(source):
    classes = []
    cls = None
    meth = None
    lines = source.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        lineno = i + 1
        i += 1
        toks = tokenize(raw, lineno)
        if not toks:
            continue

        # Labels: "L1:" alone, or "L1: insn ..." on the same line.
        while toks and not isinstance(toks[0], Str):
            m = _LABEL_RE.match(toks[0])
            if m and toks[0] != "default:":
                if meth is None:
                    raise AsmError("label outside a method", lineno, raw)
                meth.items.append(("label", m.group(1), lineno))
                toks = toks[1:]
                continue
            m = _LABEL_PREFIX_RE.match(toks[0])
            if m and m.group(2) and not m.group(2).startswith(":") and toks[0][0] != ".":
                # "L1:iload_0" written without a space
                if meth is None:
                    raise AsmError("label outside a method", lineno, raw)
                meth.items.append(("label", m.group(1), lineno))
                toks = [m.group(2)] + toks[1:]
                continue
            break
        if not toks:
            continue

        head = toks[0]
        if head.startswith("."):
            d = head.lower()
            if d in (".class", ".interface"):
                if meth is not None:
                    raise AsmError("missing .end method before %s" % d, lineno, raw)
                if len(toks) < 2:
                    raise AsmError("%s needs a name" % d, lineno, raw)
                acc = _flags(toks[1:-1], lineno, raw)
                name = internal(toks[-1])
                is_itf = d == ".interface" or bool(acc & ACCESS["interface"])
                if is_itf:
                    acc |= ACCESS["interface"] | ACCESS["abstract"]
                    acc &= ~ACCESS["super"]
                else:
                    acc |= ACCESS["super"]
                cls = ClassDef(acc, name, is_itf, lineno)
                classes.append(cls)
            elif d == ".end":
                what = toks[1] if len(toks) > 1 else ""
                if what == "method":
                    if meth is None:
                        raise AsmError(".end method without .method", lineno, raw)
                    meth = None
                elif what in ("class", "interface"):
                    if meth is not None:
                        raise AsmError("missing .end method", lineno, raw)
                    cls = None
                else:
                    raise AsmError("unknown .end %r" % what, lineno, raw)
            elif d == ".source":
                if cls is not None and len(toks) > 1:
                    cls.source = str(toks[1])
            elif d in (".bytecode", ".version", ".line", ".var", ".signature",
                       ".deprecated", ".annotation", ".enclosing", ".inner"):
                pass  # accepted for Jasmin compatibility, ignored
            else:
                if cls is None:
                    raise AsmError("%s before .class" % d, lineno, raw)
                if d == ".super":
                    cls.super_name = internal(toks[1])
                elif d == ".implements":
                    cls.interfaces.append(internal(toks[1]))
                elif d == ".field":
                    if meth is not None:
                        raise AsmError(".field inside a method", lineno, raw)
                    value = None
                    if "=" in toks:
                        k = toks.index("=")
                        value = toks[k + 1] if k + 1 < len(toks) else None
                        toks = toks[:k]
                    if len(toks) < 3:
                        raise AsmError(".field needs: access name descriptor", lineno, raw)
                    desc = toks[-1].replace(".", "/")
                    try:
                        check_field_desc(desc)
                    except ValueError as e:
                        raise AsmError(str(e), lineno, raw)
                    cls.fields.append(Field(_flags(toks[1:-2], lineno, raw),
                                            toks[-2], desc, value, lineno))
                elif d == ".method":
                    if meth is not None:
                        raise AsmError("nested .method (missing .end method?)", lineno, raw)
                    if len(toks) < 2:
                        raise AsmError(".method needs name and descriptor", lineno, raw)
                    sig = toks[-1]
                    p = sig.find("(")
                    if p <= 0:
                        raise AsmError("method must be written name(args)ret, e.g. "
                                       "main([Ljava/lang/String;)V", lineno, raw)
                    name, desc = sig[:p], sig[p:].replace(".", "/")
                    try:
                        parse_method_desc(desc)
                    except ValueError as e:
                        raise AsmError(str(e), lineno, raw)
                    meth = Method(_flags(toks[1:-1], lineno, raw), name, desc, lineno)
                    if cls.is_interface and name != "<clinit>":
                        meth.access |= ACCESS["public"]
                        if not meth.access & ACCESS["static"]:
                            meth.access |= ACCESS["abstract"]
                    cls.methods.append(meth)
                elif d == ".limit":
                    if meth is None:
                        raise AsmError(".limit outside a method", lineno, raw)
                    try:
                        v = int(toks[2])
                    except (IndexError, ValueError):
                        raise AsmError(".limit stack|locals <n>", lineno, raw)
                    if toks[1] == "stack":
                        meth.limit_stack = v
                    elif toks[1] == "locals":
                        meth.limit_locals = v
                    else:
                        raise AsmError(".limit stack|locals <n>", lineno, raw)
                elif d == ".catch":
                    # .catch <Type|all> from L1 to L2 using L3
                    if meth is None:
                        raise AsmError(".catch outside a method", lineno, raw)
                    if len(toks) != 8 or toks[2] != "from" or toks[4] != "to" or toks[6] != "using":
                        raise AsmError(".catch <Type|all> from <L1> to <L2> using <L3>",
                                       lineno, raw)
                    meth.catches.append((toks[1], toks[3], toks[5], toks[7], lineno))
                elif d == ".throws":
                    if meth is None:
                        raise AsmError(".throws outside a method", lineno, raw)
                    meth.throws.append(internal(toks[1]))
                else:
                    raise AsmError("unknown directive %s" % head, lineno, raw)
            continue

        # Instruction
        if meth is None:
            raise AsmError("instruction outside a method: %r" % head, lineno, raw)
        op = head.lower()
        if op in UNSUPPORTED:
            raise AsmError(UNSUPPORTED[op], lineno, raw)
        if op not in OPS:
            raise AsmError("unknown instruction %r" % head, lineno, raw)
        args = toks[1:]
        kind = OPS[op][1]
        if kind == "tableswitch":
            # tableswitch <low> [<high>] / label lines / default : L
            targets, default, i = _read_switch_body(lines, i, False)
            try:
                low = int(args[0], 0)
            except (IndexError, ValueError):
                raise AsmError("tableswitch <low> [<high>]", lineno, raw)
            if not targets:
                raise AsmError("tableswitch has no case labels", lineno, raw)
            high = low + len(targets) - 1
            if len(args) > 1 and int(args[1], 0) != high:
                raise AsmError("tableswitch %s %s needs %d labels, found %d" % (
                    args[0], args[1], int(args[1], 0) - low + 1, len(targets)), lineno, raw)
            args = (low, high, targets, default)
        elif kind == "lookupswitch":
            pairs, default, i = _read_switch_body(lines, i, True)
            args = (pairs, default)
        meth.items.append(Insn(op, args, lineno, raw))
    if meth is not None:
        raise AsmError("missing .end method for %s" % meth.name, meth.line)
    if not classes:
        raise AsmError("no .class directive found")
    return classes


def _read_switch_body(lines, i, keyed):
    entries = []
    default = None
    while i < len(lines):
        raw = lines[i]
        lineno = i + 1
        toks = tokenize(raw, lineno)
        if not toks:
            i += 1
            continue
        joined = " ".join(toks).replace(":", " : ")
        parts = joined.split()
        if parts[0] == "default":
            if len(parts) != 3 or parts[1] != ":":
                raise AsmError("expected 'default : <label>'", lineno, raw)
            default = (parts[2], lineno)
            i += 1
            break
        if keyed:
            if len(parts) != 3 or parts[1] != ":":
                raise AsmError("expected '<int> : <label>' in lookupswitch", lineno, raw)
            try:
                key = int(parts[0], 0)
            except ValueError:
                raise AsmError("bad lookupswitch key %r" % parts[0], lineno, raw)
            entries.append((key, parts[2], lineno))
        else:
            if len(parts) != 1:
                raise AsmError("expected one label per line in tableswitch", lineno, raw)
            entries.append((parts[0], lineno))
        i += 1
    if default is None:
        raise AsmError("switch is missing 'default : <label>'", i)
    return entries, default, i


# --------------------------------------------------------------------------
# Constants for ldc
# --------------------------------------------------------------------------
_INT_RE = re.compile(r"^[+-]?(0[xX][0-9a-fA-F]+|\d+)$")


def _parse_int(tok):
    t = tok.replace("_", "")
    if not _INT_RE.match(t):
        raise ValueError(tok)
    return int(t, 0)


def _parse_number(tok):
    """Return ('int'|'long'|'float'|'double', value)."""
    t = tok.replace("_", "")
    low = t.lower()
    if low.endswith("l") and _INT_RE.match(t[:-1]):
        return "long", int(t[:-1], 0)
    if _INT_RE.match(t):
        return "int", int(t, 0)
    special = {"nan": float("nan"), "infinity": float("inf"), "+infinity": float("inf"),
               "-infinity": float("-inf")}
    body, kind = t, None
    if low[-1:] in ("f", "d") and not low.endswith("infinity"):
        kind = "float" if low[-1] == "f" else "double"
        body = t[:-1]
    if body.lower() in special:
        return kind or "float", special[body.lower()]
    return kind or "float", float(body)


def _ldc_const(cp, insn):
    if len(insn.args) == 2 and insn.args[0] == "class":
        return "single", cp.class_(internal(insn.args[1]))
    if len(insn.args) != 1:
        raise AsmError("%s takes one constant" % insn.op, insn.line, insn.text)
    tok = insn.args[0]
    if isinstance(tok, Str):
        if insn.op == "ldc2_w":
            raise AsmError("ldc2_w cannot load a string", insn.line, insn.text)
        return "single", cp.string(tok)
    try:
        kind, val = _parse_number(tok)
    except ValueError:
        raise AsmError("cannot parse constant %r (strings need double quotes)" % tok,
                       insn.line, insn.text)
    if insn.op == "ldc2_w":
        if kind == "int":
            kind = "long"
        elif kind == "float":
            kind = "double"
    if kind == "int":
        if not -2 ** 31 <= val < 2 ** 31:
            raise AsmError("int constant out of range (use ldc2_w for long)", insn.line, insn.text)
        return "single", cp.int_(val)
    if kind == "float":
        return "single", cp.float_(val)
    if kind == "long":
        if not -2 ** 63 <= val < 2 ** 63:
            raise AsmError("long constant out of range", insn.line, insn.text)
        return "double", cp.long_(val)
    return "double", cp.double_(val)


# --------------------------------------------------------------------------
# Assembling a method
# --------------------------------------------------------------------------
def _split_member(ref, insn):
    ref = ref.replace(".", "/")
    k = ref.rfind("/")
    if k <= 0:
        raise AsmError("expected owner/name, got %r" % ref, insn.line, insn.text)
    return ref[:k], ref[k + 1:]


def _prepare(cp, cls, meth):
    """Resolve operands, compute sizes and pcs, return label map."""
    labels = {}
    pc = 0
    for it in meth.items:
        if isinstance(it, tuple):
            if it[1] in labels:
                raise AsmError("duplicate label %r" % it[1], it[2])
            labels[it[1]] = pc
            continue
        insn = it
        code, kind, _, _ = OPS[insn.op]
        insn.pc = pc
        a = insn.args
        try:
            if kind == "none":
                if a:
                    raise AsmError("%s takes no operand" % insn.op, insn.line, insn.text)
                size = 1
            elif kind == "local":
                idx = _parse_int(a[0])
                if not 0 <= idx <= 0xFFFF:
                    raise AsmError("bad local index", insn.line, insn.text)
                insn.cp = idx
                insn.wide = idx > 255
                size = 4 if insn.wide else 2
            elif kind == "byte":
                v = _parse_int(a[0])
                if not -128 <= v <= 127:
                    raise AsmError("bipush operand must be -128..127 (use sipush/ldc)",
                                   insn.line, insn.text)
                insn.cp = v
                size = 2
            elif kind == "short":
                v = _parse_int(a[0])
                if not -32768 <= v <= 32767:
                    raise AsmError("sipush operand must be -32768..32767 (use ldc)",
                                   insn.line, insn.text)
                insn.cp = v
                size = 3
            elif kind in ("ldc", "ldc2"):
                width, idx = _ldc_const(cp, insn)
                if width == "double":
                    insn.op = "ldc2_w"
                    size = 3
                elif insn.op == "ldc2_w":
                    raise AsmError("ldc2_w needs a long or double", insn.line, insn.text)
                elif idx > 255:
                    insn.op = "ldc_w"
                    size = 3
                else:
                    insn.op = "ldc"
                    size = 2
                insn.cp = (idx, width)
            elif kind in ("branch", "branch_w"):
                if len(a) != 1:
                    raise AsmError("%s needs one label" % insn.op, insn.line, insn.text)
                size = 5 if kind == "branch_w" else 3
            elif kind == "iinc":
                idx, inc = _parse_int(a[0]), _parse_int(a[1])
                insn.cp = (idx, inc)
                insn.wide = idx > 255 or not -128 <= inc <= 127
                if not -32768 <= inc <= 32767:
                    raise AsmError("iinc increment out of range", insn.line, insn.text)
                size = 6 if insn.wide else 3
            elif kind == "class":
                name = a[0]
                name = name if name.startswith("[") else internal(name)
                insn.cp = cp.class_(name.replace(".", "/"))
                size = 3
            elif kind == "atype":
                if a[0] not in ATYPES:
                    raise AsmError("newarray type must be one of %s" % ", ".join(sorted(ATYPES)),
                                   insn.line, insn.text)
                insn.cp = ATYPES[a[0]]
                size = 2
            elif kind == "multianewarray":
                insn.cp = (cp.class_(a[0].replace(".", "/")), _parse_int(a[1]))
                size = 4
            elif kind == "field":
                if len(a) == 2:
                    owner, name = _split_member(a[0], insn)
                    desc = a[1]
                elif len(a) == 3:
                    owner, name, desc = internal(a[0]), a[1], a[2]
                else:
                    raise AsmError("%s owner/name descriptor" % insn.op, insn.line, insn.text)
                desc = desc.replace(".", "/")
                try:
                    check_field_desc(desc)
                except ValueError as e:
                    raise AsmError(str(e), insn.line, insn.text)
                insn.cp = (cp.ref(9, owner, name, desc), desc)
                size = 3
            elif kind == "method":
                if not a:
                    raise AsmError("%s needs owner/name(desc)ret" % insn.op, insn.line, insn.text)
                spec = a[0]
                if "(" not in spec and len(a) >= 2 and str(a[1]).startswith("("):
                    spec = spec + a[1]  # "owner/name (desc)ret"
                    a = [spec] + list(a[2:])
                p = spec.find("(")
                if p < 0:
                    raise AsmError("method reference must look like "
                                   "java/io/PrintStream/println(Ljava/lang/String;)V",
                                   insn.line, insn.text)
                owner, name = _split_member(spec[:p], insn)
                desc = spec[p:].replace(".", "/")
                try:
                    args, ret = parse_method_desc(desc)
                except ValueError as e:
                    raise AsmError(str(e), insn.line, insn.text)
                tag = 11 if insn.op == "invokeinterface" else 10
                count = 1 + sum(type_slots(t) for t in args)
                insn.cp = (cp.ref(tag, owner, name, desc), args, ret, count)
                size = 5 if insn.op == "invokeinterface" else 3
            elif kind == "tableswitch":
                pad = (4 - (pc + 1) % 4) % 4
                size = 1 + pad + 12 + 4 * len(a[2])
            elif kind == "lookupswitch":
                pad = (4 - (pc + 1) % 4) % 4
                size = 1 + pad + 8 + 8 * len(a[0])
            else:  # pragma: no cover
                raise AsmError("internal: unknown kind %s" % kind)
        except (IndexError, ValueError) as e:
            raise AsmError("bad operand for %s (%s)" % (insn.op, e), insn.line, insn.text)
        insn.size = size
        pc += size
    if pc > 65535:
        raise AsmError("method %s is too large (%d bytes)" % (meth.name, pc), meth.line)
    return labels, pc


def _label(labels, name, insn_or_line, text=None):
    if name not in labels:
        if isinstance(insn_or_line, Insn):
            raise AsmError("undefined label %r" % name, insn_or_line.line, insn_or_line.text)
        raise AsmError("undefined label %r" % name, insn_or_line, text)
    return labels[name]


def _encode(meth, labels, length):
    code = bytearray()
    for it in meth.items:
        if isinstance(it, tuple):
            continue
        insn = it
        opcode, kind, _, _ = OPS[insn.op]
        start = len(code)
        assert start == insn.pc
        if kind == "local":
            if insn.wide:
                code += bytes([196, opcode]) + struct.pack(">H", insn.cp)
            else:
                code += bytes([opcode, insn.cp])
        elif kind == "byte":
            code += bytes([opcode]) + struct.pack(">b", insn.cp)
        elif kind == "short":
            code += bytes([opcode]) + struct.pack(">h", insn.cp)
        elif kind in ("ldc", "ldc2"):
            idx = insn.cp[0]
            if insn.op == "ldc":
                code += bytes([18, idx])
            elif insn.op == "ldc_w":
                code += bytes([19]) + struct.pack(">H", idx)
            else:
                code += bytes([20]) + struct.pack(">H", idx)
        elif kind == "branch":
            off = _label(labels, insn.args[0], insn) - insn.pc
            if not -32768 <= off <= 32767:
                raise AsmError("branch too far; use goto_w", insn.line, insn.text)
            code += bytes([opcode]) + struct.pack(">h", off)
        elif kind == "branch_w":
            off = _label(labels, insn.args[0], insn) - insn.pc
            code += bytes([opcode]) + struct.pack(">i", off)
        elif kind == "iinc":
            idx, inc = insn.cp
            if insn.wide:
                code += bytes([196, 132]) + struct.pack(">Hh", idx, inc)
            else:
                code += bytes([132, idx]) + struct.pack(">b", inc)
        elif kind == "class":
            code += bytes([opcode]) + struct.pack(">H", insn.cp)
        elif kind == "atype":
            code += bytes([opcode, insn.cp])
        elif kind == "multianewarray":
            code += bytes([opcode]) + struct.pack(">HB", insn.cp[0], insn.cp[1])
        elif kind == "field":
            code += bytes([opcode]) + struct.pack(">H", insn.cp[0])
        elif kind == "method":
            code += bytes([opcode]) + struct.pack(">H", insn.cp[0])
            if insn.op == "invokeinterface":
                code += bytes([insn.cp[3], 0])
        elif kind == "tableswitch":
            low, high, targets, default = insn.args
            code.append(opcode)
            while len(code) % 4:
                code.append(0)
            code += struct.pack(">iii", _label(labels, default[0], default[1]) - insn.pc, low, high)
            for name, ln in targets:
                code += struct.pack(">i", _label(labels, name, ln) - insn.pc)
        elif kind == "lookupswitch":
            pairs, default = insn.args
            code.append(opcode)
            while len(code) % 4:
                code.append(0)
            pairs = sorted(pairs, key=lambda p: p[0])
            keys = [p[0] for p in pairs]
            if len(set(keys)) != len(keys):
                raise AsmError("duplicate lookupswitch key", insn.line, insn.text)
            code += struct.pack(">ii", _label(labels, default[0], default[1]) - insn.pc, len(pairs))
            for key, name, ln in pairs:
                code += struct.pack(">ii", key, _label(labels, name, ln) - insn.pc)
        else:
            code.append(opcode)
        if len(code) - start != insn.size:  # pragma: no cover
            raise AsmError("internal size mismatch for %s" % insn.op, insn.line, insn.text)
    assert len(code) == length
    return bytes(code)


def _effect(insn):
    _, kind, pops, pushes = OPS[insn.op]
    if kind in ("ldc", "ldc2"):
        return 0, (2 if insn.cp[1] == "double" else 1)
    if kind == "field":
        w = type_slots(insn.cp[1][0])
        return {"getstatic": (0, w), "putstatic": (w, 0),
                "getfield": (1, w), "putfield": (1 + w, 0)}[insn.op]
    if kind == "method":
        _, args, ret, count = insn.cp
        argslots = count - 1
        recv = 0 if insn.op == "invokestatic" else 1
        return argslots + recv, type_slots(ret[0] if ret != "V" else "V")
    if kind == "multianewarray":
        return insn.cp[1], 1
    return pops, pushes


def _max_stack(meth, labels):
    """Data-flow analysis of operand stack depth (in slots)."""
    insns = [it for it in meth.items if not isinstance(it, tuple)]
    if not insns:
        return 0
    by_pc = {ins.pc: k for k, ins in enumerate(insns)}
    end_pc = insns[-1].pc + insns[-1].size

    def index_of(pc):
        # a label at the end of the method points past the last insn
        return by_pc.get(pc)

    depth = [None] * len(insns)
    work = [(0, 0)]
    for ctype, l1, l2, l3, ln in meth.catches:
        k = index_of(_label(labels, l3, ln))
        if k is None:
            raise AsmError("catch handler label %r is not on an instruction" % l3, ln)
        work.append((k, 1))
    best = 0
    while work:
        k, d = work.pop()
        while True:
            if k is None or k >= len(insns):
                if k is not None and k >= len(insns):
                    raise AsmError("execution falls off the end of method %s (missing return?)"
                                   % meth.name, insns[-1].line, insns[-1].text)
                break
            if depth[k] is not None:
                if depth[k] != d:
                    ins = insns[k]
                    raise AsmError("inconsistent stack depth at this instruction "
                                   "(%d vs %d) - paths that merge here leave different "
                                   "numbers of values on the stack" % (depth[k], d),
                                   ins.line, ins.text)
                break
            depth[k] = d
            ins = insns[k]
            pops, pushes = _effect(ins)
            if d < pops:
                raise AsmError("stack underflow: %s needs %d stack slot(s) but only %d "
                               "available" % (ins.op, pops, d), ins.line, ins.text)
            d = d - pops + pushes
            best = max(best, d)
            kind = OPS[ins.op][1]
            if kind in ("branch", "branch_w"):
                t = index_of(_label(labels, ins.args[0], ins))
                if t is None:
                    raise AsmError("branch target %r is not an instruction" % ins.args[0],
                                   ins.line, ins.text)
                work.append((t, d))
            elif kind == "tableswitch":
                for name, ln in list(ins.args[2]) + [ins.args[3]]:
                    work.append((index_of(_label(labels, name, ln)), d))
            elif kind == "lookupswitch":
                for p in ins.args[0]:
                    work.append((index_of(_label(labels, p[1], p[2])), d))
                work.append((index_of(_label(labels, ins.args[1][0], ins.args[1][1])), d))
            if ins.op in TERMINAL:
                break
            k += 1
    _ = end_pc
    return best


def _max_locals(meth):
    args, _ = parse_method_desc(meth.desc)
    n = sum(type_slots(t) for t in args) + (0 if meth.access & ACCESS["static"] else 1)
    for it in meth.items:
        if isinstance(it, tuple):
            continue
        op = it.op
        kind = OPS[op][1]
        w = 2 if op[0] in "ld" and ("load" in op or "store" in op) and "aload" not in op \
            and "astore" not in op else 1
        if kind == "local":
            n = max(n, it.cp + w)
        elif kind == "iinc":
            n = max(n, it.cp[0] + 1)
        elif kind == "none" and re.match(r"^[ilfda](load|store)_\d$", op):
            n = max(n, int(op[-1]) + w)
    return n


# --------------------------------------------------------------------------
# Class file writer
# --------------------------------------------------------------------------
def _attr(cp, name, payload):
    return struct.pack(">HI", cp.utf8(name), len(payload)) + payload


def _constant_value(cp, field):
    t, v = field.desc, field.value
    try:
        if t in ("I", "S", "B", "C", "Z"):
            if t == "Z" and v in ("true", "false"):
                return cp.int_(1 if v == "true" else 0)
            return cp.int_(_parse_int(v))
        if t == "J":
            return cp.long_(_parse_int(v.rstrip("lL")))
        if t == "F":
            return cp.float_(float(v.rstrip("fF")))
        if t == "D":
            return cp.double_(float(v.rstrip("dD")))
        if t == "Ljava/lang/String;" and isinstance(v, Str):
            return cp.string(v)
    except ValueError:
        pass
    raise AsmError("bad constant value %r for field %s %s" % (v, field.name, t), field.line)


def assemble_class(cls):
    cp = ConstantPool()
    this_idx = cp.class_(cls.name)
    super_idx = cp.class_(cls.super_name)
    itf_idx = [cp.class_(n) for n in cls.interfaces]

    if not cls.is_interface and not any(m.name == "<init>" for m in cls.methods):
        ctor = Method(ACCESS["public"], "<init>", "()V", cls.line)
        ctor.items = [Insn("aload_0", [], cls.line, "(auto constructor)"),
                      Insn("invokespecial", ["%s/<init>()V" % cls.super_name], cls.line,
                           "(auto constructor)"),
                      Insn("return", [], cls.line, "(auto constructor)")]
        cls.methods.insert(0, ctor)

    fields_out = bytearray(struct.pack(">H", len(cls.fields)))
    for f in cls.fields:
        attrs = []
        if f.value is not None:
            attrs.append(_attr(cp, "ConstantValue", struct.pack(">H", _constant_value(cp, f))))
        fields_out += struct.pack(">HHHH", f.access, cp.utf8(f.name), cp.utf8(f.desc), len(attrs))
        for a in attrs:
            fields_out += a

    methods_out = bytearray(struct.pack(">H", len(cls.methods)))
    for m in cls.methods:
        attrs = []
        has_code = not (m.access & (ACCESS["abstract"] | ACCESS["native"]))
        if has_code:
            if not any(not isinstance(it, tuple) for it in m.items):
                raise AsmError("method %s%s has no instructions (needs at least a return)"
                               % (m.name, m.desc), m.line)
            labels, length = _prepare(cp, cls, m)
            code = _encode(m, labels, length)
            max_stack = max(m.limit_stack, _max_stack(m, labels))
            max_locals = max(m.limit_locals, _max_locals(m))
            exc = bytearray(struct.pack(">H", len(m.catches)))
            for ctype, l1, l2, l3, ln in m.catches:
                tidx = 0 if ctype == "all" else cp.class_(internal(ctype))
                start, end, handler = (_label(labels, l1, ln), _label(labels, l2, ln),
                                       _label(labels, l3, ln))
                if not start < end:
                    raise AsmError(".catch range is empty (from label must precede to label)", ln)
                exc += struct.pack(">HHHH", start, end, handler, tidx)
            lnt = bytearray()
            rows = []
            last = None
            for it in m.items:
                if not isinstance(it, tuple) and it.line != last:
                    rows.append((it.pc, it.line))
                    last = it.line
            lnt += struct.pack(">H", len(rows))
            for pc, line in rows:
                lnt += struct.pack(">HH", pc, min(line, 0xFFFF))
            sub = _attr(cp, "LineNumberTable", bytes(lnt))
            body = (struct.pack(">HHI", max_stack, max_locals, len(code)) + code + bytes(exc)
                    + struct.pack(">H", 1) + sub)
            attrs.append(_attr(cp, "Code", body))
        elif m.items:
            raise AsmError("abstract/native method %s must not have code" % m.name, m.line)
        if m.throws:
            payload = struct.pack(">H", len(m.throws)) + b"".join(
                struct.pack(">H", cp.class_(t)) for t in m.throws)
            attrs.append(_attr(cp, "Exceptions", payload))
        methods_out += struct.pack(">HHHH", m.access, cp.utf8(m.name), cp.utf8(m.desc), len(attrs))
        for a in attrs:
            methods_out += a

    source = cls.source or (cls.name.split("/")[-1] + ".avm")
    class_attrs = [_attr(cp, "SourceFile", struct.pack(">H", cp.utf8(source)))]

    out = bytearray(b"\xca\xfe\xba\xbe")
    out += struct.pack(">HH", CLASS_VERSION[1], CLASS_VERSION[0])
    out += cp.to_bytes()
    out += struct.pack(">HHH", cls.access, this_idx, super_idx)
    out += struct.pack(">H", len(itf_idx)) + b"".join(struct.pack(">H", i) for i in itf_idx)
    out += fields_out
    out += methods_out
    out += struct.pack(">H", len(class_attrs)) + b"".join(class_attrs)
    return bytes(out)


def assemble(source):
    """Assemble a listing. Returns an ordered dict-like list of (internal_name, bytes)."""
    classes = parse(source)
    seen = set()
    result = []
    for cls in classes:
        if cls.name in seen:
            raise AsmError("class %s defined twice" % cls.name, cls.line)
        seen.add(cls.name)
        result.append((cls.name, assemble_class(cls)))
    return result


def write_classes(classes, out_dir):
    """Write [(internal_name, bytes)] under out_dir using package directories."""
    import os
    paths = []
    for name, data in classes:
        path = os.path.join(out_dir, *name.split("/")) + ".class"
        d = os.path.dirname(path)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with open(path, "wb") as fh:
            fh.write(data)
        paths.append(path)
    return paths
