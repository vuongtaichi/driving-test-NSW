"""Generate the step-by-step parking SVGs in images-skills/.

Top-down view, metres. Traffic travels left -> right on the left side of the road,
so the kerb / parking bays are at the TOP (small y). SVG y points down.
Car poses come from a kinematic bicycle model (rear-axle reference), so the drawn
paths are what a real car of this size does at full lock - not hand-drawn curves.

Run:  python tools/make-parking-figures.py      (writes images-skills/*.svg and
      asserts no step's car body overlaps a parked car or the kerb)
"""
import math
import os

OUT = os.path.join(os.path.dirname(__file__), '..', 'images-skills')
S = 40                     # px per metre
L = 2.7                    # wheelbase
REAR_OH, FRONT_OH = 0.9, 0.9
W = 1.8
FULL = math.atan(L / 3.5)  # full lock: rear-axle turn radius 3.5 m (~10 m kerb-to-kerb turning circle, typical small car)
CAR_LEN = REAR_OH + L + FRONT_OH

YELLOW, INK, PARKED = '#ffc400', '#1f2937', '#aab2bf'
PATH, ROAD, KERB, FOOT, LINE = '#e11d48', '#eceff3', '#8a9099', '#ddd6c6', '#ffffff'


# ---------------------------------------------------------------- kinematics
class Pose:
    def __init__(self, x, y, th, steer=0.0):
        self.x, self.y, self.th, self.steer = x, y, th, steer

    def copy(self, **kw):
        p = Pose(self.x, self.y, self.th, self.steer)
        for k, v in kw.items():
            setattr(p, k, v)
        return p

    def centre(self):
        d = L / 2 + (FRONT_OH - REAR_OH) / 2
        return self.x + d * math.cos(self.th), self.y + d * math.sin(self.th)

    def corners(self):
        c, s = math.cos(self.th), math.sin(self.th)
        pts = []
        for a, b in ((-REAR_OH, -W / 2), (L + FRONT_OH, -W / 2), (L + FRONT_OH, W / 2), (-REAR_OH, W / 2)):
            pts.append((self.x + a * c - b * s, self.y + a * s + b * c))
        return pts


def drive(p, dist, steer, until=None, ds=0.02, log=None):
    """Move p by signed distance (negative = reverse). steer > 0 = left lock.
    In y-down coords a left turn going forward DEcreases heading."""
    p = p.copy(steer=steer)
    trail = [p.centre()]
    n = int(abs(dist) / ds)
    v = ds if dist > 0 else -ds
    for _ in range(n):
        p.x += v * math.cos(p.th)
        p.y += v * math.sin(p.th)
        p.th -= v / L * math.tan(steer)
        trail.append(p.centre())
        if log is not None:
            log.append(p.copy())
        if until and until(p):
            break
    return p, trail


# ---------------------------------------------------------------- collision check
def _inside(pt, rect, margin=0.0):
    x0, y0, x1, y1 = rect
    return x0 - margin < pt[0] < x1 + margin and y0 - margin < pt[1] < y1 + margin


def outline(p, step=0.1):
    cs = p.corners()
    pts = []
    for i in range(4):
        a, b = cs[i], cs[(i + 1) % 4]
        n = max(1, int(math.dist(a, b) / step))
        pts += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)]
    return pts


def check(name, poses, rects, kerb_y=None, margin=0.0):
    for p in poses:
        for pt in outline(p):
            for r in rects:
                assert not _inside(pt, r, margin), f'{name}: car body hits obstacle {r} at {pt}'
            if kerb_y is not None:
                assert pt[1] > kerb_y, f'{name}: car body over the kerb at {pt}'


# ---------------------------------------------------------------- drawing
def px(v):
    return f'{v * S:.1f}'


