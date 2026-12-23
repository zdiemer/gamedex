"use strict";

/* Where a game's instruction booklet comes from, beyond the Internet Archive (cManual,
   enrich.js). Shared by the shelf's box and manual reader (media.js) and the drawer's
   "In the box" panel (components/panels/sources.js). Reads SOURCE_CACHE (enrich.js) at call
   time only, so it loads anywhere after it. */

/* ScreenScraper's scan of the booklet, the manual reader's second source. The Internet Archive
   comes first wherever it has one; this fills in the rest (159 games when it shipped). A box key
   is the game's match key plus its sheet region, which is all the drawer needs to name the box. */
const ssManualUrl = (k) => `api/shelf/manual?key=${encodeURIComponent(k)}`;
const shelfBoxKey = (mk, row) => `${mk}#${String((row && row.releaseRegion) || "").trim()}`;
// Their region codes, as the word for a booklet that isn't your own printing.
const SS_MANUAL_PRINTING = {
  us: "US", ca: "Canadian", eu: "European", uk: "UK", fr: "French", de: "German",
  sp: "Spanish", it: "Italian", nl: "Dutch", se: "Swedish", jp: "Japanese", kr: "Korean",
  asi: "Asian", tw: "Taiwanese", cn: "Chinese", au: "Australian", br: "Brazilian",
};
// The ScreenScraper manual for this box, or null. A shelf row carries its own; the drawer
// knows only the game, so it looks through the game's boxes for its own, then any in your
// region, then whatever there is.
function ssManualOf(g) {
  if (g.ssManual && g.k) return { key: g.k, ...g.ssManual };
  const list = g.mk ? SOURCE_CACHE.ssmanual[g.mk] : null;
  if (!list || !list.length) return null;
  return list.find((x) => x.key === g.k) || list.find((x) => x.own) || list[0];
}
// "German printing" when the booklet is someone else's; "" when it is yours.
const ssManualNote = (ss) => (ss && !ss.own && SS_MANUAL_PRINTING[ss.region]
  ? `${SS_MANUAL_PRINTING[ss.region]} printing` : "");
