"""Pattern-defeating quicksort (pdqsort, by Orson Peters), as LLVM IR, with the comparison built in.

Used for lists of numbers, text, dates and choices: for those, two items that compare equal are the same,
so whether equal items keep their order can't be seen, and a quicksort is the fastest choice. (Records sorted
by a field use the stable merge sort in llvm_backend.py: there, equal ones keeping their order matters.)

As in pdqsort:
  * short ranges (under 24 items) are put in order by insertion
  * the pivot is the median of three, or for long ranges the median of three medians (the "ninther")
  * when the item before a range equals the pivot, the range holds many equal items: they are put on the left
    and skipped (partition_left), so lists with many repeats take linear time
  * a range that turns out already in order is finished with a short insertion sort (given up after 8 moves),
    so sorted and nearly sorted lists take linear time
  * a very uneven split shuffles a few items, and after too many of them the range is heap-sorted, so the
    worst case stays n log n
One difference: the partition step is a branch-free Lomuto partition (each item is moved unconditionally, and
the boundary moves by the comparison's 0 or 1), instead of pdqsort's block partition. It is far simpler and
equally free of mispredicted branches.
"""

from __future__ import annotations

from llvmlite import ir

from ..runtime import I64, PTR, VOID
from ..runtime.emit import BOOL, Emit

SMALL = 24          # ranges shorter than this: insertion sort
NINTHER = 128       # ranges longer than this: the median of three medians
PARTIAL_LIMIT = 8   # moves a partial insertion sort may make before giving up


def made_pdqsort(rt, compare: ir.Function) -> ir.Function:
    """sort(memory, count) for 8-byte items, given compare(a, b) -> i32 on the items themselves."""
    cache = rt.__dict__.setdefault("made_for_kinds", {})
    key = ("pdqsort", compare.name)
    if key in cache:
        return cache[key]
    loop_fn = ir.Function(rt.module, ir.FunctionType(VOID, [PTR, I64, I64, I64, BOOL]),
                          name=rt.module.get_unique_name("pdqsort.loop"))
    loop_fn.linkage = "internal"
    _pdq_loop(rt, loop_fn, compare)
    fn = ir.Function(rt.module, ir.FunctionType(VOID, [PTR, I64]), name=rt.module.get_unique_name("pdqsort"))
    fn.linkage = "internal"
    e = Emit(rt, fn)
    memory, count = fn.args
    with e.when(e.b.icmp_signed("<", count, e.c(2))):
        e.ret()
    # bad partitions allowed before heapsort: log2 of the count
    zeros = e.b.ctlz(count, ir.Constant(BOOL, 0))
    e.b.call(loop_fn, [memory, e.c(0), count, e.b.sub(e.c(64), zeros), e.c(1, BOOL)])
    e.ret()
    cache[key] = fn
    return fn


