# Word frequency report

Marketing wants to see the most frequent words in customer feedback.

Read all text from standard input. A word is a maximal run of ASCII letters (a-z, A-Z).
Everything else separates words. Words are case-insensitive: report them in lowercase.
Ignore these stop words: the, a, an, and, or, of, to, in, is, it.

The optional first command-line argument N is how many top words to show (default 3).

Output:
1. First line: `Total words: <count>, distinct: <count>`, counting words after removing
   stop words.
2. Then the top N words, one per line, as `<rank>. <word> (<count>)`. Sort by count
   descending. Equal counts are sorted alphabetically. If there are fewer than N distinct
   words, list them all.

If there are no words at all (after removing stop words), print only `No words found.`
