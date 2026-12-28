"""LatestBySource: "which sources appear last in this stretch of time?" (K-125, §6.9).

In plain words: the events of one severity level are lined up by time. For any stretch of
that line, the structure answers: "give me the latest event of each source, at most four
sources, latest first", leaving out events that are already used. It can also mark an event
as used. Both take about log2(n) steps, so even 175,000 events in one window stay fast.

How it works (a segment tree): the line is cut in halves, the halves in halves again, down
to single events. Every piece remembers its answer: its latest event per source, at most
``limit`` sources. A piece's answer is built from its two halves: the later half first, then
the earlier half, skipping sources already seen. A stretch of time is covered by at most
about 2·log2(n) pieces, so a question reads only those answers. Marking an event as used
empties its single-event piece and rebuilds the pieces above it.

Why keeping only ``limit`` sources per piece is safe: if a source is cut from a piece's
answer, that piece has ``limit`` other sources with later events, so the source could not be
among the first ``limit`` of any longer stretch that contains the piece either.
"""

from collections.abc import Sequence


class LatestBySource:
    def __init__(self, sources: Sequence[str], limit: int) -> None:
        """``sources[i]`` is the (already compared-as) source of event i; events in time order."""
        self._sources = list(sources)
        self._limit = limit
        size = 1
        while size < len(self._sources):
            size *= 2
        self._size = size
        # Node k covers a range; leaves are size + i. Each node: event indices, latest first.
        self._nodes: list[tuple[int, ...]] = [()] * (2 * size)
        for i in range(len(self._sources)):
            self._nodes[size + i] = (i,)
        for k in range(size - 1, 0, -1):
            self._nodes[k] = self._merge((self._nodes[2 * k + 1], self._nodes[2 * k]))

    def latest(self, lo: int, hi: int) -> tuple[int, ...]:
        """Unused events lo..hi-1: the latest per source, at most ``limit``, latest first."""
        left: list[tuple[int, ...]] = []
        right: list[tuple[int, ...]] = []
        lo, hi = lo + self._size, hi + self._size
        while lo < hi:
            if lo & 1:
                left.append(self._nodes[lo])
                lo += 1
            if hi & 1:
                hi -= 1
                right.append(self._nodes[hi])
            lo, hi = lo // 2, hi // 2
        # right holds pieces from the end of the stretch inwards, left from its start inwards:
        # latest first is right as collected, then left reversed.
        return self._merge((*right, *reversed(left)))

    def mark_used(self, index: int) -> None:
        k = self._size + index
        self._nodes[k] = ()
        k //= 2
        while k:
            self._nodes[k] = self._merge((self._nodes[2 * k + 1], self._nodes[2 * k]))
            k //= 2

    def _merge(self, pieces: Sequence[tuple[int, ...]]) -> tuple[int, ...]:
        """Pieces ordered latest first; keep each source's first (latest) event."""
        seen: set[str] = set()
        out: list[int] = []
        for piece in pieces:
            for i in piece:
                if self._sources[i] not in seen:
                    seen.add(self._sources[i])
                    out.append(i)
                    if len(out) == self._limit:
                        return tuple(out)
        return tuple(out)
