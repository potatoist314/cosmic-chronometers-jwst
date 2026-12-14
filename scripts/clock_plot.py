"""One vector age–redshift figure for the saved plot and the offline viewer."""

from functools import cache
from html import escape

from matplotlib.path import Path
from matplotlib.textpath import TextPath
from matplotlib.ticker import MaxNLocator

INK, MUTED, RULE = '#1c2024', '#4b535b', '#d9dcd6'
FIT, REFERENCE = '#3f5570', '#a83c3c'
LEFT, TOP, WIDTH, HEIGHT = 68, 100, 995, 380


@cache
def _math(label):
    """Typeset the fixed axis labels once, with no font dependency in the SVG."""
    path = TextPath((0, 0), label, size=16)
    command = {Path.MOVETO: 'M', Path.LINETO: 'L', Path.CURVE3: 'Q', Path.CURVE4: 'C'}
    parts = []
    for values, op in path.iter_segments(curves=True, simplify=False):
        parts.append('Z' if op == Path.CLOSEPOLY else command[op] + ' '.join(f'{x:.2f}' for x in values))
    return (f'<path transform="translate({-path.get_extents().width / 2:.2f} 0) scale(1 -1)" '
            f'd="{"".join(parts)}"><title>{escape(label)}</title></path>')


def _ticks(lo, hi, n):
    ticks = MaxNLocator(nbins=n, steps=[1, 2, 2.5, 5, 10]).tick_values(lo, hi)
    digits = len(f'{ticks[1] - ticks[0]:.10f}'.rstrip('0').partition('.')[2])
    return ticks, digits


