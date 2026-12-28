"""Recompute the eight original Korean problems independently of the answer key."""
from fractions import Fraction as F
from itertools import combinations, permutations, product
from pathlib import Path
import json
import re


def only(predictions):
    answers = [i for i, valid in enumerate(predictions, 1) if valid]
    assert len(answers) == 1, answers
    return answers[0]


def g1():
    rates = [F(867 + 32 + extra, 1200) for extra in range(111)]
    need = F(960, 1200) + F(4, 100)
    assert (min(rates), max(rates)) == (F(899, 1200), F(1009, 1200))
    assert [i for i, rate in enumerate(rates) if rate >= need] == [109, 110]
    print("G1", float(min(rates) * 100), float(max(rates) * 100), "minimum 109")


def g2():
    # Partition the two disjoint populations into A-only, B-only, both, neither.
    def counts(n, a, b):
        for both in range(n + 1):
            cells = a - both, b - both, both, n - a - b + both
            if min(cells) >= 0:
                yield cells

    late = list(counts(120, 78, 64))
    ontime = list(counts(880, 12, 5))
    totals = []
    for good, bad in product(late, ontime):
        assert good[1] + good[3] + bad[0] + bad[2] == 54
        assert good[0] + good[3] + bad[1] + bad[2] == 61
        total = good[3] + sum(bad[:3])
        assert (total <= 50) == (good[2] - bad[2] <= 55)
        totals.append(total)
    assert set(totals) == set(range(12, 60))
    print("G2", len(totals), "admissible overlap pairs, 12–59 late")


def g3():
    possibilities = []
    for x, s, e, a, b, h, u, g in product((False, True), repeat=8):
        # selected, standard, exception, referral, contribution, account, urgent, guarantee
        if not all([not x or s or e, not e or g, not (s and u) or g,
                    not g or not a, a or b, not b or h, not (x and h) or u]):
            continue
        possibilities.append((not (a and u), not (x and g) or e, not (x and s and e),
                              not x or u == b, not (s and a and not u) or x))
    assert len(possibilities) == 24
    return only(map(all, zip(*possibilities)))


def g4():
    # All inequalities are linear. Check every boundary and each open interval.
    breaks = [-2, -1, 0, 2, 3, 4]
    points = [-3, 5, *breaks, *(F(l + r, 2) for l, r in zip(breaks, breaks[1:]))]
    evidence = [[] for _ in range(5)]
    for g in points:
        a, b = 3-g, 5-g
        c = 10 - g - a - b
        predicates = [0 < a <= 5, abs(g) <= 2, 2 < b < 7, 2 <= a+b < 10, g > 0 and c <= 6]
        for outcomes, holds in zip(evidence, predicates):
            if holds:
                outcomes.append(a > 0 and c > 0)
    assert all(evidence)
    return only(map(all, evidence))


def g5():
    possibilities = []
    for a, b, c, d, e, f in permutations(range(1, 7)):
        if c-a < 2 or b+e != 7 or abs(d-f) == 1 or d >= c:
            continue
        if sum([b < d, f == a+1, e < c, abs(d-a) == 1]) != 3:
            continue
        possibilities.append([b >= d or c == 6, e <= c or b == 1, a >= b or e == b+1,
                              a != 3 or d == 2, a != 4 or e > c])
    assert len(possibilities) == 6
    return only(map(all, zip(*possibilities)))


def g6():
    prior = F(810+60, 900+100)
    observed = F(570+280-14, 600+400-20)
    regular, special = F(570, 600), F(280-14, 400-20)
    standard = (900*regular + 100*special)/1000
    eligible = [n for n in range(1201) if ((1200-n)*regular + n*special)/1200 >= prior+F(1, 100)]
    # Tenths of one percentage point avoid floating-point comparisons.
    result = round(1000*(observed-prior)), round(1000*(standard-prior)), max(eligible)
    return only(result == opt for opt in [(-17,55,336), (-20,55,336), (-17,55,335),
                                          (-17,60,384), (-20,60,384)])


def g7():
    data = dict(A=(7,11,4), B=(5,8,8), C=(8,4,13), D=(4,7,6), E=(6,12,2), F=(5,3,9), G=(3,4,7))
    winners = []
    for penalty in [3, 0]:
        valid = []
        for p in combinations(data, 3):
            cost, normal, snow = map(sum, zip(*(data[k] for k in p)))
            if cost > 18 or len(set(p) & set('AB')) != 1 or set('DF') <= set(p):
                continue
            if 'C' in p and not set(p) & set('DG'):
                continue
            normal -= 4 if set('AE') <= set(p) else 0
            snow -= penalty if set('BG') <= set(p) else 0
            valid.append((-min(normal, snow), cost, ''.join(p)))
        assert len(valid) == 13 and min(valid)[0] == -19
        leaders = {row[2] for row in valid if row[0] == -19}
        assert leaders == {'ACG', 'BCD', 'BEF'} | ({'BDG'} if not penalty else set())
        winners.append(min(valid)[2])
    return only(tuple(winners) == opt for opt in [('ACG','BDG'), ('BCD','BCD'), ('BDG','BDG'),
                                                 ('BEF','BCD'), ('BEF','BDG')])


def g8():
    solutions = []
    for triple in range(141):
        ab, bc, ca = 42-triple, 35-triple, 31-triple
        a = 78-ab-ca-triple
        b = 70-ab-bc-triple
        c = 60-bc-ca-triple
        none = 140-sum([a,b,c,ab,bc,ca,triple])
        if min(a,b,c,ab,bc,ca) < 0 or not 17 <= none <= 24 or a > 25 or b < 11:
            continue
        solutions.append((triple, ab+bc+ca+2*triple))
    assert solutions == [(18,90), (19,89), (20,88)]
    needs = [n for _, n in solutions]
    bounds = min(needs), max(needs)
    return only(bounds == opt for opt in [(85,92), (88,89), (89,89), (88,90), (90,92)])


if __name__ == '__main__':
    cases = json.loads(Path(__file__).with_name('reason.json').read_text())['cases']
    assert [c['id'] for c in cases] == [f'G{i}' for i in range(1, 9)]
    for case, solve in zip(cases, (g1, g2, g3, g4, g5, g6, g7, g8), strict=True):
        assert len(case['rubric']) == 5
        result = solve()
        assert result == case['choice'], (case['id'], result)
        if result is not None:
            assert re.findall(r'^(\d)\)', case['prompt'], re.M) == list('12345')
            print(case['id'], 'unique answer', result)
