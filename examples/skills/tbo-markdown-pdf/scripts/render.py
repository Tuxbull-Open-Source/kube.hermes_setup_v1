"""Local text-first Markdown export; no resource loading from document markup."""
import argparse
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit


class PrintHTML(HTMLParser):
    tags = set('h1 h2 h3 h4 h5 h6 p br hr ul ol li b strong em i pre code blockquote table thead tbody tr th td a'.split())

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.tags:
            raise ValueError(f'Unsupported print element: {tag}. Use an approved rich renderer.')
        href = dict(attrs).get('href') if tag == 'a' else None
        if href and urlsplit(href).scheme not in ('http', 'https'):
            raise ValueError('Only explicit HTTP(S) links are supported.')
        attr = f' href="{escape(href, quote=True)}"' if href else ''
        self.parts.append(f'<{tag}{attr}>')

    def handle_endtag(self, tag):
        if tag in self.tags:
            self.parts.append(f'</{tag}>')

    def handle_data(self, data):
        self.parts.append(escape(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--title')
    parser.add_argument('--fonts', nargs=2, metavar=('REGULAR', 'BOLD'))
    args = parser.parse_args()
    import markdown
    from fpdf import FPDF

    body = markdown.markdown(args.source.read_text(encoding='utf-8'), extensions=['tables', 'fenced_code'])
    html = PrintHTML()
    html.feed(body)
    html.close()
    pdf = FPDF()
    family = 'Helvetica'
    if args.fonts:
        family = 'Document'
        for style, path in zip(('', 'B', 'I', 'BI'), args.fonts * 2):
            pdf.add_font(family, style, path)
    pdf.set_title(args.title or args.source.stem)
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(True, 18)
    pdf.add_page()
    pdf.set_font(family, size=11)
    pdf.write_html(''.join(html.parts), font_family=family)
    payload = pdf.output()
    with args.output.open('xb') as stream:
        stream.write(payload)
    print(f'{args.output}: {len(pdf.pages)} page(s)')


if __name__ == '__main__':
    try:
        main()
    except (ImportError, OSError, ValueError) as err:
        raise SystemExit(str(err)) from None