def render_svg(series):
    """Render statistics as supplied. The reference curve already includes its offset."""
    points, curve = series['points'], series['curve']
    zmin, zmax = min(p['z'] for p in points), max(p['z'] for p in points)
    if zmin == zmax:
        zmin, zmax = max(0, zmin - 0.01), zmax + 0.01
    xticks, precision = _ticks(zmin, zmax, 8)
    zmin, zmax = xticks[0], xticks[-1]
    ages = [p[k] for p in points for k in ('age', 'lo', 'hi', 'universe') if p[k] is not None]
    ages.extend(c[k] for c in curve for k in ('fit', 'low', 'high', 'planck', 'universe') if c[k] is not None)
    ymin = min(0, min(ages))
    ymax = max(ages) + .04 * (max(ages) - ymin)
    yticks, decimals = _ticks(ymin, ymax, 7)

    def x(z):
        return WIDTH * (z - zmin) / (zmax - zmin)

    def y(t):
        return TOP + HEIGHT * (ymax - t) / (ymax - ymin)

    def coords(key, grid):
        return ' '.join(f'{x(c["z"]):.2f},{y(c[key]):.2f}' for c in grid)

    name = f'{series["survey"]}   {series["arm"]}'
    heading = escape(name if len(name) <= 49 else name[:30] + '…' + name[-18:])
    count = f'{len(points)} {"galaxy" if len(points) == 1 else "galaxies"}'
    description = f'{count}. Medians and 16–84% intervals.'
    if curve:
        slope = f'{series["slope"]:.3f}'.replace('-', '−')
        if series['se'] is not None:
            slope += f' ± {series["se"]:.3f}'
        band = series['se'] is not None and all(c['low'] is not None and c['high'] is not None for c in curve)
        offset = f'{curve[0]["planck"] - curve[0]["universe"]:+.2f}'.replace('-', '−')
        description += f' Fit C = {slope}. Planck18 C = 1 with offset {offset} Gyr.'

    out = [(f'<svg xmlns="http://www.w3.org/2000/svg" class="clock-plot" role="img" '
           f'viewBox="0 0 1090 561" width="1090" height="561" fill="{INK}" font-size="15" '
           f'font-family="Helvetica Neue,Arial,sans-serif" data-left="{LEFT}" data-width="{WIDTH}">'),
           f'<title>{escape(name)} stellar ages against redshift</title><desc>{description}</desc>',
           '<g class="standalone"><rect width="100%" height="100%" fill="white"/>',
           f'<text x="20" y="31" font-size="21">{heading}  /  {count}</text>',
           f'<path d="M28 51v20" stroke="{FIT}"/><circle cx="28" cy="61" r="3" fill="{FIT}"/>',
           '<text x="43" y="66">Galaxy medians, 16–84%</text>']
    if curve:
        if band:
            out.append(f'<rect x="263" y="55" width="36" height="12" fill="{FIT}" opacity=".22"/>')
            slope += '  (68% band)'
        out.extend([
            f'<path d="M263 61h36" stroke-width="3" stroke="{FIT}"/>',
            f'<text x="310" y="66">Fit <tspan font-style="italic">C</tspan> = {slope}</text>',
            f'<path d="M600 61h36" stroke-width="3" stroke="{REFERENCE}" stroke-dasharray="9 4"/>',
            f'<text x="645" y="66">Planck18 <tspan font-style="italic">C</tspan> = 1  ({offset} Gyr)</text>',
        ])
    out.extend([
        (f'<g class="universe" display="none"><path d="M884 61h35" stroke="{MUTED}" '
        'stroke-width="2" stroke-dasharray="3 4"/><text x="928" y="66">Cosmic age</text></g></g>'),
        f'<g class="ticks" fill="{MUTED}" font-size="14">',
    ])
    for tick in yticks:
        if ymin <= tick <= ymax:
            out.append(f'<text x="{LEFT-14}" y="{y(tick)+5:.2f}" text-anchor="end">{tick:.{decimals}f}</text>')
    for tick in xticks:
        out.append(f'<g class="xtick" data-x="{x(tick):.3f}" transform="translate({LEFT+x(tick):.2f} 0)">'
                   f'<path d="M0 480v5" stroke="currentColor"/>'
                   f'<text y="503" text-anchor="middle">{tick:.{max(2, precision)}f}</text></g>')
    out.extend([
        '</g>',
        f'<g class="xlabel" transform="translate({LEFT+WIDTH/2} 535)">{_math("Redshift, $z$")}</g>',
        f'<g transform="translate(17 290) rotate(-90)">{_math("Mass-weighted age, $T$ (Gyr)")}</g>',
        f'<g class="plotbox" transform="translate({LEFT} 0)">',
        f'<g class="grid" stroke="{RULE}">',
    ])
    for tick in yticks:
        if ymin <= tick <= ymax:
            out.append(f'<path d="M0 {y(tick):.2f}h{WIDTH}"/>')
    out.append(f'</g><g class="intervals" stroke="{FIT}" stroke-opacity=".26" stroke-width="1.2">')
    for i, p in enumerate(points):
        if p['lo'] is not None and p['hi'] is not None:
            out.append(f'<path data-interval="{i}" d="M{x(p["z"]):.2f} {y(p["lo"]):.2f}V{y(p["hi"]):.2f}"/>')
    out.append('</g>')
    if curve:
        if band:
            out.append(f'<polygon class="band" fill="{FIT}" opacity=".22" '
                       f'points="{coords("low", curve)} {coords("high", reversed(curve))}"/>')
        out.append('<g fill="none" stroke-width="3">')
        for key, color, dash in [('fit', FIT, ''), ('planck', REFERENCE, ' stroke-dasharray="10 5"')]:
            line = coords(key, curve)
            out.append(f'<polyline class="halo" stroke="white" stroke-width="5.5" points="{line}"/>'
                       f'<polyline class="{key}" stroke="{color}"{dash} points="{line}"/>')
        out.append(f'<polyline class="universe" display="none" stroke="{MUTED}" stroke-width="2" '
                   f'stroke-dasharray="3 4" points="{coords("universe", curve)}"/></g>')
    else:
        marker = x(points[0]["z"])
        out.append(f'<path class="universe" display="none" stroke="{MUTED}" stroke-width="2" '
                   f'stroke-dasharray="3 4" d="M{marker-35:.2f} {y(points[0]["universe"]):.2f}h70"/>')
    out.append(f'<g class="points" fill="{FIT}" fill-opacity=".65">')
    for i, p in enumerate(points):
        label = f'{escape(p["id"])}, z = {p["z"]:.5g}, T = {p["age"]:.2f} Gyr'
        if p['lo'] is not None and p['hi'] is not None:
            label += f' ({p["lo"]:.2f}–{p["hi"]:.2f} Gyr)'
        out.append(f'<g data-index="{i}" transform="translate({x(p["z"]):.2f} {y(p["age"]):.2f})">'
                   f'<title>{label}</title><circle r="3"/></g>')
    out.append('</g></g></svg>')
    return ''.join(out)
