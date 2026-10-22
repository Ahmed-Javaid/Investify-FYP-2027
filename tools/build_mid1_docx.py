"""Build and publish the Word (.docx) copy of the Mid-1 report.

The Word copy is generated from the same LaTeX sources as the reviewed PDF and is never
edited by hand: regenerate it after any report change. Run from the repository root on
Windows with Microsoft Word, in an environment with tools/requirements-docx.txt:

  python -B tools/build_mid1_docx.py build --report-build E:/AI-Tools/Temp/investify-report-build-ID --run-id ID
  (inspect every page image in E:/AI-Tools/Temp/investify-docx-build-ID/pages)
  python -B tools/build_mid1_docx.py publish --docx-build E:/AI-Tools/Temp/investify-docx-build-ID \
      --output deliverables/NAME.docx --visually-reviewed

build reads the finished LaTeX build's main.aux, main.toc, main.lof, main.lot and main.bbl,
so every heading, figure, table, cross-reference and citation number matches the PDF. The
TikZ figures are recompiled one per page with the report's own preamble and inserted as
300 dpi images; text, tables and equations stay editable Word content. Word fills the
contents lists and page numbers and exports a PDF copy whose pages are rendered for review.
publish copies the reviewed .docx into deliverables/ and writes
evidence/handbook_report_docx_ID.json.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import docx
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
import pymupdf
import pypandoc

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'report'
SCRATCH = Path('E:/AI-Tools/Temp').resolve()
COMPILER = Path('E:/AI-Tools/Cache/tectonic-0.17.0/tectonic.exe')
sys.path.insert(0, str(ROOT / 'tools'))
from review_mid1_artifacts import digest, inventory, montage, new_json  # noqa: E402  shared with the PDF receipts

DPI = 300
TEXT_WIDTH_CM = 15.0
BREAK = 'XXSECTIONBREAKXX'
LEVELS = {'chapter': 0, 'section': 1, 'subsection': 2, 'subsubsection': 3}
FONT = 'Times New Roman'
CODE_FONT = 'Courier New'


# ---------------------------------------------------------------- LaTeX helpers

def read_tex(path):
    """Source text without comments (an escaped \\% stays)."""
    return '\n'.join(re.sub(r'(?<!\\)%.*$', '', line) for line in path.read_text(encoding='utf-8').splitlines())


def group_end(text, start):
    """Index just after the brace group that opens at text[start]."""
    if text[start] != '{':
        raise ValueError(f'Expected a brace group at {text[start:start + 60]!r}')
    depth, index = 0, start
    while index < len(text):
        char = text[index]
        if char == '\\':
            index += 2
            continue
        if char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    raise ValueError('Unbalanced braces')


def command(text, name, count, render, optional=False):
    """Replace every \\name[*][opt]{arg}... with render(star, opt, args)."""
    pieces, position = [], 0
    for match in re.finditer(r'\\' + name + r'(?![a-zA-Z])', text):
        if match.start() < position:
            continue
        index = match.end()
        star = text.startswith('*', index)
        index += star
        opt = None
        if optional and text.startswith('[', index):
            close = text.index(']', index)
            opt, index = text[index + 1:close], close + 1
        args = []
        for _ in range(count):
            while text[index] in ' \n':
                index += 1
            end = group_end(text, index)
            args.append(text[index + 1:end - 1])
            index = end
        pieces += [text[position:match.start()], render(star, opt, args)]
        position = index
    return ''.join(pieces + [text[position:]])


def argument(text, name):
    """The first argument of the first \\name in text, or None."""
    match = re.search(r'\\' + name + r'\*?\s*\{', text)
    if not match:
        return None
    start = match.end() - 1
    return text[start + 1:group_end(text, start) - 1]


def column_widths(spec):
    """Fractions of the text width for a tabular column specification."""
    widths, index = [], 0
    while index < len(spec):
        char = spec[index]
        if char in 'pLmb' and spec.startswith('{', index + 1):
            end = group_end(spec, index + 1)
            value = re.fullmatch(r'\s*([0-9.]*)\\(?:textwidth|linewidth|columnwidth)\s*', spec[index + 2:end - 1])
            widths.append(float(value.group(1) or 1) if value else None)
            index = end
        elif char in 'lcr':
            widths.append(None)
            index += 1
        elif char in '@>' and spec.startswith('{', index + 1):
            index = group_end(spec, index + 1)
        else:
            index += 1
    known = sum(w for w in widths if w)
    missing = [i for i, w in enumerate(widths) if w is None]
    for i in missing:
        widths[i] = max(0.08, (0.95 - known) / len(missing))
    return widths


# ---------------------------------------------------------------- numbers from the LaTeX build

def build_numbers(build):
    aux = (build / 'main.aux').read_text(encoding='utf-8', errors='replace')
    labels = {m.group(1): m.group(2) for m in re.finditer(r'\\newlabel\{([^}]*)\}\{\{([^{}]*)\}', aux)}
    cites = {m.group(1): int(m.group(2)) for m in re.finditer(r'\\bibcite\{([^}]*)\}\{\{?(\d+)', aux)}
    pattern = r'\\contentsline \{%s\}\{\\numberline \{([^}]*)\}'
    lists = {kind: re.findall(pattern % kind, (build / name).read_text(encoding='utf-8', errors='replace'))
             for kind, name in (('figure', 'main.lof'), ('table', 'main.lot'))}
    toc = re.findall(pattern % '(?:chapter|section|subsection|subsubsection)',
                     (build / 'main.toc').read_text(encoding='utf-8', errors='replace'))
    return labels, cites, lists, toc


def metadata():
    main = (REPORT / 'main.tex').read_text(encoding='utf-8')
    one = lambda name: re.search(r'\\' + name + r'\{([^}]*)\}', main).group(1)  # noqa: E731
    authors = re.findall(r'\\author(?:one|two|three|four)\{([^}]*)\}\{([^}]*)\}', main)
    # The cover date and session are shared with the presentation, as in the PDF.
    shared = (REPORT / 'submission_metadata.tex').read_text(encoding='utf-8')
    defined = lambda name: re.search(r'\\newcommand\{\\' + name + r'\}\{([^}]*)\}', shared).group(1)  # noqa: E731
    return {'title': one('title'), 'department': one('department'), 'campus': one('campuscity'),
            'supervisor': one('supervisor'), 'authors': authors,
            'submission_date': defined('submissiondate'), 'session': defined('batchsession')}


def document_parts():
    """The report's order of front matter, lists, chapters and appendices, read from main.tex."""
    main = read_tex(REPORT / 'main.tex')
    body = main.split('\\begin{document}', 1)[1].split('\\end{document}', 1)[0]
    parts = [('cover', None), ('break', None)]
    for match in re.finditer(r'\\input\{chapters/([^}]*)\}|\\(tableofcontents|listoffigures|listoftables|appendix'
                             r'|bibliography)(?![a-zA-Z])|\\pagenumbering\{arabic\}', body):
        if match.group(1):
            parts.append(('chapter', match.group(1)))
        elif match.group(2):
            parts.append((match.group(2), None))
        else:
            parts.append(('break', None))
    return parts


