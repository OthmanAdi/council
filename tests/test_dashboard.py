import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dashboard


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.tags = []
        self.text = ""
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text += data

    @property
    def links(self):
        return [attrs["href"] for tag, attrs in self.tags if tag == "a"]

    @property
    def refresh(self):
        return [attrs["content"] for tag, attrs in self.tags
                if tag == "meta" and attrs.get("http-equiv") == "refresh"]


def seat(name, status):
    return dict(name=name, job="Trace the boundary", model="qwen2.5:14b", provider="ollama",
                status=status, attempts=1, seconds=2.3, error="")


def state(*seats, rnd=1, active=False):
    return dict(seats=list(seats), started="2026-01-01T10:11:12Z", active=active, round=rnd)


class DashboardTests(unittest.TestCase):
    def test_only_live_page_refreshes_and_only_complete_seats_link(self):
        live = state(seat("Mina", "running"), seat("Tao", "complete"), seat("Rosa", "retrying"),
                     seat("Lee", "pending"), active=True)
        source = dashboard.render(live)
        page = Page(source)
        self.assertEqual(page.refresh, ["5"])
        self.assertEqual(page.links, ["round1/Tao.md"])
        self.assertIn("1 of 4 reports", source)
        self.assertIn("Retrying", source)
        live["active"] = False
        self.assertFalse(Page(dashboard.render(live)).refresh)
        self.assertIn("Reports missing", dashboard.render(live))

    def test_recheck_links_and_open_ids(self):
        data = state(seat("Mina", "skipped"), seat("Tomás Li", "complete"), rnd=2)
        tally = dict(ready=False, flags=["Partial fix"], recheck=[
            dict(seat="Tomás Li", still_open=["TL-01", "TL-02"])])
        page = Page(dashboard.render(data, tally))
        self.assertEqual(page.links, ["round1/Mina.md", "round2/Tom%C3%A1s%20Li.md", "tally.md"])
        for expected in ("2 open findings", "TL-01", "TL-02", "1 of 1 reports", "1 skipped", "Partial fix"):
            self.assertIn(expected, page.text)

    def test_human_check_after_success_and_failure(self):
        tally = dict(ready=True, flags=[], recheck=[])
        self.assertIn("Verify the evidence", dashboard.render(state(seat("Rosa", "complete")), tally))
        html = dashboard.render(state(seat("Rosa", "failed")), tally)
        self.assertIn("retry", html)
        self.assertNotIn("records are complete", html)
        self.assertEqual(Page(html).links, ["tally.md"])
        self.assertIn("No reviewers", dashboard.render(state()))

    def test_untrusted_fields_cannot_inject_or_create_traversal_links(self):
        attack = '"><script src="https://invalid"></script><a href="//invalid" onload="bad">'
        bad = dict(seat(attack, "complete"), job=attack, provider=attack, model=attack, error=attack)
        data = state(bad, seat("../private", "complete"), seat("J", attack))
        data["started"] = attack
        html = dashboard.render(data, dict(ready=False, flags=[attack], recheck=[
            dict(seat=attack, still_open=[attack])]))
        page = Page(html)
        self.assertIn("default-src 'none'", html)
        self.assertIn("&lt;script", html)
        self.assertNotIn(attack, html)
        self.assertEqual(page.links, ["tally.md"])
        self.assertFalse(page.refresh)
        for tag, attrs in page.tags:
            self.assertNotIn(tag, ("script", "iframe", "base", "link", "img"))
            self.assertFalse(any(key.startswith("on") for key in attrs))


if __name__ == "__main__":
    unittest.main()
