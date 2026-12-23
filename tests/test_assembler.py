"""Assembler tests: hand-written AVM-ASM listings -> .class -> real JVM.

No LLM involved. Requires `java` on PATH (tests are skipped otherwise).
Run: python3 -m unittest discover -s tests -v
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from avm import assembler, runner  # noqa: E402
from avm.assembler import AsmError, assemble  # noqa: E402

HAVE_JAVA = shutil.which("java") is not None


def run(listing, main, args=(), stdin=""):
    d = tempfile.mkdtemp(prefix="avm-test-")
    try:
        assembler.write_classes(assemble(listing), d)
        out, err, code = runner.run_class(d, main, list(args), stdin)
        if code != 0:
            raise AssertionError("JVM failed:\n" + err)
        return out
    finally:
        shutil.rmtree(d)


PRINT = "getstatic java/lang/System/out Ljava/io/PrintStream;"


@unittest.skipUnless(HAVE_JAVA, "java not installed")
class RunsOnJvm(unittest.TestCase):

    def test_hello(self):
        out = run("""
.class public Hello
.super java/lang/Object
.method public static main([Ljava/lang/String;)V
    %s
    ldc "Hello, \\u00e9 \\"quoted\\"\\tTab"
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
    return
.end method
""" % PRINT, "Hello")
        self.assertEqual(out, u"Hello, \u00e9 \"quoted\"\tTab\n")

    def test_numeric_types(self):
        out = run("""
.class public Num
.method public static main([Ljava/lang/String;)V
    %(p)s
    ldc2_w 9000000000
    ldc 3L
    lmul
    invokevirtual java/io/PrintStream/println(J)V
    %(p)s
    ldc2_w 0.1
    ldc2_w 0.2
    dadd
    invokevirtual java/io/PrintStream/println(D)V
    %(p)s
    ldc 2.5
    f2i
    bipush -7
    imul
    invokevirtual java/io/PrintStream/println(I)V
    %(p)s
    sipush 300
    i2b
    invokevirtual java/io/PrintStream/println(I)V
    %(p)s
    ldc 0x7fffffff
    i2l
    lconst_1
    ladd
    invokevirtual java/io/PrintStream/println(J)V
    return
.end method
""" % {"p": PRINT}, "Num")
        self.assertEqual(out.split(), ["27000000000", "0.30000000000000004", "-14", "44",
                                       "2147483648"])

    def test_loops_and_switches(self):
        out = run("""
.class public Sw
.method public static name(I)Ljava/lang/String;
    iload_0
    tableswitch 1 3
        One
        Two
        Three
        default : Other
One:   ldc "one"
       areturn
Two:   ldc "two"
       areturn
Three: ldc "three"
       areturn
Other: iload_0
    lookupswitch
        100 : Hundred
        -5 : MinusFive
        default : Many
Hundred:   ldc "hundred"
           areturn
MinusFive: ldc "minus five"
           areturn
Many:      ldc "many"
           areturn
.end method

.method public static main([Ljava/lang/String;)V
    .limit locals 2      ; optional, honoured
    bipush -5
    istore_1
Loop:
    iload_1
    bipush 101
    if_icmpgt End
    iload_1
    invokestatic Sw/name(I)Ljava/lang/String;
    ldc "many"
    invokevirtual java/lang/String/equals(Ljava/lang/Object;)Z
    ifne Skip
    %s
    iload_1
    invokestatic Sw/name(I)Ljava/lang/String;
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
Skip:
    iinc 1 1
    goto Loop
End:
    return
.end method
""" % PRINT, "Sw")
        self.assertEqual(out.splitlines(), ["minus five", "one", "two", "three", "hundred"])

    def test_exceptions(self):
        out = run("""
.class public Exc
.method public static main([Ljava/lang/String;)V
    aconst_null
    astore_1
Start:
    ldc "abc"
    invokestatic java/lang/Integer/parseInt(Ljava/lang/String;)I
    pop
End:
    goto Finally
Handler:
    astore_1
    %(p)s
    aload_1
    invokevirtual java/lang/Object/getClass()Ljava/lang/Class;
    invokevirtual java/lang/Class/getSimpleName()Ljava/lang/String;
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
Finally:
    %(p)s
    ldc "finally"
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
TryThrow:
    new java/lang/IllegalStateException
    dup
    ldc "boom"
    invokespecial java/lang/IllegalStateException/<init>(Ljava/lang/String;)V
    athrow
TryThrowEnd:
CatchAll:
    invokevirtual java/lang/Throwable/getMessage()Ljava/lang/String;
    astore_2
    %(p)s
    aload_2
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
    return
.catch java/lang/NumberFormatException from Start to End using Handler
.catch all from TryThrow to TryThrowEnd using CatchAll
.end method
""" % {"p": PRINT}, "Exc")
        self.assertEqual(out.splitlines(), ["NumberFormatException", "finally", "boom"])

    def test_multiple_classes_interfaces_fields_and_sorting(self):
        out = run("""
; Three classes in one listing: an interface, a value class, a comparator, and main.
.interface public Shape
.method public abstract area()D
.end method

.class public Rect
.implements Shape
.field private final w D
.field private final h D
.field public name Ljava/lang/String;
.method public <init>(Ljava/lang/String;DD)V
    aload_0
    invokespecial java/lang/Object/<init>()V
    aload_0
    aload_1
    putfield Rect/name Ljava/lang/String;
    aload_0
    dload_2
    putfield Rect/w D
    aload_0
    dload 4
    putfield Rect/h D
    return
.end method
.method public area()D
    aload_0
    getfield Rect/w D
    aload_0
    getfield Rect/h D
    dmul
    dreturn
.end method

.class public ByArea
.implements java/util/Comparator
.method public compare(Ljava/lang/Object;Ljava/lang/Object;)I
    aload_1
    checkcast Shape
    invokeinterface Shape/area()D
    aload_2
    checkcast Shape
    invokeinterface Shape/area()D 1
    invokestatic java/lang/Double/compare(DD)I
    ireturn
.end method

.class public Main
.method public static add(Ljava/util/List;Ljava/lang/String;DD)V
    aload_0
    new Rect
    dup
    aload_1
    dload_2
    dload 4
    invokespecial Rect/<init>(Ljava/lang/String;DD)V
    invokeinterface java/util/List/add(Ljava/lang/Object;)Z
    pop
    return
.end method
.method public static main([Ljava/lang/String;)V
    new java/util/ArrayList
    dup
    invokespecial java/util/ArrayList/<init>()V
    astore_1
    aload_1
    ldc "big"
    ldc2_w 10.0
    ldc2_w 10.0
    invokestatic Main/add(Ljava/util/List;Ljava/lang/String;DD)V
    aload_1
    ldc "small"
    dconst_1
    ldc2_w 2.0
    invokestatic Main/add(Ljava/util/List;Ljava/lang/String;DD)V
    aload_1
    ldc "mid"
    ldc2_w 5.0
    ldc2_w 3.0
    invokestatic Main/add(Ljava/util/List;Ljava/lang/String;DD)V
    aload_1
    new ByArea
    dup
    invokespecial ByArea/<init>()V
    invokestatic java/util/Collections/sort(Ljava/util/List;Ljava/util/Comparator;)V
    aload_1
    invokeinterface java/util/List/iterator()Ljava/util/Iterator;
    astore_2
Next:
    aload_2
    invokeinterface java/util/Iterator/hasNext()Z
    ifeq Done
    aload_2
    invokeinterface java/util/Iterator/next()Ljava/lang/Object;
    checkcast Rect
    astore_3
    getstatic java/lang/System/out Ljava/io/PrintStream;
    aload_3
    getfield Rect/name Ljava/lang/String;
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
    goto Next
Done:
    return
.end method
""", "Main")
        self.assertEqual(out.splitlines(), ["small", "mid", "big"])

    def test_arrays(self):
        out = run("""
.class public Arr
.method public static main([Ljava/lang/String;)V
    bipush 5
    newarray int
    astore_1
    iconst_0
    istore_2
Fill:
    iload_2
    aload_1
    arraylength
    if_icmpge Filled
    aload_1
    iload_2
    iload_2
    iload_2
    imul
    iastore
    iinc 2 1
    goto Fill
Filled:
    %(p)s
    aload_1
    invokestatic java/util/Arrays/toString([I)Ljava/lang/String;
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
    iconst_2
    iconst_3
    multianewarray [[J 2
    astore_3
    aload_3
    iconst_1
    aaload
    iconst_2
    ldc2_w 42
    lastore
    %(p)s
    aload_3
    invokestatic java/util/Arrays/deepToString([Ljava/lang/Object;)Ljava/lang/String;
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
    %(p)s
    aload_0
    arraylength
    invokevirtual java/io/PrintStream/println(I)V
    return
.end method
""" % {"p": PRINT}, "Arr", args=["x", "y"])
        self.assertEqual(out.splitlines(), ["[0, 1, 4, 9, 16]", "[[0, 0, 0], [0, 0, 42]]", "2"])

    def test_static_fields_clinit_and_constant_value(self):
        out = run("""
.class public Cfg
.field public static final LIMIT I = 250
.field public static final RATE D = 0.0825
.field public static final LABEL Ljava/lang/String; = "tax"
.field private static counter J
.method static <clinit>()V
    ldc2_w 41
    putstatic Cfg/counter J
    return
.end method
.method public static main([Ljava/lang/String;)V
    getstatic Cfg/counter J
    lconst_1
    ladd
    putstatic Cfg/counter J
    %(p)s
    new java/lang/StringBuilder
    dup
    invokespecial java/lang/StringBuilder/<init>()V
    getstatic Cfg/LABEL Ljava/lang/String;
    invokevirtual java/lang/StringBuilder/append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    bipush 32
    invokevirtual java/lang/StringBuilder/append(C)Ljava/lang/StringBuilder;
    getstatic Cfg/RATE D
    invokevirtual java/lang/StringBuilder/append(D)Ljava/lang/StringBuilder;
    bipush 32
    invokevirtual java/lang/StringBuilder/append(C)Ljava/lang/StringBuilder;
    getstatic Cfg/LIMIT I
    invokevirtual java/lang/StringBuilder/append(I)Ljava/lang/StringBuilder;
    bipush 32
    invokevirtual java/lang/StringBuilder/append(C)Ljava/lang/StringBuilder;
    getstatic Cfg/counter J
    invokevirtual java/lang/StringBuilder/append(J)Ljava/lang/StringBuilder;
    invokevirtual java/lang/StringBuilder/toString()Ljava/lang/String;
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
    return
.end method
""" % {"p": PRINT}, "Cfg")
        self.assertEqual(out.strip(), "tax 0.0825 250 42")

    def test_wide_locals_and_big_constant_pool(self):
        # 300 distinct string constants force ldc_w; local 400 forces `wide`.
        body = ["    ldc \"c%d\"\n    pop" % i for i in range(300)]
        listing = """
.class public Wide
.method public static main([Ljava/lang/String;)V
%s
    sipush 1000
    istore 400
    iinc 400 1000
    iinc 400 -1
    ldc2_w 5
    lstore 300
    %s
    iload 400
    i2l
    lload 300
    ladd
    invokevirtual java/io/PrintStream/println(J)V
    %s
    ldc "last"
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
    return
.end method
""" % ("\n".join(body), PRINT, PRINT)
        self.assertEqual(run(listing, "Wide").split(), ["2004", "last"])

    def test_recursion_and_stdin(self):
        out = run("""
.class public Fact
.method public static fact(J)J
    lload_0
    lconst_1
    lcmp
    ifgt Rec
    lconst_1
    lreturn
Rec:
    lload_0
    lload_0
    lconst_1
    lsub
    invokestatic Fact/fact(J)J
    lmul
    lreturn
.end method
.method public static main([Ljava/lang/String;)V
    new java/util/Scanner
    dup
    getstatic java/lang/System/in Ljava/io/InputStream;
    invokespecial java/util/Scanner/<init>(Ljava/io/InputStream;)V
    astore_1
Loop:
    aload_1
    invokevirtual java/util/Scanner/hasNextLong()Z
    ifeq Done
    getstatic java/lang/System/out Ljava/io/PrintStream;
    aload_1
    invokevirtual java/util/Scanner/nextLong()J
    invokestatic Fact/fact(J)J
    invokevirtual java/io/PrintStream/println(J)V
    goto Loop
Done:
    return
.end method
""", "Fact", stdin="0 5 20\n")
        self.assertEqual(out.split(), ["1", "120", "2432902008176640000"])

    def test_class_file_metadata(self):
        classes = dict(assemble("""
.class public M
.method public static main([Ljava/lang/String;)V
    return
.end method
"""))
        data = classes["M"]
        self.assertEqual(data[:4], b"\xca\xfe\xba\xbe")
        self.assertEqual((data[6] << 8) | data[7], 49)  # class-file major version

    def test_computed_max_stack(self):
        d = tempfile.mkdtemp()
        try:
            assembler.write_classes(assemble("""
.class public S
.method public static f(JJ)J
    lload_0
    lload_2
    lload_0
    lload_2
    lmul
    ladd
    lmul
    lreturn
.end method
"""), d)
            jp = subprocess.run(["javap", "-v", "-cp", d, "S"], stdout=subprocess.PIPE)
            self.assertIn(b"stack=8, locals=4", jp.stdout)  # 4 longs = 8 slots
        finally:
            shutil.rmtree(d)


class Diagnostics(unittest.TestCase):
    """Errors must be precise, because they are fed back to the agent."""

    def check(self, listing, fragment, line=None):
        with self.assertRaises(AsmError) as cm:
            assemble(listing)
        self.assertIn(fragment, str(cm.exception))
        if line is not None:
            self.assertEqual(cm.exception.line, line)

    def test_unknown_instruction(self):
        self.check(".class A\n.method static f()V\n  ipush 3\n  return\n.end method\n",
                   "unknown instruction", 3)

    def test_undefined_label(self):
        self.check(".class A\n.method static f()V\n  goto Nowhere\n.end method\n",
                   "undefined label", 3)

    def test_stack_underflow(self):
        self.check(".class A\n.method static f()I\n  iconst_1\n  iadd\n  ireturn\n.end method\n",
                   "stack underflow", 4)

    def test_inconsistent_merge(self):
        self.check(""".class A
.method static f(I)V
  iload_0
  ifeq Skip
  iconst_1
Skip:
  return
.end method
""", "inconsistent stack depth", 7)

    def test_falls_off_end(self):
        self.check(".class A\n.method static f()V\n  nop\n.end method\n", "falls off the end")

    def test_invokedynamic_is_explained(self):
        self.check(".class A\n.method static f()V\n  invokedynamic x\n.end method\n",
                   "StringBuilder")

    def test_bad_descriptor(self):
        self.check(".class A\n.method static f(Q)V\n  return\n.end method\n",
                   "bad type", 2)

    def test_missing_end_method(self):
        self.check(".class A\n.method static f()V\n  return\n", "missing .end method")

    def test_descriptor_semicolon_is_not_a_comment(self):
        classes = assemble(""".class A
.method static f(Ljava/lang/String;)Ljava/lang/String; ; trailing comment
  aload_0 // another
  areturn # and another
.end method
""")
        self.assertEqual(classes[0][0], "A")


if __name__ == "__main__":
    unittest.main()
