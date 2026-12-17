"""Fastest maze shortest-path solver (Python 3.13, stdlib only).

Reads the single /input/<id>.in file (mazes separated by one empty line,
no count/header), writes one shortest-path length (or -1) per maze to
/output/<id>.out.

Per maze a cheap policy (exact open-cell share, Manhattan distance, a
long-wall-run scan) picks the search that wins for that shape:
- bitset BFS over Python ints (one level per bigint shift/or) when the maze
  is open enough that the path should stay near the Manhattan distance,
  with a level cap and a thin-frontier probe so long corridors in either
  orientation never blow up;
- bidirectional BFS (expand the smaller frontier) as insurance for
  percolation / no-path / interior-endpoint mazes, and after a bitset cap;
- plain unidirectional level BFS over a padded bytearray otherwise
  (perfect mazes, serpentines), which measured fastest there.
Grids keep stride = cols+1 with the newline column turned into a wall, so
moves never wrap a row edge; a padded wall row top and bottom stops
negative-index wraps. An isolated S or E answers -1 immediately.
"""
T_BIT = bytes.maketrans(b'#\n.SE', b'00111')
T_WALL = bytes.maketrans(b'\n', b'#')

def _uni(m, st, s, e):
    g = bytearray(b'#' * st + m.translate(T_WALL) + b'#' * st)
    s += st; e += st
    g[s] = 35
    frontier = [s]; d = 0
    while frontier:
        d += 1
        nxt = []; ap = nxt.append
        for x in frontier:
            n = x - 1
            if g[n] != 35:
                if n == e: return d
                g[n] = 35; ap(n)
            n = x + 1
            if g[n] != 35:
                if n == e: return d
                g[n] = 35; ap(n)
            n = x - st
            if g[n] != 35:
                if n == e: return d
                g[n] = 35; ap(n)
            n = x + st
            if g[n] != 35:
                if n == e: return d
                g[n] = 35; ap(n)
        frontier = nxt
    return -1

def _bi(m, st, s, e):
    g = bytearray(b'#' * st + m.translate(T_WALL) + b'#' * st)
    s += st; e += st
    dist = [-1] * len(g)
    g[s] = 1; g[e] = 2; dist[s] = 0; dist[e] = 0
    fa = [s]; fb = [e]; da = 0; db = 0; best = -1
    while fa and fb:
        if best >= 0 and da + db + 1 >= best:
            return best
        if len(fa) <= len(fb):
            da += 1; frontier = fa; own = 1; opp = 2; dcur = da; is_a = True
        else:
            db += 1; frontier = fb; own = 2; opp = 1; dcur = db; is_a = False
        nxt = []; ap = nxt.append
        for x in frontier:
            n = x - 1; v = g[n]
            if v == 46: g[n] = own; dist[n] = dcur; ap(n)
            elif v == opp:
                c = dcur + dist[n]
                if best < 0 or c < best: best = c
            n = x + 1; v = g[n]
            if v == 46: g[n] = own; dist[n] = dcur; ap(n)
            elif v == opp:
                c = dcur + dist[n]
                if best < 0 or c < best: best = c
            n = x - st; v = g[n]
            if v == 46: g[n] = own; dist[n] = dcur; ap(n)
            elif v == opp:
                c = dcur + dist[n]
                if best < 0 or c < best: best = c
            n = x + st; v = g[n]
            if v == 46: g[n] = own; dist[n] = dcur; ap(n)
            elif v == opp:
                c = dcur + dist[n]
                if best < 0 or c < best: best = c
        if is_a: fa = nxt
        else: fb = nxt
    return best

