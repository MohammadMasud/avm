# AVM-ASM: the JVM assembly dialect AVM writes

AVM-ASM is a thin textual form of JVM bytecode, close to Jasmin. Every line is one
directive, one label, or one JVM instruction. The AVM assembler converts it byte for
byte into a `.class` file. Nothing is compiled. Each instruction you write becomes
exactly one JVM opcode.

## Target facts (read these first)

* The class-file version is **49.0** (Java 5 format). It runs on every JVM from 5 through 25.
  * **No `invokedynamic`** means no lambdas and no string-concat indy. Build strings with
    `java/lang/StringBuilder`. Implement callbacks such as `java/util/Comparator` as
    a separate small class.
  * There are no StackMapTable frames to write. The JVM infers types itself.
* Checked exceptions are a compiler concept. The JVM does not enforce them, so calling
  `readLine()` needs no `.catch` and no `.throws`.
* You may use the whole Java standard library (java.lang, java.util, java.io, java.math,
  java.text, and so on) through normal method calls.
* **The assembler computes `max_stack` and `max_locals`**. `.limit` lines are optional.
* If a class declares no `<init>`, the assembler adds `public <init>()V`, which calls
  the superclass's no-arg constructor.
* One listing can contain several classes. Each `.class` or `.interface` directive
  starts a new class. Put helper classes (comparators, records, etc.) in the
  same listing.
* Class names are internal names with `/`, such as `java/util/ArrayList`. A class in
  the default package has a plain name, such as `InvoiceApp`.

## Lexical rules

* A comment starts with `;`, `//` or `#` when it begins a token (so descriptors
  like `Ljava/lang/String;` are safe).
* String literals use double quotes and support Java escapes: `\n \t \" \\ \uXXXX`.
* A label is `Name:`, either alone on a line or before an instruction (`Loop: iload_1`).
  Label names are case-sensitive and unique within a method.

## Directives

```
.class [public] [final] [abstract] Name
.interface [public] Name
.super java/lang/Object                      ; default if omitted
.implements java/util/Comparator             ; repeatable
.field <access...> name Descriptor [= constant]   ; e.g. .field private static count I
.method <access...> name(ArgDescriptors)ReturnDescriptor
    .limit stack N                           ; optional
    .limit locals N                          ; optional
    .catch <ExceptionClass|all> from L1 to L2 using L3
    .throws java/io/IOException              ; optional metadata
    ...instructions...
.end method
```

Access flags: public private protected static final synchronized abstract native
volatile transient varargs strict synthetic.

## Descriptors

`I` int · `J` long · `D` double · `F` float · `Z` boolean · `C` char · `B` byte · `S` short ·
`V` void · `Lpkg/Name;` object · `[I` int[] · `[Ljava/lang/String;` String[]

Method descriptors put the argument types in parentheses, followed by the return type. For example, `(ILjava/lang/String;)Z` takes
(int, String) and returns boolean. `main` is `main([Ljava/lang/String;)V`.

## Locals

* For a static method, arguments start at local 0. For an instance method, `this` is local 0.
* `long` and `double` take **two** local slots (n and n+1) and two stack slots.
* `boolean`, `byte`, `char` and `short` are ints on the stack.

## Instruction operand formats

| Form | Example |
|---|---|
| no operand | `iadd`, `dup`, `areturn`, `arraylength`, `iconst_3`, `aload_0` |
| local index | `iload 5`, `astore 12`, `dload 3` (the assembler adds `wide` itself) |
| small ints | `bipush 100`, `sipush 30000` |
| constants | `ldc "text"`, `ldc 123456`, `ldc 1.5` (float), `ldc2_w 10000000000` (long), `ldc2_w 0.08` (double), `ldc 2L` → long, `ldc 0.5d` → double, `ldc class java/lang/String` |
| increment | `iinc 3 1`, `iinc 3 -1` |
| branches | `goto Loop`, `ifeq Else`, `if_icmplt Top`, `ifnull Missing`, `if_acmpne Diff` |
| class | `new java/lang/StringBuilder`, `checkcast java/lang/String`, `instanceof java/lang/Integer`, `anewarray java/lang/String` |
| prim array | `newarray int` (boolean char float double byte short int long) |
| multi array | `multianewarray [[I 2` |
| fields | `getstatic java/lang/System/out Ljava/io/PrintStream;`, `getfield Account/balance J`, `putstatic App/count I` |
| methods | `invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V`, `invokestatic java/lang/Integer/parseInt(Ljava/lang/String;)I`, `invokespecial java/lang/Object/<init>()V`, `invokeinterface java/util/List/size()I` (the arg count is optional and computed) |

