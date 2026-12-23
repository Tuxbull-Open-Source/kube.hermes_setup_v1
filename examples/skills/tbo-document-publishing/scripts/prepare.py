"""Prepare a local Markdown report for the native PDF skill, without fetching resources."""
import argparse
import json
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET


def inline(node):
    parts = [escape(node.text or '')]
    for child in node:
        text = inline(child)
        if child.tag == 'a':
            href = child.get('href', '')
            url = urlsplit(href)
            if url.scheme not in ('http', 'https') or not url.hostname or url.username is not None:
                raise ValueError('Only explicit HTTP(S) links without credentials are supported')
            parts.append(f'<a href="{escape(href)}" color="blue">{text}</a>')
        elif child.tag in ('strong', 'em', 'b', 'i'):
            tag = 'b' if child.tag in ('strong', 'b') else 'i'
            parts.append(f'<{tag}>{text}</{tag}>')
        elif child.tag == 'code':
            parts.append(f'<font name="Courier">{text}</font>')
        elif child.tag == 'br':
            parts.append('<br/>')
        else:
            raise ValueError(f'Unsupported inline element: {child.tag}')
        parts.append(escape(child.tail or ''))
    return ''.join(parts)


def blocks(root):
    if (root.text or '').strip():
        raise ValueError('Unexpected text outside a block')
    for node in root:
        if (node.tail or '').strip():
            raise ValueError('Unexpected text after a block')
        if node.tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            yield dict(type='heading', level=min(3, int(node.tag[1])), text=inline(node))
        elif node.tag == 'p':
            yield dict(type='paragraph', text=inline(node))
        elif node.tag in ('ul', 'ol'):
            for i, item in enumerate(node, 1):
                if item.tag != 'li':
                    raise ValueError('Expected list item')
                prefix = '- ' if node.tag == 'ul' else f'{i}. '
                yield dict(type='paragraph', text=prefix + inline(item))
        elif node.tag == 'blockquote':
            yield from blocks(node)
        elif node.tag == 'pre':
            if len(node) != 1 or node[0].tag != 'code' or len(node[0]):
                raise ValueError('Expected plain fenced code')
            code = escape(node[0].text or '').replace(' ', '&#160;').replace('\n', '<br/>')
            yield dict(type='paragraph', text=f'<font name="Courier">{code}</font>')
        elif node.tag == 'table':
            if any(el.tag not in ('table', 'thead', 'tbody', 'tr', 'th', 'td') for el in node.iter()):
                raise ValueError('Use plain table cells only')
            rows = [[cell.text or '' for cell in row] for row in node.iter('tr')]
            if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
                raise ValueError('Expected a rectangular table')
            yield dict(type='table', rows=rows, header=True)
        else:
            raise ValueError(f'Unsupported block: {node.tag}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--title')
    parser.add_argument('--author', default='')
    args = parser.parse_args()
    import markdown

    body = markdown.markdown(args.source.read_text(encoding='utf-8'), extensions=['tables', 'fenced_code'])
    elements = list(blocks(ET.fromstring(f'<document>{body}</document>')))
    if not elements:
        raise ValueError('Empty document')
    spec = dict(title=args.title or args.source.stem, author=args.author,
                page_size='A4', page_numbers=True, elements=elements)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(spec, stream, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    try:
        main()
    except (ImportError, OSError, ValueError, ET.ParseError) as err:
        raise SystemExit(str(err)) from None
