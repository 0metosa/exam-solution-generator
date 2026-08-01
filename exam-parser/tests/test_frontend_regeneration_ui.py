from html.parser import HTMLParser
from pathlib import Path


class _RegenerationFormParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.mode_inputs = []
        self.textareas = {}

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "input" and attributes.get("name") == "regenerateMode":
            self.mode_inputs.append(attributes)
        if tag == "textarea" and attributes.get("id"):
            self.textareas[attributes["id"]] = attributes


def test_regeneration_dialog_has_four_unselected_modes_and_bounded_inputs():
    html = (Path(__file__).parents[1] / "frontend" / "index.html").read_text(encoding="utf-8")
    parser = _RegenerationFormParser()
    parser.feed(html)

    assert {item["value"] for item in parser.mode_inputs} == {
        "reidentify",
        "resolve",
        "rewrite",
        "specified_answer",
    }
    assert all("checked" not in item for item in parser.mode_inputs)
    assert parser.textareas["specifiedAnswerInput"]["maxlength"] == "2000"
    assert parser.textareas["correctionNoteInput"]["maxlength"] == "1000"