The comparison families are `ifeq ifne iflt ifge ifgt ifle` (against 0), `if_icmpXX`, `if_acmpeq/ne`,
`ifnull/ifnonnull`. For long, float and double, compare first with `lcmp`, `dcmpl`/`dcmpg` or `fcmpl`/`fcmpg`,
then branch with `ifXX`.

Switches:
```
    iload_1
    tableswitch 0 2      ; low high (high optional)
        CaseZero
        CaseOne
        CaseTwo
        default : CaseOther

    iload_1
    lookupswitch
        10 : Ten
        20 : Twenty
        default : Other
```

Switching on strings: call `String.hashCode()` and `lookupswitch`, then confirm the match with `equals`.
For a simpler version, chain `equals` calls with `ifne`.

## Verifier rules that commonly bite

1. Every path must end in a return or `athrow`. Execution must never fall off the end.
2. At any label, every incoming path must leave the stack at the same depth with the same types.
   Do not leave values on the stack across a `goto` that joins paths, unless every path pushes
   the same types.
3. A local must be stored before it is loaded on **every** path that reaches the load.
   If a local is assigned in only some branches, initialize it at the top of the method (for
   example, `aconst_null` / `astore 5` or `iconst_0` / `istore 5`).
4. Do not reuse one local slot for different types on paths that later merge.
5. `new X` must be followed by `dup`, the constructor args, and `invokespecial X/<init>(...)V`
   before you use the object.
6. An exception handler starts with exactly one value (the exception) on the stack, so store or pop it.
   The `.catch` range is `from` (inclusive) `to` (exclusive), and both are labels on instructions.
7. Calling an instance method requires the receiver to be pushed before the arguments.
8. `invokeinterface` is for interface types (List, Map, Iterator, Comparator, CharSequence...).
   `invokevirtual` is for classes (ArrayList, String, StringBuilder, PrintStream...).

## Idioms

Print a line:
```
    getstatic java/lang/System/out Ljava/io/PrintStream;
    ldc "Hello"
    invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V
```

Read stdin line by line (local 1 = reader, local 2 = line):
```
    new java/io/BufferedReader
    dup
    new java/io/InputStreamReader
    dup
    getstatic java/lang/System/in Ljava/io/InputStream;
    ldc "UTF-8"
    invokespecial java/io/InputStreamReader/<init>(Ljava/io/InputStream;Ljava/lang/String;)V
    invokespecial java/io/BufferedReader/<init>(Ljava/io/Reader;)V
    astore_1
ReadLoop:
    aload_1
    invokevirtual java/io/BufferedReader/readLine()Ljava/lang/String;
    dup
    astore_2
    ifnull EndRead
    ; ... use aload_2 ...
    goto ReadLoop
EndRead:
```

Concatenate strings:
```
    new java/lang/StringBuilder
    dup
    invokespecial java/lang/StringBuilder/<init>()V
    ldc "Total: "
    invokevirtual java/lang/StringBuilder/append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    iload_3
    invokevirtual java/lang/StringBuilder/append(I)Ljava/lang/StringBuilder;
    invokevirtual java/lang/StringBuilder/toString()Ljava/lang/String;
```

Format numbers (`String.format` takes an Object[], so box primitives):
```
    ldc "%.2f"
    iconst_1
    anewarray java/lang/Object
    dup
    iconst_0
    dload 4
    invokestatic java/lang/Double/valueOf(D)Ljava/lang/Double;
    aastore
    invokestatic java/lang/String/format(Ljava/lang/String;[Ljava/lang/Object;)Ljava/lang/String;
```
Use `java/util/Locale/ROOT` with `String.format(Locale,String,Object[])` to get deterministic
decimal points. For money, prefer `java/math/BigDecimal` with `setScale(2, RoundingMode.HALF_UP)`
(`getstatic java/math/RoundingMode/HALF_UP Ljava/math/RoundingMode;`), or integer cents.

Box and unbox for collections: `Integer.valueOf(I)Ljava/lang/Integer;`, `Integer.intValue()I`.
Collections hold Objects, so `checkcast` what you get out.

A small comparator class in the same listing:
```
.class public ByCountDesc
.super java/lang/Object
.implements java/util/Comparator

.method public compare(Ljava/lang/Object;Ljava/lang/Object;)I
    ...
    ireturn
.end method
```
Then `new ByCountDesc` / `dup` / `invokespecial ByCountDesc/<init>()V`, followed by
`invokestatic java/util/Collections/sort(Ljava/util/List;Ljava/util/Comparator;)V`.

Exit with a status code: `iconst_2` / `invokestatic java/lang/System/exit(I)V` / `return`.
