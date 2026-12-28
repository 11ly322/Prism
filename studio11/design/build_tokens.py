"""Generate Qt and CSS design tokens from the OKLCH source of truth.

Usage: python design/build_tokens.py
QML cannot parse CSS oklch()/clamp(); this emits sRGB and fluid QML equivalents.
"""
from pathlib import Path
import json
import math

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / 'tokens.json').read_text('utf8'))


def clamp(value, low, high):
    return max(low, min(high, value))


def oklch_to_hex(light, chroma, hue):
    light /= 100.0
    a = chroma * math.cos(math.radians(hue))
    b = chroma * math.sin(math.radians(hue))
    l = (light + .3963377774 * a + .2158037573 * b) ** 3
    m = (light - .1055613458 * a - .0638541728 * b) ** 3
    s = (light - .0894841775 * a - 1.291485548 * b) ** 3
    linear = (
        4.0767416621 * l - 3.3077115913 * m + .2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s,
        -.0041960863 * l - .7034186147 * m + 1.707614701 * s,
    )

    def gamma(x):
        x = clamp(x, 0.0, 1.0)
        return 12.92 * x if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055

    return '#' + ''.join(f'{round(gamma(x) * 255):02x}' for x in linear)


def fluid(name):
    _default, low, slope, high = DATA['type'][name]
    return f'Math.max({low}, Math.min({high}, {low} + {slope} * (width / 100)))'


colors = DATA['color']
qml = ['// GENERATED from design/tokens.json — edit tokens.json and rebuild, not this file.',
       'import QtQuick', '', 'QtObject {',
       '    readonly property bool silver: !!studio.state.silver',
       '    readonly property real unit: Math.max(.88, Math.min(1.12, Screen.width / 1440))']
def camel(key):
    parts = key.replace('_', '-').split('-')
    return parts[0] + ''.join(p[:1].upper() + p[1:] for p in parts[1:])


for key in ['surface-canvas', 'surface-chrome', 'surface-panel', 'surface-field', 'surface-key', 'surface-hover',
            'ink-primary', 'ink-secondary', 'hairline', 'control-border', 'track', 'accent-copper',
            'accent-quiet', 'accent-ink', 'danger', 'success']:
    qml.append(f"    readonly property color {camel(key)}: !silver ? '{oklch_to_hex(*colors[key])}' : '{oklch_to_hex(*colors['silver-' + key])}'")
# Compatibility names used by the existing controls.
compat = {'base': 'surface-canvas', 'chrome': 'surface-chrome', 'panel': 'surface-panel', 'field': 'surface-field',
          'key': 'surface-key', 'hover': 'surface-hover', 'selected': 'accent-quiet', 'rule': 'hairline',
          'ink': 'ink-primary', 'muted': 'ink-secondary', 'accent': 'accent-copper'}
for alias, key in compat.items():
    qml.append(f'    readonly property color {alias}: {camel(key)}')
qml += ["    readonly property color lamp: danger", "    readonly property color border: controlBorder",
        f"    readonly property string fontUi: '{DATA['type']['font-ui']}'",
        f"    readonly property string fontDisplay: '{DATA['type']['font-display']}'",
        f"    readonly property string fontData: '{DATA['type']['font-data']}'",
        '    readonly property int radius: 8', '    readonly property int radiusPanel: 10', '    readonly property int radiusViewport: 12',
        '    readonly property int motionQuick: 100', '    readonly property int motionStandard: 140', '    readonly property int motionDrawer: 180',
        '    function typeSize(role, width) {']
for role in ['caption', 'ui', 'title', 'data']:
    qml.append(f"        if (role === '{role}') return {fluid(role)}")
qml += ['        return Math.max(12.5, Math.min(14, 11.75 + .16 * width / 100))', '    }', '}']
(ROOT.parent / 'LabPalette.qml').write_text('\n'.join(qml) + '\n', 'utf8')

css = ['/* GENERATED from Prism design/tokens.json. Do not hand-edit. */', ':root {']
for key, (light, chroma, hue) in colors.items():
    if key.startswith('silver-'):
        continue
    css.append(f'  --{key}: oklch({light}% {chroma} {hue});')
for role in ['caption', 'ui', 'title', 'data']:
    d, low, slope, high = DATA['type'][role]
    preferred = 10 + (d - 10) + slope * 0  # keep readable source values below
    # CSS clamp: minimum, preferred (vw + rem at 16px), maximum.
    mid = (low + high) / 2
    css.append(f'  --text-{role}: clamp({low}px, {mid}px + {slope}vw, {high}px);')
for i, space in enumerate(DATA['space']):
    css.append(f'  --space-{i}: {space}px;')
for key, value in DATA['radius'].items():
    css.append(f'  --radius-{key}: {value}px;')
for key, value in DATA['motion'].items():
    css.append(f'  --motion-{key}: {value}ms;')
css += ['  --font-ui: "Noto Sans SC", "IBM Plex Sans", "Microsoft YaHei UI", sans-serif;',
        '  --font-display: "IBM Plex Sans", "Noto Sans SC", sans-serif;',
        '  --font-data: "IBM Plex Mono", "Cascadia Mono", monospace;', '}']
css_path = ROOT.parent.parent / 'docs' / 'design-tokens.css'
if css_path.parent.is_dir():
    css_path.write_text('\n'.join(css) + '\n', 'utf8')
    print('Generated LabPalette.qml and docs/design-tokens.css')
else:
    (ROOT / 'design-tokens.css').write_text('\n'.join(css) + '\n', 'utf8')
    print('Generated LabPalette.qml and design/design-tokens.css')
