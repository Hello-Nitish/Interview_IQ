"""Plain text from HTML, RTF and ODT, using only the standard library.

Uploaded files are untrusted: scripts and hidden elements are skipped, an ODT with a document type
declaration is refused (entity expansion), and unpacked XML is size-limited.
"""
import io
import re
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree

MAX_XML_BYTES = 20 * 1024 * 1024
_BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "header", "footer", "table"}
_SKIP = {"script", "style", "head", "title", "noscript", "template"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skip += 1
        elif tag in _BLOCK:
            self.parts.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        if tag in _SKIP and self.skip:
            self.skip -= 1
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_text(data: bytes) -> str:
    parser = _Text()
    parser.feed(data.decode("utf-8", errors="replace"))
    return "".join(parser.parts)


_RTF_DROP = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "header", "footer"}
_RTF_TOKEN = re.compile(r"\\([a-z]{1,32})(-?\d{1,10})? ?|\\'([0-9a-fA-F]{2})|\\([^a-z])|([{}])|[\r\n]+|([^\\{}\r\n]+)")


def rtf_text(data: bytes) -> str:
    raw = data.decode("latin-1")
    if not raw.lstrip().startswith("{\\rtf"):
        raise ValueError("This file is not a valid RTF document.")
    out, stack, drop, fallback = [], [], False, 0
    for word, number, hexa, symbol, brace, text in _RTF_TOKEN.findall(raw):
        if brace == "{":
            stack.append(drop)
        elif brace == "}":
            drop = stack.pop() if stack else False
        elif word in _RTF_DROP or symbol == "*":
            drop = True
        elif drop:
            continue
        elif word in ("par", "line", "row"):
            out.append("\n")
        elif word in ("tab", "cell"):
            out.append(" ")
        elif word == "u" and number:
            out.append(chr(int(number) % 65536))
            fallback = 1            # the next character is the non-Unicode substitute
        elif word == "bullet":
            out.append("- ")
        elif hexa:
            if fallback:
                fallback = 0
            else:
                out.append(bytes.fromhex(hexa).decode("cp1252", errors="replace"))
        elif symbol in ("\\", "{", "}"):
            out.append(symbol)
        elif text:
            out.append(text[fallback:])
            fallback = 0
    return "".join(out)


def odt_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if archive.getinfo("content.xml").file_size > MAX_XML_BYTES:
                raise ValueError("This ODT file is too large to read.")
            xml = archive.read("content.xml")
    except (zipfile.BadZipFile, KeyError):
        raise ValueError("This file is not a valid ODT document.")
    if b"<!DOCTYPE" in xml:
        raise ValueError("This ODT file is not accepted.")
    lines = []
    for element in ElementTree.fromstring(xml).iter():  # nosec B314: no DTD, size checked above
        if element.tag.rsplit("}", 1)[-1] in ("p", "h"):
            lines.append("".join(element.itertext()))
    return "\n".join(lines)
