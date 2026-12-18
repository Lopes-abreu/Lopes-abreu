"""Add the same matte-black card used by the activity chart to Platane's SVG."""

import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from render_activity import ACCENT, BG, BORDER


NAMESPACE = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NAMESPACE)


def svg_element(name, **attributes):
    return ET.Element(f'{{{NAMESPACE}}}{name}', {key: str(value) for key, value in attributes.items()})


def style_snake(path):
    root = ET.parse(path).getroot()
    if root.find(f'{{{NAMESPACE}}}rect[@id="matte-background"]') is not None:
        return

    x, y, width, height = map(float, root.attrib['viewBox'].split())
    title_height = 24
    top = y - title_height
    height += title_height
    root.set('viewBox', f'{x:g} {top:g} {width:g} {height:g}')
    root.set('width', f'{width:g}')
    root.set('height', f'{height:g}')
    root.set('role', 'img')
    root.set('aria-labelledby', 'calendar-title')

    title = svg_element('title', id='calendar-title')
    title.text = 'Calendário de contribuições · 12 meses'
    backdrop = svg_element('rect', id='matte-background', x=x + .5, y=top + .5,
                           width=width - 1, height=height - 1, rx=7, fill=BG, stroke=BORDER)
    heading = svg_element('text', x=x + 20, y=top + 22, fill=ACCENT,
                          **{'font-family': '-apple-system,Segoe UI,Ubuntu,Arial,sans-serif',
                             'font-size': 14, 'font-weight': 600})
    heading.text = title.text

    root.insert(0, title)
    root.insert(1, backdrop)
    root.insert(2, heading)
    ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=False)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Uso: style_snake.py ARQUIVO.svg')
    style_snake(Path(sys.argv[1]))