def inline_inputs(text):
    """Inline every \\input except figures, which become images."""
    return re.sub(r'\\input\{((?!figures/)[^}]*?)(?:\.tex)?\}',
                  lambda m: inline_inputs(read_tex(REPORT / (m.group(1) + '.tex'))), text)


def bibliography(build, cites):
    bbl = (build / 'main.bbl').read_text(encoding='utf-8')
    body = bbl.split('\\begin{thebibliography}', 1)[1].rsplit('\\end{thebibliography}', 1)[0]
    items = re.split(r'\\bibitem\{([^}]*)\}', body)[1:]
    out = ['\\chapter*{Bibliography}']
    for number, (key, entry) in enumerate(zip(items[::2], items[1::2]), start=1):
        if cites.get(key, number) != number:
            raise ValueError(f'Bibliography order differs from the citation numbers at {key}')
        entry = re.sub(r'\\BIBentry(?:ALT|STD)interwordspacing', '', entry).replace('\\newblock', ' ')
        entry = re.sub(r'\\hskip\s*[0-9.]+em(?:\s+plus\s+[0-9.]+em)?(?:\s+minus\s+[0-9.]+em)?\s*\\relax\s*', ' ',
                       ' '.join(entry.split()))
        out.append(f'XXBIB{number}XX ' + entry)
    return '\n\n'.join(out)


# ---------------------------------------------------------------- figures

def export_figures(names, target):
    """Compile each TikZ figure alone with the report preamble; return name -> (png, width_cm)."""
    work = target / 'figures-tex'
    work.mkdir()
    for item in ('fast-nuces-bs.cls', 'tikz-uml.sty', 'submission_metadata.tex'):
        shutil.copyfile(REPORT / item, work / item)
    (work / 'ThesisFigs').mkdir()
    shutil.copyfile(REPORT / 'ThesisFigs/FASTLogo.jpg', work / 'ThesisFigs/FASTLogo.jpg')
    preamble = (REPORT / 'main.tex').read_text(encoding='utf-8').split('\\begin{document}', 1)[0]
    body = '\n'.join('\\input{' + (REPORT / 'figures' / name).as_posix() + '}' for name in names)
    (work / 'figures.tex').write_text(
        preamble + '\n\\usepackage[active,tightpage]{preview}\n\\setlength\\PreviewBorder{1pt}\n'
        '\\renewcommand{\\maketitle}{}\n\\let\\investifyfit\\fitfigure\n'
        '\\renewcommand{\\fitfigure}[1]{\\begin{preview}\\investifyfit{#1}\\end{preview}}\n'
        '\\begin{document}\n' + body + '\n\\end{document}\n', encoding='utf-8')
    env = dict(os.environ, TEMP=str(SCRATCH), TMP=str(SCRATCH), TECTONIC_CACHE_DIR='E:/AI-Tools/Cache/tectonic-data',
               XDG_CACHE_HOME='E:/AI-Tools/Cache', XDG_CONFIG_HOME='E:/AI-Tools/Work/tectonic-config')
    result = subprocess.run([str(COMPILER), '--keep-logs', 'figures.tex'], cwd=work, env=env,
                            capture_output=True, text=True, timeout=300)
    if result.returncode:
        raise RuntimeError('Figure compilation failed: ' + (result.stdout + result.stderr)[-2000:])
    pdf = pymupdf.open(work / 'figures.pdf')
    if pdf.page_count != len(names):
        raise RuntimeError(f'Expected {len(names)} figure pages, found {pdf.page_count}')
    images = {}
    for name, page in zip(names, pdf):
        width = page.rect.width / 72 * 2.54
        if width > TEXT_WIDTH_CM + 0.1:
            raise RuntimeError(f'{name} is wider than the text ({width:.2f} cm)')
        pixmap = page.get_pixmap(dpi=DPI)
        pixmap.set_dpi(DPI, DPI)
        path = target / 'figures' / (name + '.png')
        pixmap.save(path)
        images[name] = (path, min(width, TEXT_WIDTH_CM))
    return images