def _bit(m, st, s, e, cap):
    # Returns the distance, -1 if unreachable, None if the level cap was hit
    # (path far beyond Manhattan: caller falls back to bidirectional BFS),
    # or -2 if the frontier stays thin (a corridor maze in either
    # orientation, where bigint levels cost far more than cell BFS:
    # caller falls back to unidirectional BFS).  In open/random mazes the
    # frontier grows roughly linearly with depth early on, so a frontier
    # narrower than d/3 at depth 64/192 is a reliable corridor signal;
    # the depth-384 probe uses d/6 because a healthy wavefront in a
    # bounded grid legitimately shrinks once past halfway to the target.
    remaining = int(m.translate(T_BIT), 2)
    L = len(m)
    frontier = 1 << (L - 1 - s)
    ebit = 1 << (L - 1 - e)
    remaining ^= frontier
    d = 0
    while frontier:
        if frontier & ebit:
            return d
        if d >= cap:
            return None
        if d in (64, 192) and frontier.bit_count() * 3 < d:
            return -2
        if d == 384 and frontier.bit_count() * 6 < d:
            return -2
        frontier = ((frontier << 1) | (frontier >> 1) | (frontier << st) | (frontier >> st)) & remaining
        remaining ^= frontier
        d += 1
    return -1

def solve(m):
    if not m.endswith(b'\n'):
        m += b'\n'
    st = m.find(b'\n') + 1
    s = m.find(b'S'); e = m.find(b'E')
    # isolated endpoint -> -1 without building anything
    for p in (s, e):
        c = p % st
        if (c == 0 or m[p-1] == 35) and (c == st - 2 or m[p+1] == 35) \
           and (p < st or m[p-st] == 35) and (p + st >= len(m) or m[p+st] == 35):
            # careful: c==st-2 means last column (st-1 is newline); also single column st=2,c=0=st-2
            return -1
    n = len(m)
    rows = n // st; cols = st - 1
    if n < 3000 or rows <= 2 or cols <= 2:
        return _uni(m, st, s, e)
    manh = abs(s // st - e // st) + abs(s % st - e % st)
    # Exact open-cell share: bytes.count is a C scan (~0.1 ms even at
    # 400k cells), cheap enough that sampling error near the policy
    # thresholds below is not worth taking.
    open_share = 1 - m.count(35) / n - 1 / st
    # Bitset cost grows with levels x grid bits, cell BFS with open cells;
    # measured crossover is near manh ~= 1700 * open_share (bitset roughly
    # halves unidirectional time well below it, ties at it).
    if open_share >= 0.64 and manh <= 1700 * open_share:
        # A long interior wall run means serpentine/spiral/room walls:
        # the path can dwarf Manhattan while bigint levels stay pricey,
        # so skip bitset there (border rows excluded: a walled frame
        # around an open interior is still bitset-friendly).  Vertical
        # corridors have no horizontal run; _bit's thin-frontier probe
        # catches those and hands back to unidirectional BFS.
        if b'#' * 32 not in m[st:-st]:
            r = _bit(m, st, s, e, manh + manh // 2 + 60)
            if r is None:
                return _bi(m, st, s, e)  # path >> Manhattan or none: bidirectional insurance
            if r != -2:
                return r
            # Thin frontier: a corridor maze (long open runs) is fastest
            # unidirectional, but a percolation maze (short runs, path may
            # not exist) is where bidirectional insurance pays off.
            chunk = m[n // 2:n // 2 + 16384]
            runs = chunk.count(b'#.') * n / len(chunk) + rows
            if open_share * n <= 6 * runs:
                return _bi(m, st, s, e)
            return _uni(m, st, s, e)
    if open_share >= 0.64:
        return _uni(m, st, s, e)  # open grid / long corridors: unidirectional wins
    # bidirectional when percolation/no-path insurance or interior endpoints
    if open_share >= 0.58:
        return _bi(m, st, s, e)
    sr, sc = s // st, s % st; er, ec = e // st, e % st
    if min(sr, rows-1-sr, sc, cols-1-sc) > 3 and min(er, rows-1-er, ec, cols-1-ec) > 3:
        return _bi(m, st, s, e)
    return _uni(m, st, s, e)


def main():
    import os
    name = os.listdir('/input')[0]
    with open('/input/' + name, 'rb') as f:
        data = f.read()
    parts = data.split(b'\n\n')
    if parts and parts[-1] in (b'', b'\n'):
        parts.pop()
    answers = [str(solve(m)) for m in parts]
    os.makedirs('/output', exist_ok=True)
    out = name[:-3] + '.out' if name.endswith('.in') else name + '.out'
    with open('/output/' + out, 'w') as f:
        f.write('\n'.join(answers) + '\n')


if __name__ == '__main__':
    main()