def car_svg(p, fill=YELLOW, opacity=1.0, signal=None, label=None):
    pts = ' '.join(f'{px(x)},{px(y)}' for x, y in p.corners())
    deg = math.degrees(p.th)
    out = [f'<g opacity="{opacity}">',
           f'<polygon points="{pts}" fill="{fill}" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>']
    # windscreen + rear window, drawn in the car's own frame
    out.append(f'<g transform="translate({px(p.x)},{px(p.y)}) rotate({deg:.2f})">')
    out.append(f'<rect x="{px(L - 0.35)}" y="{px(-0.72)}" width="{px(0.5)}" height="{px(1.44)}" rx="4" fill="{INK}" opacity="0.75"/>')
    out.append(f'<rect x="{px(-0.55)}" y="{px(-0.66)}" width="{px(0.3)}" height="{px(1.32)}" rx="3" fill="{INK}" opacity="0.45"/>')
    for ax, st in ((0, 0), (L, -math.degrees(p.steer))):
        for side in (-1, 1):
            cy = side * (W / 2 - 0.12)
            out.append(f'<rect x="{px(-0.33)}" y="{px(-0.11)}" width="{px(0.66)}" height="{px(0.22)}" rx="2" fill="{INK}" '
                       f'transform="translate({px(ax)},{px(cy)}) rotate({st:.1f})"/>')
    if signal:  # amber indicators on the signalled side, front and rear
        side = -1 if signal == 'left' else 1
        for ax in (-REAR_OH + 0.12, L + FRONT_OH - 0.12):
            out.append(f'<circle cx="{px(ax)}" cy="{px(side * (W / 2 - 0.1))}" r="5" fill="#ff8a00" stroke="{INK}" stroke-width="1"/>')
    out.append('</g>')
    if label:
        cx, cy = p.centre()
        out.append(f'<text x="{px(cx)}" y="{px(cy) }" dy="5" text-anchor="middle" font-size="14" font-weight="700" fill="{INK}">{label}</text>')
    out.append('</g>')
    return '\n'.join(out)


def parked_svg(x0, y0, x1, y1):
    return (f'<rect x="{px(x0)}" y="{px(y0)}" width="{px(x1 - x0)}" height="{px(y1 - y0)}" rx="8" '
            f'fill="{PARKED}" stroke="#6b7280" stroke-width="1.5"/>')


def path_svg(trail):
    if len(trail) < 2:
        return ''
    d = 'M' + ' L'.join(f'{px(x)},{px(y)}' for x, y in trail[::3] + [trail[-1]])
    return (f'<path d="{d}" fill="none" stroke="{PATH}" stroke-width="3" stroke-dasharray="7 5" '
            f'marker-end="url(#arrow)"/>')


def wheel_icon(x, y, steer_txt):
    """Small steering-wheel badge with the instruction text beside it."""
    return (f'<g transform="translate({x},{y})">'
            f'<circle r="13" fill="none" stroke="{INK}" stroke-width="3"/>'
            f'<circle r="3" fill="{INK}"/><path d="M-13,0 H13 M0,3 V13" stroke="{INK}" stroke-width="3"/>'
            f'<text x="22" y="5" font-size="15" font-weight="600" fill="{INK}">{steer_txt}</text></g>')


