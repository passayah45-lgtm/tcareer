"""Text-only review projection: no external resources, executable markup or player access."""
from html.parser import HTMLParser


class _LessonText(HTMLParser):
    blocks = frozenset("p div li ul ol h1 h2 h3 h4 h5 h6 blockquote tr pre section".split())
    hidden = frozenset({"script", "style", "template", "iframe", "object"})

    def __init__(self):
        super().__init__()
        self.parts = []
        self.ignored = []

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.ignored.append(tag)
        elif not self.ignored:
            if tag in self.blocks or tag == "br":
                self.parts.append("\n")
            if tag == "img" and dict(attrs).get("alt"):
                self.parts.append(dict(attrs)["alt"])

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
        elif tag in self.blocks:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def lesson_review_text(content):
    if "<" not in content:
        return content
    parser = _LessonText()
    parser.feed(content)
    parser.close()
    return "".join(parser.parts).strip()