def _pdq_loop(rt, fn: ir.Function, compare: ir.Function) -> None:
    e = Emit(rt, fn)
    memory, first, end, bad_allowed, leftmost_at_start = fn.args
    begin, bad, leftmost = e.var(I64, first), e.var(I64, bad_allowed), e.var(BOOL, leftmost_at_start)
    going = e.var(BOOL, 1)

    load = lambda i: e.load(memory, i)
    store = lambda value, i: e.store(value, memory, i)
    before = lambda a, b: e.b.icmp_signed("<", e.b.call(compare, [a, b]), ir.Constant(ir.IntType(32), 0))
    plus = lambda a, n: e.b.add(a, n if isinstance(n, ir.Value) else e.c(n))
    minus = lambda a, n: e.b.sub(a, n if isinstance(n, ir.Value) else e.c(n))

    def swap(i, j):
        a, b = load(i), load(j)
        store(b, i)
        store(a, j)

    def sort2(i, j):
        with e.when(before(load(j), load(i))):
            swap(i, j)

    def sort3(i, j, k):
        sort2(i, j)
        sort2(j, k)
        sort2(i, j)

    def insertion_sort(lo, hi, limit=None):
        """Insertion sort of [lo, hi). With a limit: give up after that many moves; yes if it finished."""
        moved, ok = e.var(I64, 0), e.var(BOOL, 1)
        at = e.var(I64, plus(lo, 1))

        def one():
            i = e.get(at)
            held = load(i)
            j = e.var(I64, i)

            def moving():
                inside = e.b.icmp_signed(">", e.get(j), lo)
                previous = e.b.select(inside, minus(e.get(j), 1), lo)  # always inside the list
                return e.b.and_(inside, before(held, load(previous)))

            def move():
                store(load(minus(e.get(j), 1)), e.get(j))
                e.add_to(j, -1)

            e.loop(moving, move)
            store(held, e.get(j))
            if limit is not None:
                e.set(moved, plus(e.get(moved), minus(i, e.get(j))))
                with e.when(e.b.icmp_signed(">", e.get(moved), e.c(limit))):
                    e.set(ok, e.c(0, BOOL))
            e.add_to(at)

        e.loop(lambda: e.b.and_(e.b.icmp_signed("<", e.get(at), hi), e.get(ok)), one)
        return e.get(ok)

    def heapsort(lo, hi):
        n = minus(hi, lo)

        def sift(root, size):
            r = e.var(I64, root)
            sifting = e.var(BOOL, 1)

            def step():
                child = e.var(I64, plus(e.b.mul(e.get(r), e.c(2)), 1))
                with e.when(e.b.icmp_signed(">=", e.get(child), size)):
                    e.set(sifting, e.c(0, BOOL))
                with e.when(e.get(sifting)):
                    right = plus(e.get(child), 1)
                    has_right = e.b.icmp_signed("<", right, size)
                    right_safe = e.b.select(has_right, right, e.get(child))
                    with e.when(e.b.and_(has_right, before(load(plus(lo, e.get(child))), load(plus(lo, right_safe))))):
                        e.set(child, right)
                    bigger = before(load(plus(lo, e.get(r))), load(plus(lo, e.get(child))))

                    def down():
                        swap(plus(lo, e.get(r)), plus(lo, e.get(child)))
                        e.set(r, e.get(child))

                    e.choose(bigger, down, lambda: e.set(sifting, e.c(0, BOOL)))

            e.loop(lambda: e.get(sifting), step)

        start = e.var(I64, minus(e.b.sdiv(n, e.c(2)), 1))
        e.loop(lambda: e.b.icmp_signed(">=", e.get(start), e.c(0)),
               lambda: (sift(e.get(start), n), e.add_to(start, -1)))
        last = e.var(I64, minus(n, 1))
        e.loop(lambda: e.b.icmp_signed(">", e.get(last), e.c(0)),
               lambda: (swap(lo, plus(lo, e.get(last))), sift(e.c(0), e.get(last)), e.add_to(last, -1)))

    def partition(lo, equal_left: bool):
        """Branch-free Lomuto partition of [lo, end) around the pivot at lo. Smaller items go left (equal_left:
        items equal to the pivot too). The pivot ends between them: its position, and whether any item moved."""
        pivot = load(lo)
        boundary = e.var(I64, plus(lo, 1))
        seen_bigger, disorder = e.var(BOOL, 0), e.var(BOOL, 0)
        with e.counting(plus(lo, 1), end) as at:
            value = load(at)
            goes_left = e.b.not_(before(pivot, value)) if equal_left else before(value, pivot)
            store(load(e.get(boundary)), at)
            store(value, e.get(boundary))
            e.set(boundary, plus(e.get(boundary), e.b.zext(goes_left, I64)))
            e.set(disorder, e.b.or_(e.get(disorder), e.b.and_(e.get(seen_bigger), goes_left)))
            e.set(seen_bigger, e.b.or_(e.get(seen_bigger), e.b.not_(goes_left)))
        position = minus(e.get(boundary), 1)
        swap(lo, position)
        return position, e.b.not_(e.get(disorder))

    def one_round():
        lo = e.get(begin)
        size = minus(end, lo)

        def small():
            insertion_sort(lo, end)
            e.set(going, e.c(0, BOOL))

        def large():
            half = e.b.sdiv(size, e.c(2))
            middle = plus(lo, half)

            def ninther():
                sort3(lo, middle, minus(end, 1))
                sort3(plus(lo, 1), minus(middle, 1), minus(end, 2))
                sort3(plus(lo, 2), plus(middle, 1), minus(end, 3))
                sort3(minus(middle, 1), middle, plus(middle, 1))
                swap(lo, middle)

            e.choose(e.b.icmp_signed(">", size, e.c(NINTHER)), ninther, lambda: sort3(middle, lo, minus(end, 1)))
            # the item just before this range (a pivot from before) equals this pivot: many equal items
            earlier = e.b.select(e.get(leftmost), lo, minus(lo, 1))
            equal_run = e.b.and_(e.b.not_(e.get(leftmost)), e.b.not_(before(load(earlier), load(lo))))

            def skip_equal():
                position, _ = partition(lo, equal_left=True)
                e.set(begin, plus(position, 1))

            def split():
                position, in_order = partition(lo, equal_left=False)
                left_size, right_size = minus(position, lo), minus(minus(end, position), 1)
                eighth = e.b.sdiv(size, e.c(8))
                uneven = e.b.or_(e.b.icmp_signed("<", left_size, eighth), e.b.icmp_signed("<", right_size, eighth))

                def on_uneven():
                    e.add_to(bad, -1)

                    def give_up():
                        heapsort(lo, end)
                        e.set(going, e.c(0, BOOL))

                    def shuffle():
                        with e.when(e.b.icmp_signed(">=", left_size, e.c(SMALL))):
                            quarter = e.b.sdiv(left_size, e.c(4))
                            swap(lo, plus(lo, quarter))
                            swap(minus(position, 1), minus(position, quarter))
                        with e.when(e.b.icmp_signed(">=", right_size, e.c(SMALL))):
                            quarter = e.b.sdiv(right_size, e.c(4))
                            swap(plus(position, 1), plus(plus(position, 1), quarter))
                            swap(minus(end, 1), minus(end, quarter))

                    e.choose(e.b.icmp_signed("<=", e.get(bad), e.c(0)), give_up, shuffle)

                def on_even():
                    with e.when(in_order):  # nothing moved: maybe the range is (nearly) sorted already
                        left_done = insertion_sort(lo, position, PARTIAL_LIMIT)
                        with e.when(left_done):
                            right_done = insertion_sort(plus(position, 1), end, PARTIAL_LIMIT)
                            with e.when(right_done):
                                e.set(going, e.c(0, BOOL))

                e.choose(uneven, on_uneven, on_even)
                with e.when(e.get(going)):
                    e.b.call(fn, [memory, lo, position, e.get(bad), e.get(leftmost)])
                    e.set(begin, plus(position, 1))
                    e.set(leftmost, e.c(0, BOOL))

            e.choose(equal_run, skip_equal, split)

        e.choose(e.b.icmp_signed("<", size, e.c(SMALL)), small, large)

    e.loop(lambda: e.get(going), one_round)
    e.ret()