# ---------------------------------------------------------------- LaTeX for pandoc

def latex_for_pandoc(build, target):
    labels, cites, lists, toc = build_numbers(build)
    marks = {'cover': 'XXCOVERXX', 'break': BREAK, 'tableofcontents': 'XXTOCXX', 'listoffigures': 'XXLOFXX',
             'listoftables': 'XXLOTXX', 'appendix': '\\appendix'}
    pieces = ['\\documentclass{book}', '\\begin{document}']
    for kind, name in document_parts():
        if kind == 'chapter':
            pieces.append(inline_inputs(read_tex(REPORT / 'chapters' / (name + '.tex'))))
        elif kind == 'bibliography':
            pieces.append(bibliography(build, cites))
        else:
            pieces.append(marks[kind])
    text = '\n\n'.join(pieces + ['\\end{document}'])

    def reference(match):
        if match.group(1) not in labels:
            raise ValueError(f'Unknown label {match.group(1)}')
        return labels[match.group(1)]
    text = re.sub(r'\\ref\{([^}]*)\}', reference, text)
    text = re.sub(r'\\cite\{([^}]*)\}', lambda m: '[' + ', '.join(
        str(n) for n in sorted(cites[key.strip()] for key in m.group(1).split(','))) + ']', text)

    # Figures, in document order, numbered as in the list of figures.
    names = re.findall(r'\\input\{figures/([^}]*)\}', text)
    (target / 'figures').mkdir()
    images = export_figures(names, target)
    count = iter(lists['figure'])

    def figure(match):
        body, number = match.group(3), next(count)
        label = re.search(r'\\label\{([^}]*)\}', body)
        if label and labels[label.group(1)] != number:
            raise ValueError(f'Figure order differs from the list of figures at {label.group(1)}')
        source = re.search(r'\\input\{figures/([^}]*)\}', body)
        if source:
            path, width = images[source.group(1)]
        else:
            path, width = REPORT / re.search(r'\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}', body).group(1), TEXT_WIDTH_CM
        return (f'\n\n\\begin{{figure}}\n\\includegraphics[width={width:.2f}cm]{{{path.as_posix()}}}\n'
                f'\\caption{{Figure {number}: {argument(body, "caption")}}}\n\\end{{figure}}\n\n')
    text = re.sub(r'\\begin\{(figure|inlinefigure)\}(\[[^\]]*\])?(.*?)\\end\{\1\}', figure, text, flags=re.S)
    if next(count, None) is not None:
        raise ValueError('Fewer figures than the list of figures')

    # Tables: column widths for the Word table, captions numbered as in the list of tables.
    widths, count = [], iter(lists['table'])

    def table(match):
        kind, body = match.group(1), match.group(2)
        end = group_end(body, 0)
        columns, rest = column_widths(body[1:end - 1]), body[end:]
        widths.append(columns)
        if '\\endfirsthead' in rest:
            rest = re.sub(r'\\endfirsthead.*?\\endhead', '', rest, flags=re.S)
        rest = rest.replace('\\endhead', '')
        rest = re.sub(r'\\\\\*?(\[[^\]]*\])?', lambda m: '\\\\', rest)
        rest = command(rest, 'rule', 2, lambda star, opt, args: '' if re.fullmatch(r'\s*0\s*pt\s*', args[0])
                       else '\\_' * 16)
        if '\\caption' in rest:
            number = next(count)
            label = re.search(r'\\label\{([^}]*)\}', rest)
            if label and labels[label.group(1)] != number:
                raise ValueError(f'Table order differs from the list of tables at {label.group(1)}')
            rest = command(rest, 'caption', 1, lambda star, opt, args: f'\\caption{{Table {number}: {args[0]}}}')
        return f'\\begin{{{kind}}}{{{"l" * len(columns)}}}{rest}\\end{{{kind}}}'
    text = re.sub(r'\\begin\{(longtable|tabular)\}(.*?)\\end\{\1\}', table, text, flags=re.S)
    if next(count, None) is not None:
        raise ValueError('Fewer tables than the list of tables')

    # Description lists become run-in bold labels, as they read in the PDF.
    def description(match):
        out = []
        for item in re.split(r'\\item(?![a-zA-Z])', match.group(1))[1:]:
            item = item.strip()
            if not item.startswith('['):
                out.append(item)
                continue
            depth, close = 0, None
            for index, char in enumerate(item):
                depth += {'{': 1, '}': -1}.get(char, 0)
                if char == ']' and depth == 0:
                    close = index
                    break
            out.append(f'\\textbf{{{item[1:close]}}} {item[close + 1:].strip()}')
        return '\n\n' + '\n\n'.join(out) + '\n\n'
    text = re.sub(r'\\begin\{description\}(.*?)\\end\{description\}', description, text, flags=re.S)

    # Headings carry the PDF's numbers as text, checked against the LaTeX table of contents.
    counters, appendix, numbered, pieces, position = [0, 0, 0, 0], False, [], [], 0
    for match in re.finditer(r'\\(chapter|section|subsection|subsubsection)(\*?)\s*\{|\\appendix(?![a-zA-Z])', text):
        pieces.append(text[position:match.start()])
        if match.group(0).startswith('\\appendix'):
            appendix, counters, position = True, [0, 0, 0, 0], match.end()
            continue
        end = group_end(text, match.end() - 1)
        title, kind = text[match.end():end - 1], match.group(1)
        if match.group(2):
            pieces.append(f'\\{kind}*{{{title}}}')
        else:
            level = LEVELS[kind]
            counters[level] += 1
            counters[level + 1:] = [0] * (3 - level)
            first = chr(ord('A') + counters[0] - 1) if appendix else str(counters[0])
            number = '.'.join([first] + [str(c) for c in counters[1:level + 1]])
            numbered.append(number)
            prefix = (('Appendix ' if appendix else 'Chapter ') + number + ': ') if level == 0 else number + ' '
            pieces.append(f'\\{kind}{{{prefix}{title}}}')
        position = end
    text = ''.join(pieces + [text[position:]])
    if numbered != toc:
        raise ValueError('Heading numbers differ from the LaTeX table of contents')

    # Remaining layout commands have no Word equivalent or are handled by styles.
    for name, count_args in (('markboth', 2), ('addcontentsline', 3), ('keepspace', 1), ('label', 1),
                             ('setlength', 2), ('vspace', 1), ('hspace', 1)):
        text = command(text, name, count_args, lambda star, opt, args: '')
    text = command(text, 'rule', 2, lambda star, opt, args: '\\_' * 16)
    text = command(text, 'nolinkurl', 1, lambda star, opt, args: '\\texttt{' + args[0] + '}')
    text = re.sub(r'\\(?:clearpage|cleardoublepage|newpage|begingroup|endgroup|small|centering|noindent|'
                  r'medskip|bigskip|hfill)(?![a-zA-Z])', '', text)
    text = re.sub(r'\\par(?![a-zA-Z])', '\n\n', text)
    # A control word swallows the spaces after it, as in TeX; an empty group ends it without that.
    text = re.sub(r'\\guillemotleft(?:\{\}|(?![a-zA-Z])[ \t]*)', '\u00ab', text)
    text = re.sub(r'\\guillemotright(?:\{\}|(?![a-zA-Z])[ \t]*)', '\u00bb', text)
    meta = metadata()
    people = {f'student{word}': f'{name} ({roll})' for word, (name, roll) in zip(('one', 'two', 'three'), meta['authors'])}
    for macro, value in dict(people, projecttitle=meta['title'], submissiondate=meta['submission_date'],
                             batchsession=meta['session']).items():
        text = re.sub(r'\\' + macro + r'(?![a-zA-Z])(\{\})?', lambda m: value, text)
    return text, widths, images