def figure(name, view, background, ghost, final, trail, step, text, signal=None, extra=''):
    x0, y0, x1, y1 = view
    w, h = (x1 - x0) * S, (y1 - y0) * S
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 * S:.0f} {y0 * S:.0f} {w:.0f} {h:.0f}" '
             f'width="{w:.0f}" height="{h:.0f}" font-family="Segoe UI, Arial, sans-serif">',
             f'<title>{text}</title>',
             f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
             f'<path d="M0,0 L10,5 L0,10 z" fill="{PATH}"/></marker></defs>',
             f'<rect x="{x0 * S:.0f}" y="{y0 * S:.0f}" width="{w:.0f}" height="{h:.0f}" fill="{ROAD}"/>',
             background]
    if ghost is not None:
        parts.append(car_svg(ghost, opacity=0.3))
    parts.append(path_svg(trail))
    parts.append(car_svg(final, signal=signal))
    parts.append(extra)
    parts.append('</svg>')
    with open(os.path.join(OUT, name + '.svg'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(parts))


def kerb_band(x0, x1, kerb_y, top):
    return (f'<rect x="{px(x0)}" y="{px(top)}" width="{px(x1 - x0)}" height="{px(kerb_y - top)}" fill="{FOOT}"/>'
            f'<rect x="{px(x0)}" y="{px(kerb_y - 0.15)}" width="{px(x1 - x0)}" height="{px(0.15)}" fill="{KERB}"/>'
            f'<text x="{px(x0 + 0.3)}" y="{px(top + 0.6)}" font-size="13" fill="#6b6255">Footpath / kerb</text>')


# ---------------------------------------------------------------- 1. reverse parallel park
def reverse_parallel():
    kerb = 0.0
    a_rear = 10.0                                   # car in front (A): rear bumper x
    A = (a_rear, kerb + 0.3, a_rear + CAR_LEN, kerb + 0.3 + W)
    gap = 0.8                                       # 0.5-1 m beside A
    y_lane = A[3] + gap + W / 2
    # stop with passenger door roughly in line with A's front wheel -> then
    # reverse until our rear wheel (axle) lines up with A's rear bumper
    p_stop = Pose(a_rear + REAR_OH + L + 0.4, y_lane, 0.0)
    p_turn = Pose(a_rear, y_lane, 0.0)
    target_y = kerb + 0.3 + W / 2                   # finish ~0.3 m off the kerb

    def run(straight):
        p1, t1 = drive(p_turn, -20, FULL, until=lambda q: q.th >= math.radians(45))
        p2, t2 = drive(p1, -straight, 0.0)
        p3, t3 = drive(p2, -20, -FULL, until=lambda q: q.th <= 0)
        return p1, t1, p2, t2, p3, t3

    lo, hi = 0.0, 4.0                               # bisect the straight leg for the target kerb gap
    for _ in range(40):
        mid = (lo + hi) / 2
        if run(mid)[4].y < target_y:
            hi = mid
        else:
            lo = mid
    p1, t1, p2, t2, p3, t3 = run(lo)
    p3.th = 0.0
    p4, t4 = drive(p3, 0.6, 0.0)                    # small move forward to centre
    behind_front = p3.x - REAR_OH - 1.0             # car B 1 m behind our lowest point
    B = (behind_front - CAR_LEN, kerb + 0.3, behind_front, kerb + 0.3 + W)
    rects = [A, B]
    allp = []
    q, _ = drive(p_turn, -20, FULL, until=lambda r: r.th >= math.radians(45), log=allp)
    q, _ = drive(q, -lo, 0.0, log=allp)
    drive(q, -20, -FULL, until=lambda r: r.th <= 0, log=allp)
    check('parallel', [p_stop, p_turn, p1, p2, p3, p4] + allp[::5], rects, kerb_y=kerb)
    reversed_past = a_rear - (p3.x - REAR_OH)
    assert reversed_past < 7, f'parallel: reversed {reversed_past:.1f} m past car A (test limit 7 m)'
    print(f'parallel: kerb gap {p4.y - W / 2 - kerb:.2f} m, gap to A {A[0] - (p4.x + L + FRONT_OH):.2f} m, '
          f'gap to B {(p4.x - REAR_OH) - B[2]:.2f} m, reversed {reversed_past:.1f} m past A rear')

    view = (B[0] - 0.5, -1.6, p_stop.x + L + FRONT_OH + 1.0, y_lane + 2.6)
    bg = kerb_band(view[0], view[2], kerb, view[1]) + parked_svg(*A) + parked_svg(*B)
    bg += f'<text x="{px((A[0] + A[2]) / 2)}" y="{px((A[1] + A[3]) / 2)}" dy="5" text-anchor="middle" font-size="14" fill="#374151">Car A</text>'
    bg += f'<text x="{px((B[0] + B[2]) / 2)}" y="{px((B[1] + B[3]) / 2)}" dy="5" text-anchor="middle" font-size="14" fill="#374151">Car B</text>'
    approach, ta = drive(Pose(p_stop.x - 7, y_lane, 0), 7, 0.0)
    _, t_back = drive(p_stop, -(p_stop.x - p_turn.x), 0.0)
    xr = f'<line x1="{px(a_rear)}" y1="{px(A[1] - 0.2)}" x2="{px(a_rear)}" y2="{px(y_lane + 1.2)}" stroke="{INK}" stroke-width="1.5" stroke-dasharray="4 4"/>'
    figure('parallel-1', view, bg, Pose(p_stop.x - 7, y_lane, 0), p_stop, ta, 1,
           'Signal left, stop beside car A, 0.5–1 m away', signal='left')
    figure('parallel-2', view, bg + xr, p_stop, p_turn, t_back, 2,
           'Reverse straight until your rear wheel lines up with A’s rear bumper', signal='left')
    figure('parallel-3', view, bg, p_turn, p1, t1, 3, 'Full left lock, reverse slowly to about 45°', signal='left',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Full left'))
    figure('parallel-4', view, bg, p1, p2, t2, 4, 'Straighten the wheel, reverse towards the kerb',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Straight'))
    figure('parallel-5', view, bg, p2, p3, t3, 5, 'Full right lock, reverse until parallel to the kerb',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Full right'))
    figure('parallel-6', view, bg, p3.copy(steer=0), p4, t4, 6, 'Straighten, move forward to centre; Park + handbrake')


# ---------------------------------------------------------------- bay helpers
BAY_W, BAY_D = 2.6, 5.4


def bay_lines(x_left, n, kerb, angle_deg=90.0):
    """n bays starting at x_left along the kerb, lines at angle_deg to the kerb."""
    out = []
    dx = BAY_D / math.tan(math.radians(angle_deg)) if angle_deg != 90 else 0.0
    span = BAY_W / math.sin(math.radians(angle_deg))
    for i in range(n + 1):
        xa = x_left + i * span
        out.append(f'<line x1="{px(xa)}" y1="{px(kerb)}" x2="{px(xa - dx)}" y2="{px(kerb + BAY_D)}" stroke="{LINE}" stroke-width="4"/>')
    return '<rect x="-9999" y="0" width="0" height="0"/>' + ''.join(out)


def bay_car(x_left, i, kerb, angle_deg=90.0):
    """Axis-aligned bounding box of a car parked in bay i (only used for 90° bays)."""
    cx = x_left + (i + 0.5) * BAY_W
    return (cx - W / 2, kerb + 0.3, cx + W / 2, kerb + 0.3 + CAR_LEN)


def solve_x(make, target, lo, hi, key):
    for _ in range(50):
        mid = (lo + hi) / 2
        if key(make(mid)) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ---------------------------------------------------------------- 2. forward 90° bay park
def forward_90():
    kerb = 0.0
    xl, n, target = 0.0, 5, 2                       # park in the middle bay (index 2)
    rects = [bay_car(xl, i, kerb) for i in range(n) if i != target]
    bay_cx = xl + (target + 0.5) * BAY_W
    half = W / 2

    def attempt(y_lane):
        def make(xt):
            p0 = Pose(xt, y_lane, 0.0)
            p1, t1 = drive(p0, 20, FULL, until=lambda q: q.th <= -math.pi / 2)
            p1.th = -math.pi / 2
            return p0, p1, t1
        xt = solve_x(make, bay_cx, -10, 20, key=lambda r: r[1].x)
        p0, p1, t1 = make(xt)
        log = []
        drive(p0, 20, FULL, until=lambda q: q.th <= -math.pi / 2, log=log)
        check('forward-90', [p0, p1] + log[::5], rects, kerb_y=kerb, margin=0.3)
        return xt, p0, p1, t1

    for k in range(0, 80):
        y_lane = kerb + BAY_D + 0.3 + W / 2 + k * 0.1   # gap from the parked cars' fronts
        try:
            xt, p0, p1, t1 = attempt(y_lane)
            break
        except AssertionError:
            continue
    side_gap = y_lane - W / 2 - (kerb + 0.3 + CAR_LEN)
    stop_y = kerb + 0.3 + L + FRONT_OH              # front 0.3 m off the kerb, rear axle here
    p2, t2 = drive(p1, p1.y - stop_y, 0.0)
    p2 = p2.copy(steer=0)
    check('forward-90', [p2], rects, kerb_y=kerb)
    # leaving: reverse straight until the front is clear of the neighbours, then
    # reverse with left lock so the nose ends up pointing along the aisle
    log = []
    p3, t3 = drive(p2, -(CAR_LEN - 0.6), 0.0, log=log)
    p4, t4 = drive(p3, -20, FULL, until=lambda q: q.th >= 0, log=log)
    p4 = p4.copy(steer=0)
    check('forward-90 leave', log[::5], rects, kerb_y=kerb)
    print(f'forward-90: needs {side_gap:.1f} m from the parked car fronts; start turning when rear axle at x={xt:.2f} (bay centre {bay_cx:.2f}), finished {p2.x - bay_cx:+.2f} m off centre')

    view = (xl - 3.0, -1.6, xl + n * BAY_W + 6.0, y_lane + 2.6)
    bg = kerb_band(view[0], view[2], kerb, view[1]) + bay_lines(xl, n, kerb) + ''.join(parked_svg(*r) for r in rects)
    ap, ta = drive(Pose(xt - 6, y_lane, 0), 6, 0.0)
    figure('forward90-1', view, bg, Pose(xt - 6, y_lane, 0), p0, ta, 1,
           'Mirrors, signal left, slow right down; keep a wide gap', signal='left')
    figure('forward90-2', view, bg, p0, p1, t1, 2, 'Check the inside corner, full left lock, creep in', signal='left',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Full left'))
    figure('forward90-3', view, bg, p1, p2, t2, 3, 'Straighten, stop centred, ≤300 mm from the kerb',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Straight'))
    figure('forward90-4', view, bg, p2, p4, t3 + t4, 4, 'Leaving: reverse straight, then left lock until you face along the aisle',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Full left'))


# ---------------------------------------------------------------- 3. reverse 90° bay park
def reverse_90():
    kerb = 0.0
    xl, n, target = 0.0, 5, 2
    rects = [bay_car(xl, i, kerb) for i in range(n) if i != target]
    bay_cx = xl + (target + 0.5) * BAY_W
    y_lane = kerb + BAY_D + 1.0 + W / 2             # ~1 m from the parked cars' fronts

    def make(xt):
        p0 = Pose(xt, y_lane, 0.0)
        p1, t1 = drive(p0, -20, FULL, until=lambda q: q.th >= math.pi / 2)
        p1.th = math.pi / 2
        return p0, p1, t1

    xt = solve_x(make, bay_cx, bay_cx - 5, bay_cx + 15, key=lambda r: r[1].x)
    p0, p1, t1 = make(xt)
    stop_y = kerb + 0.3 + REAR_OH                   # rear 0.3 m off the kerb/wheel stop
    p2, t2 = drive(p1, -(p1.y - stop_y), 0.0)
    p2 = p2.copy(steer=0)
    log = []
    drive(p0, -20, FULL, until=lambda q: q.th >= math.pi / 2, log=log)
    check('reverse-90', [p0, p1, p2] + log[::5], rects, kerb_y=kerb)
    past = (xt - REAR_OH) - (xl + (target + 1) * BAY_W)
    print(f'reverse-90: stop with rear bumper {past:.2f} m past the far line of the bay '
          f'({past / BAY_W:.1f} bay widths), finished {p2.x - bay_cx:+.2f} m off centre')

    view = (xl - 3.0, -1.6, xl + n * BAY_W + 8.0, y_lane + 2.4)
    bg = kerb_band(view[0], view[2], kerb, view[1]) + bay_lines(xl, n, kerb) + ''.join(parked_svg(*r) for r in rects)
    ap, ta = drive(Pose(xt - 9, y_lane, 0), 9, 0.0)
    figure('reverse90-1', view, bg, Pose(xt - 9, y_lane, 0), p0, ta, 1,
           'Signal, drive past the bay, stop about 1 m from the parked cars', signal='left')
    figure('reverse90-2', view, bg, p0, p1, t1, 2, 'Look all round, full left lock, reverse slowly',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Full left'))
    figure('reverse90-3', view, bg, p1, p2, t2, 3, 'Straighten when parallel to the lines, reverse in, secure',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Straight'))


# ---------------------------------------------------------------- 4. 45° angle park (front to kerb)
def angle_45():
    kerb = 0.0
    ang = math.radians(45)
    span = BAY_W / math.sin(ang)                    # bay width measured along the kerb
    xl, n, target = 0.0, 5, 2
    y_lane = kerb + BAY_D * math.sin(ang) + 2.5
    # bay axis points up-right (heading -45°); centre line of bay i passes through
    # the kerb at x = xl + (i + 0.5) * span
    def bay_axis_x_at_kerb(i):
        return xl + (i + 0.5) * span

    def parked_pose(i):
        # step back along the bay axis until the front corner nearest the kerb is 0.3 m off it
        back = (0.3 + (W / 2) * math.cos(ang)) / math.sin(ang)
        fx = bay_axis_x_at_kerb(i) - back * math.cos(ang)
        fy = kerb + back * math.sin(ang)
        d = L + FRONT_OH
        return Pose(fx - d * math.cos(-ang), fy - d * math.sin(-ang), -ang)

    others = [parked_pose(i) for i in range(n) if i != target]

    def make(xt):
        p0 = Pose(xt, y_lane, 0.0)
        p1, t1 = drive(p0, 20, FULL, until=lambda q: q.th <= -ang)
        p1.th = -ang
        return p0, p1, t1

    # choose the turn point so the car ends on the bay's centre line
    goal = parked_pose(target)
    def offset(r):
        p = r[1]  # signed distance of rear axle from the bay centre line (normal to axis)
        return (p.x - goal.x) * math.sin(ang) + (p.y - goal.y) * math.cos(ang)
    xt = solve_x(make, 0.0, -10, 20, key=offset)
    p0, p1, t1 = make(xt)
    dist = math.hypot(goal.x - p1.x, goal.y - p1.y)
    p2, t2 = drive(p1, dist, 0.0)
    p2 = p2.copy(steer=0)

    # collision check against the neighbours' oriented bodies (sample their outlines)
    log = []
    drive(p0, 20, FULL, until=lambda r: r.th <= -ang, log=log)
    drive(p1, dist, 0.0, log=log)
    for q in [p0, p1, p2] + log[::5]:
        for o in others:
            c, s = math.cos(-o.th), math.sin(-o.th)
            for pt in outline(q):
                dx, dy = pt[0] - o.x, pt[1] - o.y
                a, b = dx * c - dy * s, dx * s + dy * c
                assert not (-REAR_OH < a < L + FRONT_OH and -W / 2 < b < W / 2), f'angle-45 hits a parked car at {pt}'
            assert all(pt[1] > kerb for pt in outline(q)), 'angle-45 over kerb'
    print(f'angle-45: turn starts at rear axle x={xt:.2f}; finished {offset((None, p2)):+.2f} m off the bay centre line')

    view = (xl - 6.0, -1.6, xl + n * span + 4.0, y_lane + 2.4)
    lines = []
    for i in range(n + 1):
        xa = xl + i * span
        lines.append(f'<line x1="{px(xa)}" y1="{px(kerb)}" x2="{px(xa - BAY_D * math.cos(ang))}" y2="{px(kerb + BAY_D * math.sin(ang))}" stroke="{LINE}" stroke-width="4"/>')
    bg = kerb_band(view[0], view[2], kerb, view[1]) + ''.join(lines) + ''.join(car_svg(o, fill=PARKED) for o in others)
    ap, ta = drive(Pose(xt - 7, y_lane, 0), 7, 0.0)
    figure('angle45-1', view, bg, Pose(xt - 7, y_lane, 0), p0, ta, 1,
           'Check the sign; mirrors, signal left, slow down, leave side room', signal='left')
    figure('angle45-2', view, bg, p0, p1, t1, 2, 'Turn in when lined up with the bay', signal='left',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Left lock'))
    figure('angle45-3', view, bg, p1, p2, t2, 3, 'Straighten, stop inside the lines, not overhanging',
           extra=wheel_icon(view[2] * S - 150, view[3] * S - 26, 'Straight'))


# ---------------------------------------------------------------- 5. hill parking (wheel direction)
def hill():
    kerb = 0.0
    view = (-1.5, -1.6, 9.0, 4.4)
    for step, (name, kerbed, uphill, steer, text) in enumerate((
            ('hill-uphill-kerb', True, True, -FULL, 'Uphill, kerb: wheels turned away from the kerb (right)'),
            ('hill-downhill-kerb', True, False, FULL, 'Downhill, kerb: wheels turned towards the kerb (left)'),
            ('hill-no-kerb', False, True, FULL, 'No kerb: wheels towards the roadside (left)')), 1):
        p = Pose(2.0, kerb + 0.3 + W / 2, 0.0, steer)
        if kerbed:
            bg = kerb_band(view[0], view[2], kerb, view[1])
        else:
            bg = (f'<rect x="{px(view[0])}" y="{px(view[1])}" width="{px(view[2] - view[0])}" height="{px(kerb - view[1])}" fill="#c9d8b6"/>'
                  f'<text x="{px(view[0] + 0.3)}" y="{px(view[1] + 0.6)}" font-size="13" fill="#4d5b3a">Grass / gravel verge (no kerb)</text>')
        ax0, ax1 = (5.6, 8.4) if uphill else (8.4, 5.6)      # blue arrow points up the slope
        bg += (f'<defs><marker id="up" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto">'
               f'<path d="M0,0 L10,5 L0,10 z" fill="#2563eb"/></marker></defs>'
               f'<line x1="{px(ax0)}" y1="{px(3.5)}" x2="{px(ax1)}" y2="{px(3.5)}" stroke="#2563eb" stroke-width="4" marker-end="url(#up)"/>'
               f'<text x="{px(7.0)}" y="{3.5 * S - 10:.0f}" text-anchor="middle" font-size="14" font-weight="600" fill="#2563eb">uphill</text>')
        # if the brakes failed it would roll backwards facing uphill, forwards facing downhill;
        # trace the front wheel on the kerb side to show where it goes
        log = []
        drive(p, -1.2 if uphill else 1.2, steer, log=log)
        def front_left(q):
            c, s_ = math.cos(q.th), math.sin(q.th)
            return (q.x + L * c + (W / 2) * s_, q.y + L * s_ - (W / 2) * c)
        if kerbed:
            tr = [front_left(p)] + [front_left(q) for q in log]
        else:  # no kerb, rolling backwards: the rear (leading end) heads off the road
            tr = [(p.x, p.y)] + [(q.x, q.y) for q in log]
        print(f'{name}: traced point moves {tr[0][1] - min(y for _, y in tr):+.2f} m towards the kerb/verge over a 1.2 m roll')
        figure(name, view, bg, None, p, [], step, text,
               extra=f'<g opacity="0.8">{path_svg(tr)}</g>'
                     f'<text x="{px(tr[-1][0] - (0 if kerbed else 0.3))}" y="{px(tr[-1][1] - (0.35 if kerbed else -0.1))}" text-anchor="{'middle' if kerbed else 'end'}" font-size="14" font-weight="600" fill="{PATH}">if it rolls</text>')


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    reverse_parallel()
    forward_90()
    reverse_90()
    angle_45()
    hill()
