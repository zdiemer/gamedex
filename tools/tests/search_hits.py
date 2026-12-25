#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/search_hits.py

The add form's one search box reads LaunchBox's results page (fallback._LaunchBox.search_hits):
name, platform, box front and link per card, in one request, with no network here.
"""
import unittest

import fallback

CARD = '''<a class="list-item link-no-underline" href="/games/details/{id}-{slug}">
 <div class="gameCard"><div class="cardImgPart"><img src="{img}" alt="{name}" />
 <div class="imgOver"><img src="https://images.launchbox-app.com/x.jpg" /></div></div>
 <div class="cardContent"><div class="cardHeading"><div class="cardTitle">
 <h3 b-x>{name}</h3> <p b-x>{plat}</p></div></div></div></div></a>'''


class LaunchBoxCardsTest(unittest.TestCase):
    def test_cards(self):
        doc = (CARD.format(id=1220, slug="chrono-trigger", img="https://images.launchbox-app.com/a.jpg",
                           name="Chrono Trigger", plat="Super Nintendo Entertainment System")
               + CARD.format(id=1220, slug="chrono-trigger", img="https://images.launchbox-app.com/a.jpg",
                             name="Chrono Trigger", plat="Super Nintendo Entertainment System")
               + CARD.format(id=6415, slug="chrono-trigger", img="/Theme/none.svg",
                             name="Chrono Trigger &amp; Friends", plat="Nintendo DS"))
        lb = fallback._LaunchBox(None)
        lb._get = lambda url: doc
        hits = lb.search_hits("chrono trigger")
        self.assertEqual([(h["name"], h["platforms"], h["coverUrl"]) for h in hits], [
            ("Chrono Trigger", ["Super Nintendo Entertainment System"], "https://images.launchbox-app.com/a.jpg"),
            ("Chrono Trigger & Friends", ["Nintendo DS"], None),          # deduped; relative art dropped
        ])
        self.assertEqual(hits[0]["url"], "https://gamesdb.launchbox-app.com/games/details/1220-chrono-trigger")


if __name__ == "__main__":
    unittest.main()