# ---------------------------------------------------------------- pandoc document tree

def inlines(text):
    out = []
    for index, word in enumerate(text.split(' ')):
        if index:
            out.append({'t': 'Space'})
        out.append({'t': 'Str', 'c': word})
    return out


def styled(style, content, raw=False):
    block = content if raw else {'t': 'Para', 'c': content}
    return {'t': 'Div', 'c': [['', [], [['custom-style', style]]], [block]]}


def field(instruction, note):
    return {'t': 'RawBlock', 'c': ['openxml', (
        '<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'
        f'<w:r><w:instrText xml:space="preserve"> {instruction} </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        f'<w:r><w:t>{note}</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')]}


def cover(meta):
    rows = ''.join(
        '<w:tr>' + ''.join(
            f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr><w:p><w:pPr><w:pStyle w:val="CoverName"/>'
            f'<w:jc w:val="{align}"/></w:pPr><w:r><w:t>{value}</w:t></w:r></w:p></w:tc>'
            for value, width, align in ((name, 3700, 'left'), (roll, 1900, 'right'))) + '</w:tr>'
        for name, roll in meta['authors'])
    team = ('<w:tbl><w:tblPr><w:tblW w:w="5600" w:type="dxa"/><w:jc w:val="center"/><w:tblBorders>'
            + ''.join(f'<w:{side} w:val="nil"/>' for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
            + '</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid><w:gridCol w:w="3700"/>'
            '<w:gridCol w:w="1900"/></w:tblGrid>' + rows + '</w:tbl>')
    logo = {'t': 'Image', 'c': [['', [], [['width', '4.5cm']]], [], [(REPORT / 'ThesisFigs/FASTLogo.jpg').as_posix(), '']]}
    dashes = lambda value: value.replace('---', '—').replace('--', '–')  # noqa: E731  TeX dash ligatures
    return [styled('Cover Title', inlines(meta['title'])),
            styled('Cover Label', inlines('Project Team')),
            {'t': 'RawBlock', 'c': ['openxml', team]},
            styled('Cover Session', inlines('Session ' + dashes(meta['session']))),
            styled('Cover Supervisor Label', inlines('Supervised by')),
            styled('Cover Supervisor', inlines(meta['supervisor'])),
            styled('Cover Logo', [logo]),
            styled('Cover Organization', inlines(meta['department'])),
            styled('Cover Organization', inlines('National University of Computer and Emerging Sciences')
                   + [{'t': 'LineBreak'}] + inlines(meta['campus'] + ', Pakistan')),
            styled('Cover Organization', inlines('Submission date: ' + dashes(meta['submission_date'])))]


def placeholder(block):
    if block['t'] == 'Para' and len(block['c']) == 1 and block['c'][0]['t'] == 'Str':
        return block['c'][0]['c']
    return None


def plain(inlines_list):
    """The visible text of pandoc inlines."""
    out = []
    for item in inlines_list:
        kind, content = item['t'], item.get('c')
        if kind == 'Str':
            out.append(content)
        elif kind in ('Space', 'SoftBreak', 'LineBreak'):
            out.append(' ')
        elif kind in ('Code', 'Math', 'RawInline'):
            out.append(content[1])
        elif kind in ('Emph', 'Strong', 'SmallCaps', 'Strikeout', 'Underline', 'Superscript', 'Subscript'):
            out.append(plain(content))
        elif kind in ('Quoted', 'Span', 'Cite', 'Link', 'Image'):
            out.append(plain(content[1]))
    return ''.join(out)


def unnumbered_toc_titles(build):
    toc = (build / 'main.toc').read_text(encoding='utf-8', errors='replace')
    return {' '.join(title.split()) for title in re.findall(r'\\contentsline \{[a-z]+\}\{([^\\{][^}]*)\}', toc)}


def arrange(tree, widths, listed):
    """Fill the placeholders, size the tables and keep unlisted starred sections out of the contents.

    LaTeX lists a starred heading only when \\addcontentsline follows it; the Word copy turns the
    other starred sections into look-alike paragraphs so the contents match the PDF. Starred
    chapters stay real headings, because the running header names the current chapter.
    """
    blocks, tables = [], iter(widths)
    lists = {'XXTOCXX': ('Contents', 'TOC \\o "1-3" \\h \\z \\u'),
             'XXLOFXX': ('List of Figures', 'TOC \\h \\z \\t "Image Caption,1"'),
             'XXLOTXX': ('List of Tables', 'TOC \\h \\z \\t "Table Caption,1"')}
    for block in tree['blocks']:
        mark = placeholder(block)
        if mark == 'XXCOVERXX':
            blocks += cover(metadata())
        elif mark in lists:
            title, instruction = lists[mark]
            blocks += [styled('Front Heading', inlines(title)), field(instruction, 'Update this field in Word.')]
        elif block['t'] == 'Para' and block['c'] and block['c'][0]['t'] == 'Str' and block['c'][0]['c'].startswith('XXBIB'):
            first = block['c'][0]['c']
            number = re.match(r'XXBIB(\d+)XX', first).group(1)
            rest = block['c'][2:] if len(block['c']) > 1 and block['c'][1]['t'] == 'Space' else block['c'][1:]
            blocks.append(styled('Bibliography', [{'t': 'Str', 'c': f'[{number}]'},
                                                  {'t': 'RawInline', 'c': ['openxml', '<w:r><w:tab/></w:r>']}] + rest))
        elif (block['t'] == 'Header' and block['c'][0] >= 2 and 'unnumbered' in block['c'][1][1]
              and ' '.join(plain(block['c'][2]).split()) not in listed):
            blocks.append(styled(f'Unlisted Heading {block["c"][0]}', block['c'][2]))
        elif block['t'] == 'Table':
            columns = next(tables)
            colspecs = block['c'][2]
            if len(colspecs) != len(columns):
                raise ValueError('Table column count differs from its LaTeX specification')
            for spec, width in zip(colspecs, columns):
                spec[0] = {'t': 'AlignLeft'}
                spec[1] = {'t': 'ColWidth', 'c': round(width, 4)}
            blocks.append(block)
        else:
            blocks.append(block)
    if next(tables, None) is not None:
        raise ValueError('Fewer Word tables than LaTeX tables')
    tree['blocks'] = blocks
    return tree


# ---------------------------------------------------------------- Word styles

def set_fonts(rpr, name):
    fonts = rpr.find(qn('w:rFonts'))
    if fonts is None:
        fonts = OxmlElement('w:rFonts')
        rpr.insert(0, fonts)
    for attribute in list(fonts.attrib):
        if attribute.endswith('Theme') or attribute.endswith('theme'):
            del fonts.attrib[attribute]
    for key in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
        fonts.set(qn(key), name)


def paragraph_style(styles, name, base='Normal', size=12, bold=False, italic=False, align=None, before=0, after=6,
                    spacing=1.15, keep=False, page_break=False, font=FONT, indent=None, outline=None):
    try:
        style = styles[name]
    except KeyError:
        style = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    if base and style.name != base:
        style.base_style = styles[base]
    style.font.name, style.font.size = font, Pt(size)
    style.font.bold, style.font.italic = bold, italic
    style.font.color.rgb = RGBColor(0, 0, 0)
    set_fonts(style.element.get_or_add_rPr(), font)
    layout = style.paragraph_format
    layout.space_before, layout.space_after, layout.line_spacing = Pt(before), Pt(after), spacing
    layout.keep_with_next, layout.page_break_before = keep, page_break
    if align is not None:
        layout.alignment = align
    if indent:
        layout.left_indent, layout.first_line_indent = Cm(indent[0]), Cm(indent[1])
    if outline is not None:
        ppr = style.element.get_or_add_pPr()
        level = ppr.find(qn('w:outlineLvl'))
        if level is None:
            level = OxmlElement('w:outlineLvl')
            ppr.append(level)
        level.set(qn('w:val'), str(outline))
    return style


def simple_field(paragraph, instruction, text):
    node = OxmlElement('w:fldSimple')
    node.set(qn('w:instr'), f' {instruction} ')
    run, value = OxmlElement('w:r'), OxmlElement('w:t')
    value.text = text
    run.append(value)
    node.append(run)
    paragraph._p.append(node)


def border(element, side, size):
    edge = OxmlElement(f'w:{side}')
    for key, value in (('w:val', 'single'), ('w:sz', str(size)), ('w:space', '0'), ('w:color', '000000')):
        edge.set(qn(key), value)
    element.append(edge)


def reference_document(target):
    path = target / 'reference.docx'
    path.write_bytes(subprocess.run([pypandoc.get_pandoc_path(), '--print-default-data-file', 'reference.docx'],
                                    capture_output=True, check=True).stdout)
    document = docx.Document(path)
    defaults = document.styles.element.find(qn('w:docDefaults'))
    set_fonts(defaults.find(qn('w:rPrDefault')).find(qn('w:rPr')), FONT)
    for fonts in document.styles.element.iter(qn('w:rFonts')):
        for attribute in list(fonts.attrib):
            if attribute.lower().endswith('theme'):
                del fonts.attrib[attribute]
    styles, justify, center = document.styles, WD_ALIGN_PARAGRAPH.JUSTIFY, WD_ALIGN_PARAGRAPH.CENTER
    paragraph_style(styles, 'Normal', base=None, align=justify)
    for name in ('Body Text', 'First Paragraph', 'Definition'):
        paragraph_style(styles, name, align=justify)
    paragraph_style(styles, 'Compact', align=justify, after=3)
    for name, size, before, after in (('Heading 1', 20, 0, 24), ('Heading 2', 16, 18, 6),
                                      ('Heading 3', 13, 14, 4), ('Heading 4', 12, 12, 4)):
        paragraph_style(styles, name, size=size, bold=True, before=before, after=after, keep=True,
                        page_break=name == 'Heading 1', align=WD_ALIGN_PARAGRAPH.LEFT)
        if name != 'Heading 1':
            paragraph_style(styles, 'Unlisted ' + name, size=size, bold=True, before=before, after=after, keep=True,
                            align=WD_ALIGN_PARAGRAPH.LEFT)
    paragraph_style(styles, 'Front Heading', size=20, bold=True, after=24, keep=True, page_break=True,
                    align=WD_ALIGN_PARAGRAPH.LEFT)
    for name in ('Table Caption', 'Image Caption'):
        paragraph_style(styles, name, size=11, before=4 if name == 'Image Caption' else 10,
                        after=12 if name == 'Image Caption' else 4, spacing=1.0, align=justify,
                        keep=name == 'Table Caption')
    for name in ('Captioned Figure', 'Figure'):
        paragraph_style(styles, name, align=center, before=8, after=0, spacing=1.0, keep=True)
    paragraph_style(styles, 'Source Code', font=CODE_FONT, size=9.5, spacing=1.0, after=0,
                    align=WD_ALIGN_PARAGRAPH.LEFT)
    paragraph_style(styles, 'Block Text', size=12, indent=(0.8, 0), align=WD_ALIGN_PARAGRAPH.LEFT)
    paragraph_style(styles, 'Bibliography', size=11, spacing=1.0, after=6, indent=(1.0, -1.0),
                    align=WD_ALIGN_PARAGRAPH.LEFT).paragraph_format.tab_stops.add_tab_stop(Cm(1.0))
    paragraph_style(styles, 'Table Text', size=10, spacing=1.0, before=1, after=1, align=WD_ALIGN_PARAGRAPH.LEFT)
    paragraph_style(styles, 'Signature Text', size=12, spacing=1.0, before=0, after=14,
                    align=WD_ALIGN_PARAGRAPH.LEFT)
    for name, size, bold, before, after in (('Cover Title', 24, True, 6, 30), ('Cover Label', 14, False, 0, 10),
                                            ('Cover Name', 19, False, 0, 2), ('Cover Session', 16, False, 10, 0),
                                            ('Cover Supervisor Label', 14, False, 80, 10),
                                            ('Cover Supervisor', 19, False, 0, 18), ('Cover Logo', 12, False, 6, 18),
                                            ('Cover Organization', 17, True, 0, 14)):
        paragraph_style(styles, name, size=size, bold=bold, before=before, after=after, spacing=1.0, align=center)
    code = styles['Verbatim Char']
    code.font.name, code.font.size = CODE_FONT, Pt(10.5)
    set_fonts(code.element.get_or_add_rPr(), CODE_FONT)
    styles['Hyperlink'].font.color.rgb = RGBColor(0, 0, 0xEE)
    # Booktabs-style rules on every content table; signature blocks are borderless.
    table = styles['Table'].element
    edges = OxmlElement('w:tblBorders')
    border(edges, 'top', 12)
    border(edges, 'bottom', 12)
    table.find(qn('w:tblPr')).find(qn('w:tblCellMar')).addprevious(edges)
    first_edges = table.find(qn('w:tblStylePr')).find(qn('w:tcPr')).find(qn('w:tcBorders'))
    for child in list(first_edges):
        first_edges.remove(child)
    border(first_edges, 'bottom', 6)
    styles.add_style('Signature Table', WD_STYLE_TYPE.TABLE)
    # Page: A4 with the class's margins; running header with the current section, centred page number.
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    section.left_margin = section.right_margin = Cm(3.0)
    section.top_margin = section.bottom_margin = Cm(2.5)
    section.header_distance = section.footer_distance = Cm(1.25)
    for paragraph, instruction, text, size, align in (
            (section.header.paragraphs[0], 'STYLEREF "Heading 1"', 'Chapter', '18', WD_ALIGN_PARAGRAPH.RIGHT),
            (section.footer.paragraphs[0], 'PAGE', '1', '22', WD_ALIGN_PARAGRAPH.CENTER)):
        if instruction.startswith('STYLEREF'):
            rule = OxmlElement('w:pBdr')
            border(rule, 'bottom', 4)
            paragraph._p.get_or_add_pPr().append(rule)
        paragraph.alignment = align
        simple_field(paragraph, instruction, text)
        for run in paragraph._p.iter(qn('w:r')):
            properties, height = OxmlElement('w:rPr'), OxmlElement('w:sz')
            height.set(qn('w:val'), size)
            properties.append(height)
            run.insert(0, properties)
    document.save(path)
    return path


# ---------------------------------------------------------------- Word document finishing

def page_numbers(section, kind):
    numbers = OxmlElement('w:pgNumType')
    numbers.set(qn('w:fmt'), kind)
    numbers.set(qn('w:start'), '1')
    anchor = section.find(qn('w:cols'))
    if anchor is None:
        anchor = section.find(qn('w:docGrid'))
    if anchor is None:
        section.append(numbers)
    else:
        anchor.addprevious(numbers)


def structure(path, meta):
    """Cover / front matter / body sections, table styles and document properties."""
    document = docx.Document(path)
    final = document.element.body.find(qn('w:sectPr'))
    for old in final.findall(qn('w:pgNumType')):
        final.remove(old)
    page_numbers(final, 'decimal')
    marks = [p for p in document.paragraphs if p.text.strip() == BREAK]
    if len(marks) != 2:
        raise ValueError(f'Expected two section marks, found {len(marks)}')
    for paragraph, footer, kind in ((marks[0], False, None), (marks[1], True, 'lowerRoman')):
        section = copy.deepcopy(final)
        for tag in ('w:headerReference', 'w:pgNumType') + (() if footer else ('w:footerReference',)):
            for node in section.findall(qn(tag)):
                section.remove(node)
        if kind:
            page_numbers(section, kind)
        for node in list(paragraph._p):
            if node.tag != qn('w:pPr'):
                paragraph._p.remove(node)
        paragraph._p.get_or_add_pPr().append(section)
    for table in document.tables:
        if any(p.style.name.startswith('Cover') for row in table.rows for cell in row.cells for p in cell.paragraphs):
            table.style = document.styles['Signature Table']
            continue
        signature = any('Signature:' in cell.text for row in table.rows for cell in row.cells)
        if signature:
            table.style = document.styles['Signature Table']
        if not signature:
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for index, row in enumerate(table.rows):
            if not signature and not any(cell.text.strip() for cell in row.cells) and index:
                row.height = Cm(1.2)
            properties = row._tr.get_or_add_trPr()
            properties.append(OxmlElement('w:cantSplit'))
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    paragraph.style = document.styles['Signature Text' if signature else 'Table Text']
                    # Keep each table together with its caption, as a LaTeX table does; word_finish
                    # lets a table break when keeping it whole would leave a large empty gap.
                    paragraph.paragraph_format.keep_with_next = not signature and index < len(table.rows) - 1
        following = table._tbl.getnext()
        if following is not None and following.tag == qn('w:p'):
            spacing = following.get_or_add_pPr().get_or_add_spacing()
            spacing.set(qn('w:before'), '180')
    # Justified lines spread badly around long code names and web addresses.
    for paragraph in document.paragraphs:
        if (paragraph.style.name in ('Body Text', 'First Paragraph', 'Normal', 'Compact')
                and any(len(word) >= 24 for word in paragraph.text.split())):
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    properties = document.core_properties
    properties.title = f'{meta["title"]}: FYP-1 Mid-Evaluation Report'
    properties.author = ', '.join(name for name, _ in meta['authors'])
    properties.subject = 'FYP-1 Mid-Evaluation, Fall 2026'
    properties.comments = 'Generated from report/main.tex by tools/build_mid1_docx.py; edit the LaTeX source, not this file.'
    document.save(path)


def release_gaps(document, gap):
    """Let a table break across pages where keeping it whole leaves more than `gap` of the page empty.

    A kept-together table that does not fit moves to the next page whole. Where that leaves a
    large gap, keep-with-next is cleared from the table's rows (rows stay unsplit, the header row
    repeats), so it starts in place and continues on the next page, as a LaTeX long table does.
    Returns the number of tables released.
    """
    page, position = 3, 6  # wdActiveEndPageNumber, wdVerticalPositionRelativeToPage
    released = 0
    for table in document.Tables:
        if table.Rows.Count < 3 or table.Range.Paragraphs(1).KeepWithNext == 0:
            continue
        first = table.Range.Duplicate
        first.Collapse(1)  # wdCollapseStart: the page where the table begins
        start = first.Information(page)
        # Walk back over the paragraphs kept with the table (caption, headings) on the same page.
        before, forced = table.Range.Previous(4, 1), False
        while before is not None and before.Information(page) == start:
            forced = forced or before.ParagraphFormat.PageBreakBefore != 0
            if before.ParagraphFormat.KeepWithNext == 0:
                break
            before = before.Previous(4, 1)
        if forced or before is None or before.Information(page) != start - 1:
            continue
        # How much of the previous page is left empty below its last paragraph.
        bottom = before.Information(position) + before.Paragraphs(1).Range.Font.Size * 1.4
        if document.PageSetup.PageHeight - document.PageSetup.BottomMargin - bottom < gap:
            continue
        for row in range(1, table.Rows.Count):
            table.Rows(row).Range.ParagraphFormat.KeepWithNext = False
        released += 1
    return released


def settle(document, gap):
    """Fill the contents lists first, then release gap-making tables until the layout settles."""
    releases = []
    for _ in range(15):
        document.Repaginate()
        for index in range(1, document.TablesOfContents.Count + 1):
            document.TablesOfContents(index).Update()
        document.Fields.Update()
        document.Repaginate()
        releases.append(release_gaps(document, gap))
        if not releases[-1]:
            return releases
    raise RuntimeError(f'Table pagination did not settle: {releases}')


def word_finish(path, pdf):
    """Let Word lay out the contents lists and page numbers, then export a PDF copy."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    word = win32com.client.DispatchEx('Word.Application')
    word.Visible, word.DisplayAlerts = False, 0
    try:
        document = word.Documents.Open(str(path), False, False, False)
        if document.CompatibilityMode < 15:
            document.SetCompatibilityMode(15)
        setup = document.PageSetup
        gap = 0.4 * (setup.PageHeight - setup.TopMargin - setup.BottomMargin)
        releases = settle(document, gap)
        # Word lays out a reopened file afresh, which can still push a kept-together table to the
        # next page, so reopen and settle again until a fresh layout needs no further release.
        for _ in range(5):
            document.Save()
            document.Close(False)
            document = word.Documents.Open(str(path), False, False, False)
            again = settle(document, gap)
            releases += again
            if again == [0]:
                break
        else:
            raise RuntimeError(f'Table pagination did not settle after reopening: {releases}')
        pages = document.ComputeStatistics(2)
        document.Save()
        document.ExportAsFixedFormat(str(pdf), 17)
        version = f'{word.Version} build {word.Build}'
        document.Close(False)
    finally:
        word.Quit()
    return pages, version, releases


# ---------------------------------------------------------------- commands

def build(args):
    report_build, run_id = args.report_build.resolve(), args.run_id
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', run_id):
        raise ValueError('Use a plain dated run ID')
    target = (SCRATCH / f'investify-docx-build-{run_id}').resolve()
    if not report_build.is_relative_to(SCRATCH) or not target.is_relative_to(SCRATCH) or target.exists():
        raise ValueError('Use a finished report build and a new docx build directory under E:/AI-Tools/Temp')
    target.mkdir()
    sources = inventory(REPORT)
    latex, widths, images = latex_for_pandoc(report_build, target)
    (target / 'report_for_pandoc.tex').write_text(latex, encoding='utf-8')
    tree = json.loads(pypandoc.convert_text(latex, 'json', format='latex'))
    tree = arrange(tree, widths, unnumbered_toc_titles(report_build))
    (target / 'report.json').write_text(json.dumps(tree), encoding='utf-8')
    reference = reference_document(target)
    output = target / 'report.docx'
    pypandoc.convert_file(str(target / 'report.json'), 'docx', format='json', outputfile=str(output),
                          extra_args=['--reference-doc', str(reference)])
    meta = metadata()
    structure(output, meta)
    pdf = target / 'report_word.pdf'
    pages, word, releases = word_finish(output, pdf)
    rendered = target / 'pages'
    rendered.mkdir()
    for number, page in enumerate(pymupdf.open(pdf), start=1):
        page.get_pixmap(matrix=pymupdf.Matrix(1400 / page.rect.width, 1400 / page.rect.width)).save(
            rendered / f'page-{number:03}.png')
    montage(rendered, target / 'sheets')
    if inventory(REPORT) != sources:
        raise RuntimeError('Report sources changed during the build')
    new_json(target / 'build.json', {
        'schema': 'investify-docx-build-v1', 'built_utc': datetime.now(timezone.utc).isoformat(),
        'docx': output.name, 'docx_sha256': digest(output), 'word_pages': pages, 'word': word,
        'tables_released_per_layout_pass': releases,
        'pandoc': pypandoc.get_pandoc_version(), 'generator_sha256': digest(Path(__file__).resolve()),
        'report_build': str(report_build),
        'report_build_inputs_sha256': {name: digest(report_build / name)
                                       for name in ('main.aux', 'main.toc', 'main.lof', 'main.lot', 'main.bbl', 'main.pdf')},
        'figures': {name: {'png_sha256': digest(path), 'width_cm': round(width, 2)} for name, (path, width) in images.items()},
        'compiled_source_files': sources, 'word_pdf': pdf.name, 'pages_directory': rendered.name})
    print(f'Word copy: {pages} pages, {len(images)} figure images; review {target / "sheets"}')


def publish(args):
    if not args.visually_reviewed:
        raise ValueError('Inspect every rendered page before setting --visually-reviewed')
    source, output = args.docx_build.resolve(), args.output.resolve()
    record = json.loads((source / 'build.json').read_text(encoding='utf-8'))
    if not source.is_relative_to(SCRATCH) or not output.is_relative_to(ROOT / 'deliverables') or output.exists():
        raise ValueError('Publish from a scratch build into a new deliverables/ file')
    if digest(source / record['docx']) != record['docx_sha256'] or inventory(REPORT) != record['compiled_source_files']:
        raise ValueError('The Word copy or the report sources changed after the reviewed build')
    run_id = source.name.removeprefix('investify-docx-build-')
    shutil.copyfile(source / record['docx'], output)
    receipt = dict(record, schema='investify-document-docx-delivery-v1', checked_utc=datetime.now(timezone.utc).isoformat(),
                   status='generated_from_latex_and_layout_reviewed_word_copy',
                   output=output.relative_to(ROOT).as_posix(), docx_sha256=digest(output),
                   build_directory=str(source), all_pages_visually_checked=True,
                   visual_review_method='Assistant inspected every page of the Word-exported PDF in numbered QA sheets',
                   generator='tools/build_mid1_docx.py', source_entry='report/main.tex',
                   editable='Text, headings, tables, captions and equations are Word content; figures are 300 dpi images',
                   human_review_or_institutional_approval=False)
    path = ROOT / 'evidence' / f'handbook_report_docx_{run_id}.json'
    new_json(path, receipt)
    print(f'Word copy: {record["word_pages"]} pages, {output.name}, receipt {path.name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    b = sub.add_parser('build')
    b.add_argument('--report-build', type=Path, required=True)
    b.add_argument('--run-id', required=True)
    p = sub.add_parser('publish')
    p.add_argument('--docx-build', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--visually-reviewed', action='store_true')
    args = parser.parse_args()
    build(args) if args.command == 'build' else publish(args)


if __name__ == '__main__':
    main()
