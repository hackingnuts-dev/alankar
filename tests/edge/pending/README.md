# Edge cases waiting on a design decision (not run by tests/test_edge.py)

05_13_generators_named_lazy_edges: `all is noisy up to 3` works out every answer of a `give each` sentence at once,
but the language says its answers are made "only when they are asked for ... even one that never ends". Making a
name hold an unfinished sequence (usable both as a list and one answer at a time) is a design change, not a fix.
