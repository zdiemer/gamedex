// Automatically discovered from static/components/; do not edit.
const COMPONENT_SOURCES = [
  {
    "id": "components-account-mine-js-minePillsHtml-c1b01d7cbb",
    "legacyId": "mine-minePillsHtml",
    "name": "minePillsHtml",
    "symbol": "minePillsHtml",
    "file": "components/account/mine.js",
    "line": 6,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-account-mine-js-loadMineDetail-35afc547d2",
    "legacyId": "mine-loadMineDetail",
    "name": "loadMineDetail",
    "symbol": "loadMineDetail",
    "file": "components/account/mine.js",
    "line": 28,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-account-mine-js-mineAchHtml-8da83e63d5",
    "legacyId": "mine-mineAchHtml",
    "name": "mineAchHtml",
    "symbol": "mineAchHtml",
    "file": "components/account/mine.js",
    "line": 49,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-account-mine-js-mineShotsHtml-0ced2519f3",
    "legacyId": "mine-mineShotsHtml",
    "name": "mineShotsHtml",
    "symbol": "mineShotsHtml",
    "file": "components/account/mine.js",
    "line": 93,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-account-mine-js-mineReviewHtml-03846ff100",
    "legacyId": "mine-mineReviewHtml",
    "name": "mineReviewHtml",
    "symbol": "mineReviewHtml",
    "file": "components/account/mine.js",
    "line": 106,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-account-mine-js-mineFixHtml-92ba927b31",
    "legacyId": "mine-mineFixHtml",
    "name": "mineFixHtml",
    "symbol": "mineFixHtml",
    "file": "components/account/mine.js",
    "line": 125,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-account-mine-js-achTip-9f7d9e0242",
    "legacyId": "mine-achTip",
    "name": "achTip",
    "symbol": "achTip",
    "file": "components/account/mine.js",
    "line": 141,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-account-mine-js-achTipShow-5ded6d734c",
    "legacyId": "mine-achTipShow",
    "name": "achTipShow",
    "symbol": "achTipShow",
    "file": "components/account/mine.js",
    "line": 156,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-account-mine-js-openPlatformsDialog-6ea118620c",
    "legacyId": "mine-openPlatformsDialog",
    "name": "openPlatformsDialog",
    "symbol": "openPlatformsDialog",
    "file": "components/account/mine.js",
    "line": 176,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-account-mine-js-platCardsHtml-c34f9ac518",
    "legacyId": "mine-platCardsHtml",
    "name": "platCardsHtml",
    "symbol": "platCardsHtml",
    "file": "components/account/mine.js",
    "line": 218,
    "category": "Account & personal data",
    "tab": "games"
  },
  {
    "id": "components-admin-art-slots-js-AS_FACES-bfd84f6aa4",
    "legacyId": "art-slots-AS_FACES",
    "name": "AS_FACES",
    "symbol": "AS_FACES",
    "file": "components/admin/art-slots.js",
    "line": 6,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-art-slots-js-asStdSpineHtml-756c41f537",
    "legacyId": "art-slots-asStdSpineHtml",
    "name": "asStdSpineHtml",
    "symbol": "asStdSpineHtml",
    "file": "components/admin/art-slots.js",
    "line": 11,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-art-slots-js-asThumbHtml-6154a53e1f",
    "legacyId": "art-slots-asThumbHtml",
    "name": "asThumbHtml",
    "symbol": "asThumbHtml",
    "file": "components/admin/art-slots.js",
    "line": 16,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-art-slots-js-artSlotsHtml-89d157821c",
    "legacyId": "art-slots-artSlotsHtml",
    "name": "artSlotsHtml",
    "symbol": "artSlotsHtml",
    "file": "components/admin/art-slots.js",
    "line": 48,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render a box's art slots: Front, Spine, Back and Full scan tiles, and the\n  picker for the open slot.",
      "params": [
        "{Object|null} art - GET /api/shelf/art: {faces: {front|spine|back: {now, img, blur,\n  options, printings}}, scan: {from, label}}; null paints ui.msg (loading or an error).",
        "{Object} [ui={}] - View state.",
        "{string} [ui.open=\"\"] - The slot whose picker is open (\"front\", \"spine\", \"back\").",
        "{boolean} [ui.physical=true] - false shows the front alone (a digital game's cover).",
        "{string} [ui.title=\"\"] - The game's title, for the standard spine.",
        "{string} [ui.platform=\"\"] - The sheet's platform name, for the standard spine.",
        "{Object[]} [ui.printings] - Other ScreenScraper printings of the open face, once loaded.",
        "{boolean} [ui.busy=false] - A pick is saving: options are disabled.",
        "{string} [ui.msg=\"\"] - A status line under the picker."
      ],
      "returns": "{string} The section's inner HTML.",
      "requires": [
        "esc, spineStyle (optional), the .as-* styles in style.css."
      ],
      "events": [
        "Buttons carry data-as-face (open a slot), data-as-src (pick a source),\n  data-as-auto (back to automatic), data-as-upload (file input), data-as-printings,\n  data-as-scan and data-as-close; static/edits.js wireArtSlots handles them."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Labels, hints, titles and image URLs are escaped.",
      "examples": [
        "host.innerHTML = artSlotsHtml(art, { open: \"spine\", title: \"Chrono Trigger\", platform: \"SNES\" });"
      ]
    }
  },
  {
    "id": "components-admin-art-slots-js-artPickerHtml-f16f3e0ca9",
    "legacyId": "art-slots-artPickerHtml",
    "name": "artPickerHtml",
    "symbol": "artPickerHtml",
    "file": "components/admin/art-slots.js",
    "line": 86,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render the picker for one art slot: its candidate sources as picture cards,\n  an upload card, other ScreenScraper printings and a way back to automatic.",
      "params": [
        "{string} face - \"front\", \"spine\" or \"back\".",
        "{Object} slot - That face's entry from GET /api/shelf/art.",
        "{Object} [ui={}] - As artSlotsHtml: title, platform, printings, busy, msg."
      ],
      "returns": "{string} Picker HTML (#asPick).",
      "requires": [
        "esc, icon, the .as-* styles."
      ],
      "events": [
        "As artSlotsHtml."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Labels, hints and image URLs are escaped.",
      "examples": [
        "artPickerHtml(\"front\", art.faces.front, { printings: [] });"
      ]
    }
  },
  {
    "id": "components-admin-art-slots-js-paintArtSlots-4b6e2ad996",
    "legacyId": "art-slots-paintArtSlots",
    "name": "paintArtSlots",
    "symbol": "paintArtSlots",
    "file": "components/admin/art-slots.js",
    "line": 131,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Paint the art slots into their section.",
      "params": [
        "{Element} host - The #deArt section's slot host.",
        "{Object} art - GET /api/shelf/art.",
        "{Object} [ui={}] - As artSlotsHtml."
      ],
      "returns": "{void}",
      "requires": [
        "artSlotsHtml."
      ],
      "events": [
        "None; wireArtSlots delegates clicks on the host."
      ],
      "cleanup": "Replaces the host's markup.",
      "escaping": "As artSlotsHtml.",
      "examples": [
        "paintArtSlots(body.querySelector(\"#deArtHost\"), art, state);"
      ]
    }
  },
  {
    "id": "components-admin-art-slots-js-artSectionHtml-b5bfeae9c9",
    "legacyId": "art-slots-artSectionHtml",
    "name": "artSectionHtml",
    "symbol": "artSectionHtml",
    "file": "components/admin/art-slots.js",
    "line": 146,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "The art section's frame in the edit form, before its data arrives.",
      "params": [
        "{Object} row - The copy being edited (its format decides box or cover)."
      ],
      "returns": "{string} Section HTML with an empty #deArtHost.",
      "requires": [
        "esc."
      ],
      "events": [
        "None."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Static text only.",
      "examples": [
        "html += artSectionHtml(row);"
      ]
    }
  },
  {
    "id": "components-admin-component-library-js-renderComponentLibrary-4c35c115ea",
    "legacyId": "component-library-renderComponentLibrary",
    "name": "renderComponentLibrary",
    "symbol": "renderComponentLibrary",
    "file": "components/admin/component-library.js",
    "line": 5,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-DE_GROUPS-59ef9fe609",
    "legacyId": "drawer-edit-DE_GROUPS",
    "name": "DE_GROUPS",
    "symbol": "DE_GROUPS",
    "file": "components/admin/drawer-edit.js",
    "line": 15,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-DE_GAME_MORE-299754431e",
    "legacyId": "drawer-edit-DE_GAME_MORE",
    "name": "DE_GAME_MORE",
    "symbol": "DE_GAME_MORE",
    "file": "components/admin/drawer-edit.js",
    "line": 40,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-DE_ORDER-f7f3c40be5",
    "legacyId": "drawer-edit-DE_ORDER",
    "name": "DE_ORDER",
    "symbol": "DE_ORDER",
    "file": "components/admin/drawer-edit.js",
    "line": 46,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-DE_GAME-de07e296cb",
    "legacyId": "drawer-edit-DE_GAME",
    "name": "DE_GAME",
    "symbol": "DE_GAME",
    "file": "components/admin/drawer-edit.js",
    "line": 56,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-DE_FLAGS-bd2654ebde",
    "legacyId": "drawer-edit-DE_FLAGS",
    "name": "DE_FLAGS",
    "symbol": "DE_FLAGS",
    "file": "components/admin/drawer-edit.js",
    "line": 60,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-DE_NOTE_FACTS-1b63a3ddd3",
    "legacyId": "drawer-edit-DE_NOTE_FACTS",
    "name": "DE_NOTE_FACTS",
    "symbol": "DE_NOTE_FACTS",
    "file": "components/admin/drawer-edit.js",
    "line": 64,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-deShown-6477acac1f",
    "legacyId": "drawer-edit-deShown",
    "name": "deShown",
    "symbol": "deShown",
    "file": "components/admin/drawer-edit.js",
    "line": 70,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-drawerModeHtml-64ede76a49",
    "legacyId": "drawer-edit-drawerModeHtml",
    "name": "drawerModeHtml",
    "symbol": "drawerModeHtml",
    "file": "components/admin/drawer-edit.js",
    "line": 91,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render the drawer's View / Edit switch for one Games-sheet copy.",
      "params": [
        "{Object} row - The drawer's row; needs `_k`.",
        "{\"view\"|\"edit\"} mode - Which side is pressed."
      ],
      "returns": "{string} Switch HTML, or \"\" for the public and for rows with no single copy to edit.",
      "requires": [
        "IS_ADMIN, drawerSheet, esc, icon and the .de-mode styles."
      ],
      "events": [
        "Buttons carry data-de-mode=\"view|edit\" and data-de-log; static/edits.js wires them."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "No row data is interpolated.",
      "examples": [
        "html += drawerModeHtml(row, \"view\");"
      ]
    }
  },
  {
    "id": "components-admin-drawer-edit-js-deFieldHtml-d364f69875",
    "legacyId": "drawer-edit-deFieldHtml",
    "name": "deFieldHtml",
    "symbol": "deFieldHtml",
    "file": "components/admin/drawer-edit.js",
    "line": 106,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-deGameHtml-4594441cc1",
    "legacyId": "drawer-edit-deGameHtml",
    "name": "deGameHtml",
    "symbol": "deGameHtml",
    "file": "components/admin/drawer-edit.js",
    "line": 151,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render edit mode's \"The game\" section: genre, developer, publisher and\nfranchise, each tagged against the linked source's value with an undo back to it.",
      "params": [
        "{Object} row - The sheet row being edited.",
        "{Object} [game={}] - `{ base, label, copies }`: the source's primary value per\n  column, its name (\"IGDB\"; \"\" when unlinked), and the other rows of the same game."
      ],
      "returns": "{string} A .de-sec section.",
      "requires": [
        "esc, dlist, sheetValues, agProvHtml and the .ag-in / .ag-prov / .de-* styles."
      ],
      "events": [
        "Inputs carry data-de=\"<column>\" data-kind=\"text\" data-de-game; undo buttons carry\n  data-ag-undo=\"<column>\"; the copies checkbox carries data-de-copies."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Values, labels and copy platforms are escaped.",
      "examples": [
        "html += deGameHtml(row, { base: { genre: \"Platform\" }, label: \"IGDB\", copies: [] });"
      ]
    }
  },
  {
    "id": "components-admin-drawer-edit-js-paintDeProv-ce723b34ff",
    "legacyId": "drawer-edit-paintDeProv",
    "name": "paintDeProv",
    "symbol": "paintDeProv",
    "file": "components/admin/drawer-edit.js",
    "line": 181,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Repaint one \"The game\" field's provenance tag after its value changes.",
      "params": [
        "{Element} sec - The .de-game section.",
        "{string} col - The column (genre, developer, publisher, franchise).",
        "{string} value - The field's current text.",
        "{Object} game - `{ base, label }` as given to deGameHtml."
      ],
      "returns": "{void}",
      "requires": [
        "agProvHtml."
      ],
      "events": [
        "None; the caller wires data-ag-undo clicks by delegation."
      ],
      "cleanup": "Replaces the slot's markup.",
      "escaping": "As agProvHtml.",
      "examples": [
        "paintDeProv(sec, \"genre\", input.value, game);"
      ]
    }
  },
  {
    "id": "components-admin-drawer-edit-js-playthroughId-4b014069a3",
    "legacyId": "drawer-edit-playthroughId",
    "name": "playthroughId",
    "symbol": "playthroughId",
    "file": "components/admin/drawer-edit.js",
    "line": 188,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-playthroughRowHtml-7422268e57",
    "legacyId": "drawer-edit-playthroughRowHtml",
    "name": "playthroughRowHtml",
    "symbol": "playthroughRowHtml",
    "file": "components/admin/drawer-edit.js",
    "line": 190,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-playthroughListHtml-8336d89a13",
    "legacyId": "drawer-edit-playthroughListHtml",
    "name": "playthroughListHtml",
    "symbol": "playthroughListHtml",
    "file": "components/admin/drawer-edit.js",
    "line": 216,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render a copy's Finished Games playthroughs, newest first.",
      "params": [
        "{Object[]} rows - Finished Games rows sharing one match key."
      ],
      "returns": "{string} The list, or a one-line empty state.",
      "requires": [
        "esc, fmtDate, fmtHours, ratingClass and the .de-pt styles."
      ],
      "events": [
        "Staged rows carry data-de-unlog=\"<rowId>\"; static/edits.js wires Discard."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Dates, reviews and collection names are escaped.",
      "examples": [
        "host.innerHTML = playthroughListHtml(playthroughsOf(row));"
      ]
    }
  },
  {
    "id": "components-admin-drawer-edit-js-playthroughFormHtml-0a4569fe41",
    "legacyId": "drawer-edit-playthroughFormHtml",
    "name": "playthroughFormHtml",
    "symbol": "playthroughFormHtml",
    "file": "components/admin/drawer-edit.js",
    "line": 240,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render the playthrough form: log a new one for a copy, or edit one already logged.",
      "params": [
        "{Object} row - The Games-sheet row being finished.",
        "{Object} [hints={}] - Optional prefill hints.",
        "{number} [hints.hours] - A play-time suggestion shown as the placeholder (HowLongToBeat).",
        "{Object} [pt] - A Finished Games row to edit instead of logging a new one. A sheet\n  row's finish date is shown but locked: it is how the row is told apart from other runs."
      ],
      "returns": "{string} Form HTML with inputs named by data-pt=\"<Finished Games column>\".",
      "requires": [
        "esc, todayISO, dlist, sheetValues, deShown and the .de-log / .ed-f styles."
      ],
      "events": [
        "Buttons carry data-pt-save and data-pt-cancel; an edit form carries data-pt-edit\n  with the playthrough's id; static/edits.js wires them."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Every prefilled value is escaped.",
      "examples": [
        "host.innerHTML = playthroughFormHtml(row, { hours: 27 });\nhost.innerHTML = playthroughFormHtml(row, {}, playthrough);"
      ]
    }
  },
  {
    "id": "components-admin-drawer-edit-js-orderEditHtml-1de096448f",
    "legacyId": "drawer-edit-orderEditHtml",
    "name": "orderEditHtml",
    "symbol": "orderEditHtml",
    "file": "components/admin/drawer-edit.js",
    "line": 305,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render the drawer's edit mode for one On Order row.",
      "params": [
        "{Object} row - The order row; its cells prefill the form."
      ],
      "returns": "{string} The edit panel and its sticky save bar, in the same shape as drawerEditHtml.",
      "requires": [
        "esc, icon, deFieldHtml, dlist, sheetValues and the .de-* / .ed-* styles."
      ],
      "events": [
        "Inputs carry data-de=\"<column>\"; the bar has data-de-save and data-de-discard."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Every value is escaped by deFieldHtml.",
      "examples": [
        "body.innerHTML = orderEditHtml(orderRow);"
      ]
    }
  },
  {
    "id": "components-admin-drawer-edit-js-drawerEditHtml-99ee9df14e",
    "legacyId": "drawer-edit-drawerEditHtml",
    "name": "drawerEditHtml",
    "symbol": "drawerEditHtml",
    "file": "components/admin/drawer-edit.js",
    "line": 336,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render the drawer's edit mode for one Games-sheet copy.",
      "params": [
        "{Object} row - The row being edited; its current cells prefill the form.",
        "{Object} [ctx={}] - Optional render context.",
        "{Object[]} [ctx.playthroughs=[]] - Finished Games rows sharing the row's match key.",
        "{boolean} [ctx.logOpen=false] - Open the \"Log a finished game\" form.",
        "{number} [ctx.hours] - A HowLongToBeat hint for the log form."
      ],
      "returns": "{string} The edit panel and its sticky save bar.",
      "requires": [
        "esc, icon, fmtDate, fmtHours, ratingClass, dlist, sheetValues, STATUS_VALUES,\nPRIORITY_VALUES and the .de-* / .ed-* styles."
      ],
      "events": [
        "Inputs carry data-de=\"<column>\"; the bar has data-de-save and data-de-discard;\nstatic/edits.js diffs, posts and leaves the mode."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Every cell value is escaped; Notes and reviews are shown as text.",
      "examples": [
        "body.innerHTML = heroHtml(row, title) + drawerEditHtml(row, { playthroughs });"
      ]
    }
  },
  {
    "id": "components-admin-drawer-edit-js-logButtonHtml-4d47dc8c1d",
    "legacyId": "drawer-edit-logButtonHtml",
    "name": "logButtonHtml",
    "symbol": "logButtonHtml",
    "file": "components/admin/drawer-edit.js",
    "line": 370,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-drawer-edit-js-mountDrawerEdit-321f78859b",
    "legacyId": "drawer-edit-mountDrawerEdit",
    "name": "mountDrawerEdit",
    "symbol": "mountDrawerEdit",
    "file": "components/admin/drawer-edit.js",
    "line": 389,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Paint the drawer body in edit mode: hero, View / Edit switch and the form.",
      "params": [
        "{Element} body - The drawer body (#drawerBody); its content is replaced.",
        "{Object} row - The copy being edited.",
        "{string} title - Its display title, unescaped.",
        "{Object} [ctx={}] - Passed to drawerEditHtml (playthroughs, logOpen, hours, game);\n  `ctx.sheet === \"onOrder\"` paints orderEditHtml instead."
      ],
      "returns": "{void}",
      "requires": [
        "heroHtml, drawerModeHtml, drawerEditHtml."
      ],
      "events": [
        "None; static/edits.js wires the painted controls (wireDrawerEdit)."
      ],
      "cleanup": "Replaces the body's markup; the drawer's own lifecycle owns the host.",
      "escaping": "The title is escaped here; everything else by the builders.",
      "examples": [
        "mountDrawerEdit($(\"#drawerBody\"), row, row.title, { playthroughs });"
      ]
    }
  },
  {
    "id": "components-admin-drawer-edit-js-paintPlaythroughs-42e94a95b5",
    "legacyId": "drawer-edit-paintPlaythroughs",
    "name": "paintPlaythroughs",
    "symbol": "paintPlaythroughs",
    "file": "components/admin/drawer-edit.js",
    "line": 406,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Repaint a copy's playthrough list in place.",
      "params": [
        "{Element} host - The #dePtsHost element.",
        "{Object[]} rows - Finished Games rows for the copy."
      ],
      "returns": "{void}",
      "requires": [
        "playthroughListHtml."
      ],
      "events": [
        "None; the caller re-wires data-de-unlog buttons."
      ],
      "cleanup": "Replaces the host's markup.",
      "escaping": "As playthroughListHtml.",
      "examples": [
        "paintPlaythroughs(list, playthroughsOf(row));"
      ]
    }
  },
  {
    "id": "components-admin-drawer-edit-js-paintLogHost-ceb3e8f1a6",
    "legacyId": "drawer-edit-paintLogHost",
    "name": "paintLogHost",
    "symbol": "paintLogHost",
    "file": "components/admin/drawer-edit.js",
    "line": 425,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Show the \"Log a finished game\" form, or the button that opens it.",
      "params": [
        "{Element} host - The #deLogHost element.",
        "{Object} row - The copy being finished.",
        "{boolean} open - The form (true) or the button (false).",
        "{Object} [hints={}] - Passed to playthroughFormHtml.",
        "{Object} [pt] - A playthrough to edit instead of logging a new one."
      ],
      "returns": "{void}",
      "requires": [
        "playthroughFormHtml."
      ],
      "events": [
        "None; the caller wires data-de-log, data-pt-save and data-pt-cancel."
      ],
      "cleanup": "Replaces the host's markup, discarding anything typed into a closed form.",
      "escaping": "As playthroughFormHtml.",
      "examples": [
        "paintLogHost(host, row, true, { hours: 27 });"
      ]
    }
  },
  {
    "id": "components-admin-edits-js-editsQuickHtml-6b7572f826",
    "legacyId": "edits-editsQuickHtml",
    "name": "editsQuickHtml",
    "symbol": "editsQuickHtml",
    "file": "components/admin/edits.js",
    "line": 9,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-edits-js-editsModal-64e4a30ee3",
    "legacyId": "edits-editsModal",
    "name": "editsModal",
    "symbol": "editsModal",
    "file": "components/admin/edits.js",
    "line": 57,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-edits-js-AG_GAME_FIELDS-9e23a05399",
    "legacyId": "edits-AG_GAME_FIELDS",
    "name": "AG_GAME_FIELDS",
    "symbol": "AG_GAME_FIELDS",
    "file": "components/admin/edits.js",
    "line": 78,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-edits-js-AG_PICK_VALUES-7085e4b208",
    "legacyId": "edits-AG_PICK_VALUES",
    "name": "AG_PICK_VALUES",
    "symbol": "AG_PICK_VALUES",
    "file": "components/admin/edits.js",
    "line": 85,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-edits-js-AG_SOURCES-eaeb3ff726",
    "legacyId": "edits-AG_SOURCES",
    "name": "AG_SOURCES",
    "symbol": "AG_SOURCES",
    "file": "components/admin/edits.js",
    "line": 89,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-edits-js-AG_PER_SOURCE-913cc8a7fe",
    "legacyId": "edits-AG_PER_SOURCE",
    "name": "AG_PER_SOURCE",
    "symbol": "AG_PER_SOURCE",
    "file": "components/admin/edits.js",
    "line": 91,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-edits-js-agProvHtml-e61c48e16c",
    "legacyId": "edits-agProvHtml",
    "name": "agProvHtml",
    "symbol": "agProvHtml",
    "file": "components/admin/edits.js",
    "line": 93,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-edits-js-addGameFieldsHtml-d0d6869ecf",
    "legacyId": "edits-addGameFieldsHtml",
    "name": "addGameFieldsHtml",
    "symbol": "addGameFieldsHtml",
    "file": "components/admin/edits.js",
    "line": 118,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render the add form's game fields, each tagged with where its value came from.",
      "params": [
        "{Object} values - Field values to show (sheet column keys).",
        "{Object} [base={}] - The linked source's values; a field equal to its base is tagged with the source.",
        "{string} [label=\"\"] - The source's name (\"IGDB\", \"Steam\"\u2026); \"\" for a game you fill in yourself.",
        "{string[]} [names] - Only these columns (an order takes just the title); all by default."
      ],
      "returns": "{string} The fields grid: genre and release region as pick-or-type dropdowns, the rest\n  text boxes with datalists of the sheet's own vocabulary.",
      "requires": [
        "esc, icon, dlist, sheetValues, pickOrTypeHtml and the .ag-* / .ed-* styles."
      ],
      "events": [
        "Text boxes carry name=\"<column>\" and data-ag-field; dropdowns need wirePickOrType;\n  undo buttons carry data-ag-undo=\"<column>\"."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Every value and label is escaped.",
      "examples": [
        "host.innerHTML = addGameFieldsHtml(hit.fields, hit.fields, \"IGDB\");"
      ]
    }
  },
  {
    "id": "components-admin-edits-js-addHitHtml-9bf1d03910",
    "legacyId": "edits-addHitHtml",
    "name": "addHitHtml",
    "symbol": "addHitHtml",
    "file": "components/admin/edits.js",
    "line": 146,
    "category": "Admin & editing",
    "tab": "health",
    "contract": {
      "summary": "Render one add-form candidate (a search hit or a resolved link).",
      "params": [
        "{Object} hit - A candidate from /api/games/search or /api/games/resolve-link\n  (`busy` while its page is being read, `err` if that failed).",
        "{number} i - Its index, written to data-i.",
        "{Object} [opts={}] - Display state.",
        "{boolean} [opts.on=false] - The picked result."
      ],
      "returns": "{string} A result button.",
      "requires": [
        "esc, icon, IMG and the .ed-hit styles."
      ],
      "events": [
        "The caller wires clicks on .ed-hit."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Names, years, statuses and platforms are escaped; cover URLs are escaped attributes.",
      "examples": [
        "results.innerHTML = body.results.map(addHitHtml).join(\"\");"
      ]
    }
  },
  {
    "id": "components-admin-edits-js-openAddOrder-70e3db765c",
    "legacyId": "edits-openAddOrder",
    "name": "openAddOrder",
    "symbol": "openAddOrder",
    "file": "components/admin/edits.js",
    "line": 162,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-edits-js-openAddGame-04d79d0a2a",
    "legacyId": "edits-openAddGame",
    "name": "openAddGame",
    "symbol": "openAddGame",
    "file": "components/admin/edits.js",
    "line": 164,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-edits-js-openPendingEdits-9664a805d9",
    "legacyId": "edits-openPendingEdits",
    "name": "openPendingEdits",
    "symbol": "openPendingEdits",
    "file": "components/admin/edits.js",
    "line": 511,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-health-js-healthRowHtml-c323782265",
    "legacyId": "health-healthRowHtml",
    "name": "healthRowHtml",
    "symbol": "healthRowHtml",
    "file": "components/admin/health.js",
    "line": 5,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-health-js-healthPager-751b82d2d7",
    "legacyId": "health-healthPager",
    "name": "healthPager",
    "symbol": "healthPager",
    "file": "components/admin/health.js",
    "line": 23,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-health-js-hzMatchDashboard-af99a8a645",
    "legacyId": "health-hzMatchDashboard",
    "name": "hzMatchDashboard",
    "symbol": "hzMatchDashboard",
    "file": "components/admin/health.js",
    "line": 36,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-health-js-renderHealth-9830e3ee10",
    "legacyId": "health-renderHealth",
    "name": "renderHealth",
    "symbol": "renderHealth",
    "file": "components/admin/health.js",
    "line": 54,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-admin-mapping-controls-js-mapControlHtml-65158d8f4a",
    "legacyId": "mapping-controls-mapControlHtml",
    "name": "mapControlHtml",
    "symbol": "mapControlHtml",
    "file": "components/admin/mapping-controls.js",
    "line": 3,
    "category": "Admin & editing",
    "tab": "health"
  },
  {
    "id": "components-collections-challenges-js-chRing-2b291c57bb",
    "legacyId": "challenges-chRing",
    "name": "chRing",
    "symbol": "chRing",
    "file": "components/collections/challenges.js",
    "line": 6,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chCardHtml-94842125de",
    "legacyId": "challenges-chCardHtml",
    "name": "chCardHtml",
    "symbol": "chCardHtml",
    "file": "components/collections/challenges.js",
    "line": 15,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chGameChip-f846820f02",
    "legacyId": "challenges-chGameChip",
    "name": "chGameChip",
    "symbol": "chGameChip",
    "file": "components/collections/challenges.js",
    "line": 36,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chTimelineHtml-8c9fb19934",
    "legacyId": "challenges-chTimelineHtml",
    "name": "chTimelineHtml",
    "symbol": "chTimelineHtml",
    "file": "components/collections/challenges.js",
    "line": 50,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chClearedTimeline-3f93e58f33",
    "legacyId": "challenges-chClearedTimeline",
    "name": "chClearedTimeline",
    "symbol": "chClearedTimeline",
    "file": "components/collections/challenges.js",
    "line": 78,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chPathsHtml-1228d9bae8",
    "legacyId": "challenges-chPathsHtml",
    "name": "chPathsHtml",
    "symbol": "chPathsHtml",
    "file": "components/collections/challenges.js",
    "line": 93,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chBucketList-4c22d8d599",
    "legacyId": "challenges-chBucketList",
    "name": "chBucketList",
    "symbol": "chBucketList",
    "file": "components/collections/challenges.js",
    "line": 116,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chLedgerHtml-a4aa826d42",
    "legacyId": "challenges-chLedgerHtml",
    "name": "chLedgerHtml",
    "symbol": "chLedgerHtml",
    "file": "components/collections/challenges.js",
    "line": 151,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chDrawerHtml-d797cb55ce",
    "legacyId": "challenges-chDrawerHtml",
    "name": "chDrawerHtml",
    "symbol": "chDrawerHtml",
    "file": "components/collections/challenges.js",
    "line": 181,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-fillChallengeDrawer-421cb1dd18",
    "legacyId": "challenges-fillChallengeDrawer",
    "name": "fillChallengeDrawer",
    "symbol": "fillChallengeDrawer",
    "file": "components/collections/challenges.js",
    "line": 219,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-renderChallenges-df521507ee",
    "legacyId": "challenges-renderChallenges",
    "name": "renderChallenges",
    "symbol": "renderChallenges",
    "file": "components/collections/challenges.js",
    "line": 233,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chEditorHtml-36e2b04425",
    "legacyId": "challenges-chEditorHtml",
    "name": "chEditorHtml",
    "symbol": "chEditorHtml",
    "file": "components/collections/challenges.js",
    "line": 361,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-challenges-js-chPreview-10592b6d8e",
    "legacyId": "challenges-chPreview",
    "name": "chPreview",
    "symbol": "chPreview",
    "file": "components/collections/challenges.js",
    "line": 441,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-collections-js-collectionBadgeHtml-b7b4232b73",
    "legacyId": "collections-collectionBadgeHtml",
    "name": "collectionBadgeHtml",
    "symbol": "collectionBadgeHtml",
    "file": "components/collections/collections.js",
    "line": 8,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-collections-js-collectionSectionHtml-1bfedbf91f",
    "legacyId": "collections-collectionSectionHtml",
    "name": "collectionSectionHtml",
    "symbol": "collectionSectionHtml",
    "file": "components/collections/collections.js",
    "line": 16,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-groupStatsHtml-3d810715bb",
    "legacyId": "groups-groupStatsHtml",
    "name": "groupStatsHtml",
    "symbol": "groupStatsHtml",
    "file": "components/collections/groups.js",
    "line": 8,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-groupCardStats-a54639a74a",
    "legacyId": "groups-groupCardStats",
    "name": "groupCardStats",
    "symbol": "groupCardStats",
    "file": "components/collections/groups.js",
    "line": 24,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-groupCardHtml-eb954627a8",
    "legacyId": "groups-groupCardHtml",
    "name": "groupCardHtml",
    "symbol": "groupCardHtml",
    "file": "components/collections/groups.js",
    "line": 32,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-groupFavHtml-f1d9355354",
    "legacyId": "groups-groupFavHtml",
    "name": "groupFavHtml",
    "symbol": "groupFavHtml",
    "file": "components/collections/groups.js",
    "line": 57,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-groupGameRow-8d86b8c78e",
    "legacyId": "groups-groupGameRow",
    "name": "groupGameRow",
    "symbol": "groupGameRow",
    "file": "components/collections/groups.js",
    "line": 85,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-renderGroups-2dfbb248af",
    "legacyId": "groups-renderGroups",
    "name": "renderGroups",
    "symbol": "renderGroups",
    "file": "components/collections/groups.js",
    "line": 120,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-_renderGroups-d7745ead86",
    "legacyId": "groups-_renderGroups",
    "name": "_renderGroups",
    "symbol": "_renderGroups",
    "file": "components/collections/groups.js",
    "line": 125,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-renderGroupMenu-6131ce6287",
    "legacyId": "groups-renderGroupMenu",
    "name": "renderGroupMenu",
    "symbol": "renderGroupMenu",
    "file": "components/collections/groups.js",
    "line": 218,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-GROUP_ART-02f88d18e8",
    "legacyId": "groups-GROUP_ART",
    "name": "GROUP_ART",
    "symbol": "GROUP_ART",
    "file": "components/collections/groups.js",
    "line": 252,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-requestGroupCovers-4a241bac46",
    "legacyId": "groups-requestGroupCovers",
    "name": "requestGroupCovers",
    "symbol": "requestGroupCovers",
    "file": "components/collections/groups.js",
    "line": 262,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-groups-js-patchGroupCovers-5c4fb9fc33",
    "legacyId": "groups-patchGroupCovers",
    "name": "patchGroupCovers",
    "symbol": "patchGroupCovers",
    "file": "components/collections/groups.js",
    "line": 275,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-subplatform-js-spMountEditor-7e2c518819",
    "legacyId": "subplatform-spMountEditor",
    "name": "spMountEditor",
    "symbol": "spMountEditor",
    "file": "components/collections/subplatform.js",
    "line": 8,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-subplatform-js-spPaintEditor-3a2f8f3a82",
    "legacyId": "subplatform-spPaintEditor",
    "name": "spPaintEditor",
    "symbol": "spPaintEditor",
    "file": "components/collections/subplatform.js",
    "line": 17,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-subplatform-js-spEditorHtml-22d4b4a153",
    "legacyId": "subplatform-spEditorHtml",
    "name": "spEditorHtml",
    "symbol": "spEditorHtml",
    "file": "components/collections/subplatform.js",
    "line": 27,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-subplatform-js-spRuleRowHtml-38fcd161b6",
    "legacyId": "subplatform-spRuleRowHtml",
    "name": "spRuleRowHtml",
    "symbol": "spRuleRowHtml",
    "file": "components/collections/subplatform.js",
    "line": 49,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-subplatform-js-spRuleEditHtml-d368a6a6dd",
    "legacyId": "subplatform-spRuleEditHtml",
    "name": "spRuleEditHtml",
    "symbol": "spRuleEditHtml",
    "file": "components/collections/subplatform.js",
    "line": 67,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-subplatform-js-spOpt-682b5dac0e",
    "legacyId": "subplatform-spOpt",
    "name": "spOpt",
    "symbol": "spOpt",
    "file": "components/collections/subplatform.js",
    "line": 96,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-subplatform-js-spOpts-075d45b9e8",
    "legacyId": "subplatform-spOpts",
    "name": "spOpts",
    "symbol": "spOpts",
    "file": "components/collections/subplatform.js",
    "line": 99,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-collections-subplatform-js-spPartHtml-6f91a8af46",
    "legacyId": "subplatform-spPartHtml",
    "name": "spPartHtml",
    "symbol": "spPartHtml",
    "file": "components/collections/subplatform.js",
    "line": 103,
    "category": "Collections & challenges",
    "tab": "groups"
  },
  {
    "id": "components-controls-data-js-searchField-7bc5120e6c",
    "legacyId": "data-searchField",
    "name": "searchField",
    "symbol": "searchField",
    "file": "components/controls/data.js",
    "line": 22,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Render a search input with the shared search icon.",
      "params": [
        "{string} id - Trusted, unique input ID.",
        "{string} placeholder - Escaped placeholder text.",
        "{string|number} [value=\"\"] - Initial field value.",
        "{string} [cls=\"\"] - Trusted wrapper classes."
      ],
      "returns": "{string} A .field wrapper and type=\"search\" input.",
      "requires": [
        "escapeHtml; i-search sprite symbol and .field styles."
      ],
      "events": [
        "Caller wires input/change events and supplies an accessible label; placeholder alone is not a label."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "placeholder and value are escaped. id and cls are interpolated unchanged and must be application constants.",
      "examples": [
        "host.innerHTML = '<label for=\"gameQuery\">Search games</label>' + searchField(\"gameQuery\", \"Title\u2026\");"
      ]
    }
  },
  {
    "id": "components-controls-dialog-js-uiDialogStack-6837361db2",
    "legacyId": "dialog-uiDialogStack",
    "name": "uiDialogStack",
    "symbol": "uiDialogStack",
    "file": "components/controls/dialog.js",
    "line": 5,
    "category": "Controls & dialogs",
    "tab": "home"
  },
  {
    "id": "components-controls-dialog-js-openUiDialog-6e0efe851a",
    "legacyId": "dialog-openUiDialog",
    "name": "openUiDialog",
    "symbol": "openUiDialog",
    "file": "components/controls/dialog.js",
    "line": 29,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Open the standard modal or prompt shell using the shared dialog lifecycle.",
      "params": [
        "{Object} options - Dialog configuration.",
        "{string} options.html - Trusted dialog contents.",
        "{\"modal\"|\"prompt\"} [options.family=\"modal\"] - Prompt uses .np-*; other values use .ce-* and a close button.",
        "{string} [options.className=\"\"] - Extra scrim classes.",
        "{string} [options.panelClass=\"\"] - Extra panel classes.",
        "{string} [options.label=\"\"] - Accessible name; supply a label or label content appropriately.",
        "{string} [options.role=\"dialog\"] - ARIA role, usually dialog or alertdialog.",
        "{function(*):void} [options.onClose=()=>{}] - Called once with the close result.",
        "{*} [options.dismissValue=null] - Result used for Escape, backdrop or the close button.",
        "{function(*):(boolean|Promise<boolean>)} [options.canDismiss=null] - Asked before Escape, backdrop, the close button or dismiss() closes; resolve false to keep the dialog open (e.g. after a uiConfirm about unsaved edits). close() never asks."
      ],
      "returns": "{{host: HTMLElement, close: function(*):void, dismiss: function(*):Promise<void>}} Dialog handle; close(result) is idempotent and unconditional, dismiss(result) asks canDismiss first.",
      "requires": [
        "escapeHtml, mountUiDialog; .ce-* or .np-* styles; app syncScrollLock when available."
      ],
      "events": [
        "Only the top dialog handles Escape/backdrop. Caller owns initial focus, form actions and content handlers. This helper does not trap Tab focus."
      ],
      "cleanup": "Always call close(), including on route teardown or host replacement. It removes the host/listeners, updates scroll locking, invokes onClose and restores prior focus when connected.",
      "escaping": "html is trusted renderer output. label, role and panelClass are escaped; className is assigned through the DOM className property.",
      "examples": [
        "const dialog = openUiDialog({ html: \"<h3>Details</h3>\", label: \"Details\" });\ndialog.host.querySelector(\".ce-x\").focus();\n// On route teardown:\ndialog.close();"
      ]
    }
  },
  {
    "id": "components-controls-dialog-js-mountUiDialog-229ea2ae72",
    "legacyId": "dialog-mountUiDialog",
    "name": "mountUiDialog",
    "symbol": "mountUiDialog",
    "file": "components/controls/dialog.js",
    "line": 62,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Adopt a specialized dialog shell into the shared lifecycle.",
      "params": [
        "{HTMLElement} host - Scrim with a role=dialog or role=alertdialog descendant; mount each host only once.",
        "{Object} [options={}] - Lifecycle hooks.",
        "{function(*):void} [options.onClose=()=>{}] - Called once after removal.",
        "{*} [options.dismissValue=null] - Default close result.",
        "{string} [options.backdropEvent=\"click\"] - Backdrop dismissal event; standard modals use mousedown.",
        "{function(*):HTMLElement|null} [options.returnFocus=null] - Resolve a focus target after close; otherwise use the initially focused element.",
        "{function(*):(boolean|Promise<boolean>)} [options.canDismiss=null] - Asked before an Escape/backdrop dismissal or dismiss(); resolve false to stay open. Not asked by close(). While it is pending, further dismissals are ignored."
      ],
      "returns": "{{host: HTMLElement, close: function(*):void, dismiss: function(*):Promise<void>}} close() removes unconditionally and is idempotent; dismiss() is the user's \"go away\", which canDismiss may refuse.",
      "requires": [
        "Browser document; uiDialogStack from this file; optional syncScrollLock. Caller supplies shell styles."
      ],
      "events": [
        "Connected hosts retain their parent; detached hosts are appended to body. Captures top-dialog Escape and backdrop events; caller wires close buttons. Does not trap Tab focus."
      ],
      "cleanup": "Use close() before removing the host or leaving its route. Caller must clear its own timers/subscriptions in onClose. Keeping a mounted host across a repaint preserves stack position.",
      "escaping": "Does not sanitize supplied DOM; construct the shell with escaped external content.",
      "examples": [
        "const dialog = mountUiDialog(host, { onClose: () => clearTimeout(timer) });\nhost.querySelector(\"[data-close]\").onclick = () => dialog.close();"
      ]
    }
  },
  {
    "id": "components-controls-dialog-js-uiPrompt-9798614cc5",
    "legacyId": "dialog-uiPrompt",
    "name": "uiPrompt",
    "symbol": "uiPrompt",
    "file": "components/controls/dialog.js",
    "line": 131,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Ask for a trimmed name using the shared prompt dialog.",
      "params": [
        "{Object} [options={}] - Prompt options.",
        "{string} [options.title=\"\"] - Input label and dialog name.",
        "{string} [options.value=\"\"] - Initial input value; focused and selected on the next frame.",
        "{string} [options.placeholder=\"\"] - Input hint.",
        "{string} [options.ok=\"Save\"] - Submit label.",
        "{number} [options.maxlength=40] - Trusted positive integer character limit."
      ],
      "returns": "{Promise<string|null>} Trimmed nonempty name, or null for dismissal/empty input.",
      "requires": [
        "openUiDialog, escapeHtml and prompt styles."
      ],
      "events": [
        "Enter submits; Cancel, Escape and backdrop dismiss. Only one #npInput prompt should be open at a time."
      ],
      "cleanup": "The dialog closes itself on completion and removes its listeners. No external close handle is returned.",
      "escaping": "Labels and placeholder are escaped; value is assigned via input.value. maxlength is a trusted numeric attribute.",
      "examples": [
        "const name = await uiPrompt({ title: \"Name this collection\", value: \"Favorites\" });\nif (name !== null) saveName(name);"
      ]
    }
  },
  {
    "id": "components-controls-dialog-js-uiConfirm-75781f07ed",
    "legacyId": "dialog-uiConfirm",
    "name": "uiConfirm",
    "symbol": "uiConfirm",
    "file": "components/controls/dialog.js",
    "line": 176,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Ask a yes/no question using the shared confirmation dialog.",
      "params": [
        "{Object} [options={}] - Confirmation options.",
        "{string} [options.title=\"\"] - Accessible dialog name.",
        "{string} [options.body=\"\"] - Plain message text.",
        "{string} [options.ok=\"OK\"] - Confirm label.",
        "{string} [options.cancel=\"Cancel\"] - Cancel label.",
        "{boolean} [options.danger=false] - Destructive-action appearance."
      ],
      "returns": "{Promise<boolean>} True on confirmation; false on Cancel, Escape or backdrop dismissal.",
      "requires": [
        "openUiDialog, escapeHtml and prompt styles."
      ],
      "events": [
        "Focuses the confirm button on the next frame; Enter confirms. Callers perform any business action only after awaiting the result."
      ],
      "cleanup": "The dialog closes itself and removes its listeners; no external close handle is returned.",
      "escaping": "All text is escaped. body does not accept HTML.",
      "examples": [
        "if (await uiConfirm({ title: \"Delete collection?\", body: \"This removes the collection.\", danger: true })) deleteCollection();"
      ]
    }
  },
  {
    "id": "components-controls-pager-js-createPager-6564e7170c",
    "legacyId": "pager-createPager",
    "name": "createPager",
    "symbol": "createPager",
    "file": "components/controls/pager.js",
    "line": 21,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Build pagination controls while the caller owns page state and rerendering.",
      "params": [
        "{Object} options - Required pagination configuration.",
        "{number} options.page - Current one-based integer page, within the page range.",
        "{number} options.pages - Total integer pages; controls are empty when pages <= 1.",
        "{function(number):void} options.onChange - Update state and rerender the pager for the new page.",
        "{HTMLElement} [options.host=document.createElement(\"div\")] - Existing or newly created host; its children are replaced."
      ],
      "returns": "{HTMLElement} The host with .pager; append it if it was newly created.",
      "requires": [
        "Browser DOM and .pager/.page-jump styles."
      ],
      "events": [
        "Buttons, Enter, and blur call onChange with a clamped page. An unchanged page does not call it; Enter followed by blur does not double-navigate."
      ],
      "cleanup": "Handlers belong to the generated children. Reuse the host on rerender or remove it on teardown; no document listeners are installed.",
      "escaping": "page and pages must be trusted finite integers; they are interpolated into input attributes. Button labels use textContent.",
      "examples": [
        "const draw = page => createPager({ host, page, pages: 12, onChange: draw });\ndraw(1);"
      ]
    }
  },
  {
    "id": "components-controls-primitives-js-buttonHtml-2c81559f8a",
    "legacyId": "primitives-buttonHtml",
    "name": "buttonHtml",
    "symbol": "buttonHtml",
    "file": "components/controls/primitives.js",
    "line": 25,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Render a text action button; use an anchor for navigation.",
      "params": [
        "{string|number} label - Visible text; nullish values become an empty label.",
        "{Object} [options={}] - Optional button attributes.",
        "{string} [options.id=\"\"] - Unique ID for caller wiring.",
        "{\"default\"|\"ghost\"|\"danger\"} [options.variant=\"default\"] - Unknown variants throw TypeError.",
        "{boolean} [options.disabled=false] - Native disabled state.",
        "{string} [options.title=\"\"] - Optional tooltip.",
        "{Object<string,*>} [options.data={}] - data-* suffixes and values for delegated wiring of repeated buttons, where an ID can't be unique; keys must match /^[a-z][a-z0-9-]*$/ (invalid keys throw TypeError)."
      ],
      "returns": "{string} HTML for a type=\"button\" control.",
      "requires": [
        "escapeHtml from foundations/core.js; shared .btn styles."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Text and attribute values are escaped; do not pass markup as labels.",
      "examples": [
        "host.innerHTML = buttonHtml(\"Save\", { id: \"save\", disabled: busy });\nhost.querySelector(\"#save\").onclick = save;",
        "list.innerHTML = rows.map((r) => buttonHtml(\"Edit\", { data: { \"row-edit\": r.id } })).join(\"\");"
      ]
    }
  },
  {
    "id": "components-controls-primitives-js-chipHtml-a2d9c9ce07",
    "legacyId": "primitives-chipHtml",
    "name": "chipHtml",
    "symbol": "chipHtml",
    "file": "components/controls/primitives.js",
    "line": 48,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Render metadata or a delegated facet chip.",
      "params": [
        "{string|number} value - Chip text and facet value; nullish values become empty.",
        "{Object} [options={}] - Chip options.",
        "{string} [options.facet=\"\"] - Facet key; empty renders a non-interactive span."
      ],
      "returns": "{string} Chip span, with data-fk/data-fv when a facet is provided.",
      "requires": [
        "escapeHtml; .chip styles; app facet delegation for interactive chips."
      ],
      "events": [
        "Facet clicks are handled by app delegation, not this builder."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Text and attribute values are escaped; do not pass markup as labels.",
      "examples": [
        "chipHtml(\"Adventure\", { facet: \"genre\" });"
      ]
    }
  },
  {
    "id": "components-controls-primitives-js-chips-21161f7f6f",
    "legacyId": "primitives-chips",
    "name": "chips",
    "symbol": "chips",
    "file": "components/controls/primitives.js",
    "line": 67,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Wrap a collection of metadata or facet chips.",
      "params": [
        "{Array<string|number>|null} arr - Chip values; absent or empty returns an empty string.",
        "{string} [fk] - Optional facet key shared by every chip."
      ],
      "returns": "{string} A .chips wrapper or an empty string.",
      "requires": [
        "chipHtml from this file."
      ],
      "events": [
        "Delegated facet behavior is inherited from chipHtml."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Text and attribute values are escaped; do not pass markup as labels.",
      "examples": [
        "chips([\"Adventure\", \"Puzzle\"], \"genre\");"
      ]
    }
  },
  {
    "id": "components-controls-primitives-js-emptyState-251c4b4f01",
    "legacyId": "primitives-emptyState",
    "name": "emptyState",
    "symbol": "emptyState",
    "file": "components/controls/primitives.js",
    "line": 88,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Render an empty-results message with an optional action.",
      "params": [
        "{string} title - Main message.",
        "{string} hint - Supporting message.",
        "{string|null} [action] - Action label; omitted or empty hides the button.",
        "{Object} [options={}] - Action options.",
        "{string} [options.actionId=\"emptyAction\"] - Use a unique ID when multiple empty states coexist."
      ],
      "returns": "{string} Empty-state HTML.",
      "requires": [
        "icon, escapeHtml, buttonHtml; i-library sprite symbol and .empty styles."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Text and attribute values are escaped; do not pass markup as labels.",
      "examples": [
        "host.innerHTML = emptyState(\"No games\", \"Try another filter.\", \"Reset\", { actionId: \"resetFilters\" });\nhost.querySelector(\"#resetFilters\").onclick = resetFilters;"
      ]
    }
  },
  {
    "id": "components-controls-primitives-js-PICK_OTHER-f789697faf",
    "legacyId": "primitives-PICK_OTHER",
    "name": "PICK_OTHER",
    "symbol": "PICK_OTHER",
    "file": "components/controls/primitives.js",
    "line": 98,
    "category": "Controls & dialogs",
    "tab": "home"
  },
  {
    "id": "components-controls-primitives-js-pickOrTypeHtml-5e22bb4d86",
    "legacyId": "primitives-pickOrTypeHtml",
    "name": "pickOrTypeHtml",
    "symbol": "pickOrTypeHtml",
    "file": "components/controls/primitives.js",
    "line": 118,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Render a dropdown of known values that can switch to a text box for a new one.",
      "params": [
        "{string} name - The form name; the select holds it, or the text box once \"Other\u2026\" is picked.",
        "{Array<string|{label:string,values:string[]}>} values - Options in order; an object is an optgroup.\n  Blanks and repeats are dropped (the first occurrence wins).",
        "{Object} [options={}] - Display state.",
        "{string} [options.value=\"\"] - Selected value; one not in the list is added as the first option.",
        "{boolean} [options.blank=true] - Start with an empty option.",
        "{string} [options.placeholder=\"\"] - Placeholder for the text box."
      ],
      "returns": "{string} A select and a hidden text box, to sit inside the field's label.",
      "requires": [
        "escapeHtml from foundations/core.js; wirePickOrType on the inserted DOM; .ed-f styles."
      ],
      "events": [
        "wirePickOrType swaps the name to the text box on \"Other\u2026\" and back when it is left empty."
      ],
      "cleanup": "No resources are allocated; listeners live on the inserted nodes.",
      "escaping": "Values, labels and the placeholder are escaped.",
      "examples": [
        "host.innerHTML = `<label class=\"ed-f\"><span>Vendor</span>${pickOrTypeHtml(\"vendor\", vendors)}</label>`;\nwirePickOrType(host, () => validate());"
      ]
    }
  },
  {
    "id": "components-controls-primitives-js-wirePickOrType-b02c982231",
    "legacyId": "primitives-wirePickOrType",
    "name": "wirePickOrType",
    "symbol": "wirePickOrType",
    "file": "components/controls/primitives.js",
    "line": 150,
    "category": "Controls & dialogs",
    "tab": "home",
    "contract": {
      "summary": "Wire every pick-or-type dropdown under a root.",
      "params": [
        "{Element} root - Holds controls rendered by pickOrTypeHtml.",
        "{Function} [onChange] - Called with the form name after any pick or edit."
      ],
      "returns": "{void}",
      "requires": [
        "Markup from pickOrTypeHtml."
      ],
      "events": [
        "\"Other\u2026\" hides the select, names and focuses the text box; leaving it empty goes back to the list."
      ],
      "cleanup": "Listeners are on the controls and go with them.",
      "escaping": "Reads values only; writes no markup.",
      "examples": [
        "wirePickOrType(dialog.body, (name) => name === \"platform\" && checkDup());"
      ]
    }
  },
  {
    "id": "components-discovery-home-js-shelf-ef78b89cba",
    "legacyId": "home-shelf",
    "name": "shelf",
    "symbol": "shelf",
    "file": "components/discovery/home.js",
    "line": 6,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-heroSection-cf2cf8102d",
    "legacyId": "home-heroSection",
    "name": "heroSection",
    "symbol": "heroSection",
    "file": "components/discovery/home.js",
    "line": 22,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-onThisDay-c140a0a5e7",
    "legacyId": "home-onThisDay",
    "name": "onThisDay",
    "symbol": "onThisDay",
    "file": "components/discovery/home.js",
    "line": 64,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-fillChallengeSpotlight-e7822be7ce",
    "legacyId": "home-fillChallengeSpotlight",
    "name": "fillChallengeSpotlight",
    "symbol": "fillChallengeSpotlight",
    "file": "components/discovery/home.js",
    "line": 94,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-challengeSpotlight-a34cae096a",
    "legacyId": "home-challengeSpotlight",
    "name": "challengeSpotlight",
    "symbol": "challengeSpotlight",
    "file": "components/discovery/home.js",
    "line": 114,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-renderHero-db4e923077",
    "legacyId": "home-renderHero",
    "name": "renderHero",
    "symbol": "renderHero",
    "file": "components/discovery/home.js",
    "line": 144,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-patchHomeCovers-11d0a4a9d8",
    "legacyId": "home-patchHomeCovers",
    "name": "patchHomeCovers",
    "symbol": "patchHomeCovers",
    "file": "components/discovery/home.js",
    "line": 157,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-recShelfHtml-2b11e23660",
    "legacyId": "home-recShelfHtml",
    "name": "recShelfHtml",
    "symbol": "recShelfHtml",
    "file": "components/discovery/home.js",
    "line": 185,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-patchHomeRecs-82f507f3bd",
    "legacyId": "home-patchHomeRecs",
    "name": "patchHomeRecs",
    "symbol": "patchHomeRecs",
    "file": "components/discovery/home.js",
    "line": 197,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-patchHomeDaily-0e79fd3552",
    "legacyId": "home-patchHomeDaily",
    "name": "patchHomeDaily",
    "symbol": "patchHomeDaily",
    "file": "components/discovery/home.js",
    "line": 209,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-home-js-renderHome-ec3238cc1e",
    "legacyId": "home-renderHome",
    "name": "renderHome",
    "symbol": "renderHome",
    "file": "components/discovery/home.js",
    "line": 216,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-pickRollTile-1aa9eb0d2d",
    "legacyId": "pick-pickRollTile",
    "name": "pickRollTile",
    "symbol": "pickRollTile",
    "file": "components/discovery/pick.js",
    "line": 6,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-pickDieHtml-4bee28bed8",
    "legacyId": "pick-pickDieHtml",
    "name": "pickDieHtml",
    "symbol": "pickDieHtml",
    "file": "components/discovery/pick.js",
    "line": 23,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-pickWireRollTiles-a6e20deecd",
    "legacyId": "pick-pickWireRollTiles",
    "name": "pickWireRollTiles",
    "symbol": "pickWireRollTiles",
    "file": "components/discovery/pick.js",
    "line": 40,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-playPickRoll-3a13aed315",
    "legacyId": "pick-playPickRoll",
    "name": "playPickRoll",
    "symbol": "playPickRoll",
    "file": "components/discovery/pick.js",
    "line": 62,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-pickCard-bc3d56ec36",
    "legacyId": "pick-pickCard",
    "name": "pickCard",
    "symbol": "pickCard",
    "file": "components/discovery/pick.js",
    "line": 117,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-pickValueRowsHtml-8a166741f1",
    "legacyId": "pick-pickValueRowsHtml",
    "name": "pickValueRowsHtml",
    "symbol": "pickValueRowsHtml",
    "file": "components/discovery/pick.js",
    "line": 162,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-pickPopHtml-25718208eb",
    "legacyId": "pick-pickPopHtml",
    "name": "pickPopHtml",
    "symbol": "pickPopHtml",
    "file": "components/discovery/pick.js",
    "line": 178,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-pickCondHtml-2adfd96fd8",
    "legacyId": "pick-pickCondHtml",
    "name": "pickCondHtml",
    "symbol": "pickCondHtml",
    "file": "components/discovery/pick.js",
    "line": 221,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-pickGroupHtml-cabe93c460",
    "legacyId": "pick-pickGroupHtml",
    "name": "pickGroupHtml",
    "symbol": "pickGroupHtml",
    "file": "components/discovery/pick.js",
    "line": 244,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-renderPicker-78f8fbb5b6",
    "legacyId": "pick-renderPicker",
    "name": "renderPicker",
    "symbol": "renderPicker",
    "file": "components/discovery/pick.js",
    "line": 277,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-pick-js-pickPopRepaint-e628d778f4",
    "legacyId": "pick-pickPopRepaint",
    "name": "pickPopRepaint",
    "symbol": "pickPopRepaint",
    "file": "components/discovery/pick.js",
    "line": 422,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planSignalChipsHtml-8f2fdb8f1e",
    "legacyId": "plan-planSignalChipsHtml",
    "name": "planSignalChipsHtml",
    "symbol": "planSignalChipsHtml",
    "file": "components/discovery/plan.js",
    "line": 34,
    "category": "Home & discovery",
    "tab": "home",
    "contract": {
      "summary": "Render the chip row that says why one game is worth queueing over another.",
      "params": [
        "{Object} sig - A planSignals() record for one game.",
        "{Object} sig.row - The sheet row, read for its time to beat.",
        "{boolean} sig.done - Finished on the sheet; replaces the status chip.",
        "{boolean} sig.started - A start date with no status; shown only when status is empty.",
        "{string} sig.status - The sheet's Status cell (\"Playing\"/\"Up Next\"/\"On Hold\"), empty for none.",
        "{Array<string>} sig.themes - Names of the theme slates this game is already on.",
        "{Object|null} sig.clears - planClears() record, or null when it was not computed.",
        "{Object} [options={}] - Presentation options.",
        "{boolean} [options.compact=false] - Counts instead of words, for the narrow candidate cards."
      ],
      "returns": "{string} A .plan-sigs row, or an empty string when nothing is known.",
      "requires": [
        "escapeHtml, icon, fmtHours and playtimeOf; .plan-sig styles and the i-target/i-theme/i-play/i-pause/i-check/i-clock sprite symbols."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Labels, theme names, bucket keys and tooltips are escaped; no markup is accepted.",
      "examples": [
        "host.innerHTML = planSignalChipsHtml(planSignals(row), { compact: true });"
      ]
    }
  },
  {
    "id": "components-discovery-plan-js-planClearLineHtml-cac4d90b65",
    "legacyId": "plan-planClearLineHtml",
    "name": "planClearLineHtml",
    "symbol": "planClearLineHtml",
    "file": "components/discovery/plan.js",
    "line": 75,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planQueueRowHtml-8b728b034c",
    "legacyId": "plan-planQueueRowHtml",
    "name": "planQueueRowHtml",
    "symbol": "planQueueRowHtml",
    "file": "components/discovery/plan.js",
    "line": 94,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planLaneMoveHtml-1cf417eef4",
    "legacyId": "plan-planLaneMoveHtml",
    "name": "planLaneMoveHtml",
    "symbol": "planLaneMoveHtml",
    "file": "components/discovery/plan.js",
    "line": 133,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planArtHtml-788d79bfa4",
    "legacyId": "plan-planArtHtml",
    "name": "planArtHtml",
    "symbol": "planArtHtml",
    "file": "components/discovery/plan.js",
    "line": 149,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planSubText-41b4f311eb",
    "legacyId": "plan-planSubText",
    "name": "planSubText",
    "symbol": "planSubText",
    "file": "components/discovery/plan.js",
    "line": 156,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planNowPlayingHtml-f7a01b3d9f",
    "legacyId": "plan-planNowPlayingHtml",
    "name": "planNowPlayingHtml",
    "symbol": "planNowPlayingHtml",
    "file": "components/discovery/plan.js",
    "line": 159,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planPinMenuHtml-3898206b2d",
    "legacyId": "plan-planPinMenuHtml",
    "name": "planPinMenuHtml",
    "symbol": "planPinMenuHtml",
    "file": "components/discovery/plan.js",
    "line": 185,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planRollHtml-93959039c1",
    "legacyId": "plan-planRollHtml",
    "name": "planRollHtml",
    "symbol": "planRollHtml",
    "file": "components/discovery/plan.js",
    "line": 208,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-PLAN_REEL_N-1ae4104989",
    "legacyId": "plan-PLAN_REEL_N",
    "name": "PLAN_REEL_N",
    "symbol": "PLAN_REEL_N",
    "file": "components/discovery/plan.js",
    "line": 233,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-_planRollN-6ef9f2517b",
    "legacyId": "plan-_planRollN",
    "name": "_planRollN",
    "symbol": "_planRollN",
    "file": "components/discovery/plan.js",
    "line": 234,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-playPlanRoll-43c6775e01",
    "legacyId": "plan-playPlanRoll",
    "name": "playPlanRoll",
    "symbol": "playPlanRoll",
    "file": "components/discovery/plan.js",
    "line": 236,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planLaneHtml-46b374cc17",
    "legacyId": "plan-planLaneHtml",
    "name": "planLaneHtml",
    "symbol": "planLaneHtml",
    "file": "components/discovery/plan.js",
    "line": 284,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-PLAN_PAGE-50f81af727",
    "legacyId": "plan-PLAN_PAGE",
    "name": "PLAN_PAGE",
    "symbol": "PLAN_PAGE",
    "file": "components/discovery/plan.js",
    "line": 336,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planChooserHtml-d6822fff71",
    "legacyId": "plan-planChooserHtml",
    "name": "planChooserHtml",
    "symbol": "planChooserHtml",
    "file": "components/discovery/plan.js",
    "line": 338,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planResultsHtml-1561a26ed1",
    "legacyId": "plan-planResultsHtml",
    "name": "planResultsHtml",
    "symbol": "planResultsHtml",
    "file": "components/discovery/plan.js",
    "line": 366,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-renderPlanResults-d6aa188443",
    "legacyId": "plan-renderPlanResults",
    "name": "renderPlanResults",
    "symbol": "renderPlanResults",
    "file": "components/discovery/plan.js",
    "line": 382,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planCandidateHtml-658ebf0362",
    "legacyId": "plan-planCandidateHtml",
    "name": "planCandidateHtml",
    "symbol": "planCandidateHtml",
    "file": "components/discovery/plan.js",
    "line": 393,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planCoverageHtml-1d0d406ca2",
    "legacyId": "plan-planCoverageHtml",
    "name": "planCoverageHtml",
    "symbol": "planCoverageHtml",
    "file": "components/discovery/plan.js",
    "line": 420,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planHeroHtml-66b3a71784",
    "legacyId": "plan-planHeroHtml",
    "name": "planHeroHtml",
    "symbol": "planHeroHtml",
    "file": "components/discovery/plan.js",
    "line": 445,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planSkeletonHtml-cee307994c",
    "legacyId": "plan-planSkeletonHtml",
    "name": "planSkeletonHtml",
    "symbol": "planSkeletonHtml",
    "file": "components/discovery/plan.js",
    "line": 469,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-renderPlan-e060a13caf",
    "legacyId": "plan-renderPlan",
    "name": "renderPlan",
    "symbol": "renderPlan",
    "file": "components/discovery/plan.js",
    "line": 483,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-wirePlan-1af97729cf",
    "legacyId": "plan-wirePlan",
    "name": "wirePlan",
    "symbol": "wirePlan",
    "file": "components/discovery/plan.js",
    "line": 493,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-PLAN_QUERY_DEBOUNCE-c88b15ddb8",
    "legacyId": "plan-PLAN_QUERY_DEBOUNCE",
    "name": "PLAN_QUERY_DEBOUNCE",
    "symbol": "PLAN_QUERY_DEBOUNCE",
    "file": "components/discovery/plan.js",
    "line": 550,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-wirePlanResults-4fb2392a92",
    "legacyId": "plan-wirePlanResults",
    "name": "wirePlanResults",
    "symbol": "wirePlanResults",
    "file": "components/discovery/plan.js",
    "line": 554,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-discovery-plan-js-planWarm-5295ae55e1",
    "legacyId": "plan-planWarm",
    "name": "planWarm",
    "symbol": "planWarm",
    "file": "components/discovery/plan.js",
    "line": 576,
    "category": "Home & discovery",
    "tab": "home"
  },
  {
    "id": "components-drawer-age-badge-js-AGE_ART-61b4d8f7dc",
    "legacyId": "age-badge-AGE_ART",
    "name": "AGE_ART",
    "symbol": "AGE_ART",
    "file": "components/drawer/age-badge.js",
    "line": 13,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-age-badge-js-ESRB_WORD-fd123728d6",
    "legacyId": "age-badge-ESRB_WORD",
    "name": "ESRB_WORD",
    "symbol": "ESRB_WORD",
    "file": "components/drawer/age-badge.js",
    "line": 17,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-age-badge-js-ageArtSrc-a8c6a030f3",
    "legacyId": "age-badge-ageArtSrc",
    "name": "ageArtSrc",
    "symbol": "ageArtSrc",
    "file": "components/drawer/age-badge.js",
    "line": 22,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-age-badge-js-ageBadgeHtml-8f3256e524",
    "legacyId": "age-badge-ageBadgeHtml",
    "name": "ageBadgeHtml",
    "symbol": "ageBadgeHtml",
    "file": "components/drawer/age-badge.js",
    "line": 36,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-drawer-detail-js-mediaOf-2ff71a9d11",
    "legacyId": "drawer-detail-mediaOf",
    "name": "mediaOf",
    "symbol": "mediaOf",
    "file": "components/drawer/drawer-detail.js",
    "line": 5,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-drawer-detail-js-TAG_CAP-997e60ed1e",
    "legacyId": "drawer-detail-TAG_CAP",
    "name": "TAG_CAP",
    "symbol": "TAG_CAP",
    "file": "components/drawer/drawer-detail.js",
    "line": 17,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-drawer-detail-js-tagChipsHtml-d8765e3f4f",
    "legacyId": "drawer-detail-tagChipsHtml",
    "name": "tagChipsHtml",
    "symbol": "tagChipsHtml",
    "file": "components/drawer/drawer-detail.js",
    "line": 29,
    "category": "Detail drawer",
    "tab": "games",
    "contract": {
      "summary": "Render facet tags with overflow collapsed after twelve items.",
      "params": [
        "{Array<{x:string,fk:string}>} items - Label/facet pairs; an empty array produces no markup."
      ],
      "returns": "{string} Tag-chip HTML with a +N more button when needed.",
      "requires": [
        "chipHtml, TAG_CAP; .tag-chips/.tag-rest styles; chrome.js delegation for .tag-more and .facet-link."
      ],
      "events": [
        "The builder installs no handlers. App delegation expands .tag-more and applies facets."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Labels and facet values are escaped by chipHtml.",
      "examples": [
        "tagChipsHtml([{ x: \"Adventure\", fk: \"genre\" }]);"
      ]
    }
  },
  {
    "id": "components-drawer-drawer-detail-js-detailHtml-9262702576",
    "legacyId": "drawer-detail-detailHtml",
    "name": "detailHtml",
    "symbol": "detailHtml",
    "file": "components/drawer/drawer-detail.js",
    "line": 40,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-drawer-detail-js-igdbAttr-55a274dadf",
    "legacyId": "drawer-detail-igdbAttr",
    "name": "igdbAttr",
    "symbol": "igdbAttr",
    "file": "components/drawer/drawer-detail.js",
    "line": 113,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-drawer-js-detailValue-ef4bd5991f",
    "legacyId": "drawer-detailValue",
    "name": "detailValue",
    "symbol": "detailValue",
    "file": "components/drawer/drawer.js",
    "line": 6,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-drawer-js-mineSectionHtml-18b2944b02",
    "legacyId": "drawer-mineSectionHtml",
    "name": "mineSectionHtml",
    "symbol": "mineSectionHtml",
    "file": "components/drawer/drawer.js",
    "line": 13,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-drawer-js-openDrawer-ad582f4f16",
    "legacyId": "drawer-openDrawer",
    "name": "openDrawer",
    "symbol": "openDrawer",
    "file": "components/drawer/drawer.js",
    "line": 82,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-extras-js-renderViews-e2f9b26a11",
    "legacyId": "extras-renderViews",
    "name": "renderViews",
    "symbol": "renderViews",
    "file": "components/drawer/extras.js",
    "line": 5,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-extras-js-coverAccent-db265e5dc8",
    "legacyId": "extras-coverAccent",
    "name": "coverAccent",
    "symbol": "coverAccent",
    "file": "components/drawer/extras.js",
    "line": 55,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-hero-js-heroStatsHtml-92f1f1c0f0",
    "legacyId": "hero-heroStatsHtml",
    "name": "heroStatsHtml",
    "symbol": "heroStatsHtml",
    "file": "components/drawer/hero.js",
    "line": 9,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-hero-js-predictWhyHtml-10f45be5d3",
    "legacyId": "hero-predictWhyHtml",
    "name": "predictWhyHtml",
    "symbol": "predictWhyHtml",
    "file": "components/drawer/hero.js",
    "line": 50,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-hero-js-heroHtml-d3fc94eeb9",
    "legacyId": "hero-heroHtml",
    "name": "heroHtml",
    "symbol": "heroHtml",
    "file": "components/drawer/hero.js",
    "line": 137,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-hero-js-fillHero-2370705f25",
    "legacyId": "hero-fillHero",
    "name": "fillHero",
    "symbol": "fillHero",
    "file": "components/drawer/hero.js",
    "line": 189,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-launch-js-nasSectionHtml-f863f3d0fd",
    "legacyId": "launch-nasSectionHtml",
    "name": "nasSectionHtml",
    "symbol": "nasSectionHtml",
    "file": "components/drawer/launch.js",
    "line": 5,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-launch-js-refreshDrawerCover-20b222b6f1",
    "legacyId": "launch-refreshDrawerCover",
    "name": "refreshDrawerCover",
    "symbol": "refreshDrawerCover",
    "file": "components/drawer/launch.js",
    "line": 30,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-launch-js-rommHtml-d20bb4170e",
    "legacyId": "launch-rommHtml",
    "name": "rommHtml",
    "symbol": "rommHtml",
    "file": "components/drawer/launch.js",
    "line": 41,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-launch-js-patchPlayButtons-e00567557c",
    "legacyId": "launch-patchPlayButtons",
    "name": "patchPlayButtons",
    "symbol": "patchPlayButtons",
    "file": "components/drawer/launch.js",
    "line": 51,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-launch-js-launchHtml-aedec3adb1",
    "legacyId": "launch-launchHtml",
    "name": "launchHtml",
    "symbol": "launchHtml",
    "file": "components/drawer/launch.js",
    "line": 75,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-panels-js-renderIgdbSection-0c6a697c4b",
    "legacyId": "panels-renderIgdbSection",
    "name": "renderIgdbSection",
    "symbol": "renderIgdbSection",
    "file": "components/drawer/panels.js",
    "line": 5,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-relations-js-relCardHtml-3e0c52cc9b",
    "legacyId": "relations-relCardHtml",
    "name": "relCardHtml",
    "symbol": "relCardHtml",
    "file": "components/drawer/relations.js",
    "line": 6,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-relations-js-relationsHtml-7e42f23a7f",
    "legacyId": "relations-relationsHtml",
    "name": "relationsHtml",
    "symbol": "relationsHtml",
    "file": "components/drawer/relations.js",
    "line": 27,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-relations-js-editionsHtml-6d48fe670e",
    "legacyId": "relations-editionsHtml",
    "name": "editionsHtml",
    "symbol": "editionsHtml",
    "file": "components/drawer/relations.js",
    "line": 58,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-drawer-shell-html-dde6d17933",
    "name": "Shell",
    "file": "components/drawer/shell.html",
    "line": 1,
    "category": "Detail drawer",
    "tab": "games",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-events-ev-audit-js-auditCardHtml-6c451c7707",
    "legacyId": "ev-audit-auditCardHtml",
    "name": "auditCardHtml",
    "symbol": "auditCardHtml",
    "file": "components/events/ev-audit.js",
    "line": 6,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-audit-js-auditRender-a5e3a6645b",
    "legacyId": "ev-audit-auditRender",
    "name": "auditRender",
    "symbol": "auditRender",
    "file": "components/events/ev-audit.js",
    "line": 21,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-blackhistory-js-bhmRender-5c8b269fdc",
    "legacyId": "ev-blackhistory-bhmRender",
    "name": "bhmRender",
    "symbol": "bhmRender",
    "file": "components/events/ev-blackhistory.js",
    "line": 5,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-bracket-js-brSideHtml-c0647cefd1",
    "legacyId": "ev-bracket-brSideHtml",
    "name": "brSideHtml",
    "symbol": "brSideHtml",
    "file": "components/events/ev-bracket.js",
    "line": 6,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-bracket-js-brMatchHtml-90dc4f3e11",
    "legacyId": "ev-bracket-brMatchHtml",
    "name": "brMatchHtml",
    "symbol": "brMatchHtml",
    "file": "components/events/ev-bracket.js",
    "line": 20,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-bracket-js-brRender-1c7ebb467c",
    "legacyId": "ev-bracket-brRender",
    "name": "brRender",
    "symbol": "brRender",
    "file": "components/events/ev-bracket.js",
    "line": 42,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-classof-js-classofRender-3453dd003c",
    "legacyId": "ev-classof-classofRender",
    "name": "classofRender",
    "symbol": "classofRender",
    "file": "components/events/ev-classof.js",
    "line": 5,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-doors-js-doorsHtml-799a18e615",
    "legacyId": "ev-doors-doorsHtml",
    "name": "doorsHtml",
    "symbol": "doorsHtml",
    "file": "components/events/ev-doors.js",
    "line": 6,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-doors-js-doorsRender-580cec1007",
    "legacyId": "ev-doors-doorsRender",
    "name": "doorsRender",
    "symbol": "doorsRender",
    "file": "components/events/ev-doors.js",
    "line": 38,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-endangered-js-endRowHtml-9e4d57e70a",
    "legacyId": "ev-endangered-endRowHtml",
    "name": "endRowHtml",
    "symbol": "endRowHtml",
    "file": "components/events/ev-endangered.js",
    "line": 6,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-endangered-js-endRender-a596f0ec2c",
    "legacyId": "ev-endangered-endRender",
    "name": "endRender",
    "symbol": "endRender",
    "file": "components/events/ev-endangered.js",
    "line": 18,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-hearth-js-hearthSlotHtml-a339c36f36",
    "legacyId": "ev-hearth-hearthSlotHtml",
    "name": "hearthSlotHtml",
    "symbol": "hearthSlotHtml",
    "file": "components/events/ev-hearth.js",
    "line": 6,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-hearth-js-hearthRender-613c0518c3",
    "legacyId": "ev-hearth-hearthRender",
    "name": "hearthRender",
    "symbol": "hearthRender",
    "file": "components/events/ev-hearth.js",
    "line": 28,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-nobuy-js-nobuyRender-e9559f01c3",
    "legacyId": "ev-nobuy-nobuyRender",
    "name": "nobuyRender",
    "symbol": "nobuyRender",
    "file": "components/events/ev-nobuy.js",
    "line": 6,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-twoplayer-js-twopNightHtml-e8663e6925",
    "legacyId": "ev-twoplayer-twopNightHtml",
    "name": "twopNightHtml",
    "symbol": "twopNightHtml",
    "file": "components/events/ev-twoplayer.js",
    "line": 5,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-twoplayer-js-twopRender-02aaf71b62",
    "legacyId": "ev-twoplayer-twopRender",
    "name": "twopRender",
    "symbol": "twopRender",
    "file": "components/events/ev-twoplayer.js",
    "line": 31,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-underthree-js-u3SplitHtml-5ee230ac23",
    "legacyId": "ev-underthree-u3SplitHtml",
    "name": "u3SplitHtml",
    "symbol": "u3SplitHtml",
    "file": "components/events/ev-underthree.js",
    "line": 6,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-underthree-js-u3Render-f84e37cc39",
    "legacyId": "ev-underthree-u3Render",
    "name": "u3Render",
    "symbol": "u3Render",
    "file": "components/events/ev-underthree.js",
    "line": 22,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-ev-wrapped-js-wrapRender-1850074d6a",
    "legacyId": "ev-wrapped-wrapRender",
    "name": "wrapRender",
    "symbol": "wrapRender",
    "file": "components/events/ev-wrapped.js",
    "line": 5,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evPreviewChrome-ddd20a3590",
    "legacyId": "events-evPreviewChrome",
    "name": "evPreviewChrome",
    "symbol": "evPreviewChrome",
    "file": "components/events/events.js",
    "line": 8,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evHomeBannerHtml-ce6fbf29ab",
    "legacyId": "events-evHomeBannerHtml",
    "name": "evHomeBannerHtml",
    "symbol": "evHomeBannerHtml",
    "file": "components/events/events.js",
    "line": 23,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evPatchBanner-0fce02883c",
    "legacyId": "events-evPatchBanner",
    "name": "evPatchBanner",
    "symbol": "evPatchBanner",
    "file": "components/events/events.js",
    "line": 28,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evDecoHtml-98fb9b2a7b",
    "legacyId": "events-evDecoHtml",
    "name": "evDecoHtml",
    "symbol": "evDecoHtml",
    "file": "components/events/events.js",
    "line": 44,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evMeterHtml-fff5635e9a",
    "legacyId": "events-evMeterHtml",
    "name": "evMeterHtml",
    "symbol": "evMeterHtml",
    "file": "components/events/events.js",
    "line": 49,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evBannerHtml-5d421840fb",
    "legacyId": "events-evBannerHtml",
    "name": "evBannerHtml",
    "symbol": "evBannerHtml",
    "file": "components/events/events.js",
    "line": 56,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evHeroHtml-1b1568509a",
    "legacyId": "events-evHeroHtml",
    "name": "evHeroHtml",
    "symbol": "evHeroHtml",
    "file": "components/events/events.js",
    "line": 73,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evPickerResultsHtml-2e12d833b8",
    "legacyId": "events-evPickerResultsHtml",
    "name": "evPickerResultsHtml",
    "symbol": "evPickerResultsHtml",
    "file": "components/events/events.js",
    "line": 94,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evPickerHtml-c9089dfdb0",
    "legacyId": "events-evPickerHtml",
    "name": "evPickerHtml",
    "symbol": "evPickerHtml",
    "file": "components/events/events.js",
    "line": 118,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evWirePicker-49e064e5d5",
    "legacyId": "events-evWirePicker",
    "name": "evWirePicker",
    "symbol": "evWirePicker",
    "file": "components/events/events.js",
    "line": 135,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-events-js-evTileHtml-22c0cc4b71",
    "legacyId": "events-evTileHtml",
    "name": "evTileHtml",
    "symbol": "evTileHtml",
    "file": "components/events/events.js",
    "line": 179,
    "category": "Events & themes",
    "tab": "events",
    "contract": {
      "summary": "Render one game as a seasonal-event tile: cover, title and a sub line, that\nopens the game's drawer. Used by ten of the twelve event pages, which is why it isn't\nnine slightly different tiles.",
      "params": [
        "{Object|null} row - A games-sheet row; null renders an empty placeholder.",
        "{Object} [opts={}] - Optional presentation.",
        "{string} [opts.sub=row.platform] - Plain text under the title.",
        "{string} [opts.cls=\"\"] - Extra classes: \"sm\" or \"big\".",
        "{string} [opts.emptyText=\"Empty\"] - Placeholder text when row is null (trusted markup).",
        "{boolean} [opts.done=false] - Mark the game finished: a check line, and the tile\nsteps back (green edge, faded cover) the way a finished Themes slot does."
      ],
      "returns": "{string} Tile HTML.",
      "requires": [
        "escapeHtml, icon, coverSrc, ENRICH, evKey, and the .ev-tile styles in style.css."
      ],
      "events": [
        "Carries data-evopen with the row key; evWireTiles(host) opens the drawer on click."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Title, sub line, key and cover URL are escaped; emptyText is inserted as-is.",
      "examples": [
        "host.innerHTML = evTileHtml(row, { done: !!row.completed, sub: row.platform });\nevWireTiles(host);"
      ]
    }
  },
  {
    "id": "components-events-events-js-evRenderAdmin-90ffce393f",
    "legacyId": "events-evRenderAdmin",
    "name": "evRenderAdmin",
    "symbol": "evRenderAdmin",
    "file": "components/events/events.js",
    "line": 200,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-spookDecoHtml-ab08e195d1",
    "legacyId": "spooktober-spookDecoHtml",
    "name": "spookDecoHtml",
    "symbol": "spookDecoHtml",
    "file": "components/events/spooktober.js",
    "line": 5,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-spookBannerHtml-578f43493f",
    "legacyId": "spooktober-spookBannerHtml",
    "name": "spookBannerHtml",
    "symbol": "spookBannerHtml",
    "file": "components/events/spooktober.js",
    "line": 9,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-patchSpookBanner-6ed71acf33",
    "legacyId": "spooktober-patchSpookBanner",
    "name": "patchSpookBanner",
    "symbol": "patchSpookBanner",
    "file": "components/events/spooktober.js",
    "line": 28,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-spookNightHtml-8f5a4eb7e6",
    "legacyId": "spooktober-spookNightHtml",
    "name": "spookNightHtml",
    "symbol": "spookNightHtml",
    "file": "components/events/spooktober.js",
    "line": 43,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-spookContHtml-dfd00da2e5",
    "legacyId": "spooktober-spookContHtml",
    "name": "spookContHtml",
    "symbol": "spookContHtml",
    "file": "components/events/spooktober.js",
    "line": 117,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-spookGridHtml-2d53447e29",
    "legacyId": "spooktober-spookGridHtml",
    "name": "spookGridHtml",
    "symbol": "spookGridHtml",
    "file": "components/events/spooktober.js",
    "line": 138,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-spookResultsHtml-44c9f2f9f8",
    "legacyId": "spooktober-spookResultsHtml",
    "name": "spookResultsHtml",
    "symbol": "spookResultsHtml",
    "file": "components/events/spooktober.js",
    "line": 156,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-spookPickerHtml-fa352bbafb",
    "legacyId": "spooktober-spookPickerHtml",
    "name": "spookPickerHtml",
    "symbol": "spookPickerHtml",
    "file": "components/events/spooktober.js",
    "line": 200,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-renderSpooktober-1787ee8121",
    "legacyId": "spooktober-renderSpooktober",
    "name": "renderSpooktober",
    "symbol": "renderSpooktober",
    "file": "components/events/spooktober.js",
    "line": 223,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-spooktober-js-wireSpook-5a1e085488",
    "legacyId": "spooktober-wireSpook",
    "name": "wireSpook",
    "symbol": "wireSpook",
    "file": "components/events/spooktober.js",
    "line": 291,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-themes-js-thmSlotHtml-5f6bff3da1",
    "legacyId": "themes-thmSlotHtml",
    "name": "thmSlotHtml",
    "symbol": "thmSlotHtml",
    "file": "components/events/themes.js",
    "line": 6,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-themes-js-thmChoiceHtml-6f3fbabbfa",
    "legacyId": "themes-thmChoiceHtml",
    "name": "thmChoiceHtml",
    "symbol": "thmChoiceHtml",
    "file": "components/events/themes.js",
    "line": 57,
    "category": "Events & themes",
    "tab": "events",
    "contract": {
      "summary": "Render one theme as a card in its own poster palette.",
      "params": [
        "{Object} t - A THEMES entry; its name, blurb, icon and skin are read.",
        "{Object} [options={}] - Presentation options.",
        "{boolean} [options.current=false] - Ring the card and label it Current.",
        "{boolean} [options.searchable=false] - Add the data-thmhay haystack the browser search filters on.",
        "{boolean} [options.compact=false] - One short row: icon strip, name and meta; the blurb moves to the tooltip."
      ],
      "returns": "{string} A button.thm-choice carrying data-thmgo with the theme id.",
      "requires": [
        "escapeHtml, icon, thmChoiceMeta and the .thm-choice styles in style.css."
      ],
      "events": [
        "Callers wire [data-thmgo] clicks; the landing page and the browser both navigate with thmGo."
      ],
      "cleanup": "No listeners or resources are allocated by the builder.",
      "escaping": "Name and blurb are escaped; the skin and icon id are trusted theme constants.",
      "examples": [
        "grid.innerHTML = THEMES.map((t) => thmChoiceHtml(t, { current: t.id === open })).join(\"\");\nlist.innerHTML = THEMES.map((t) => thmChoiceHtml(t, { compact: true })).join(\"\");"
      ]
    }
  },
  {
    "id": "components-events-themes-js-thmBrowserHtml-62c14931b3",
    "legacyId": "themes-thmBrowserHtml",
    "name": "thmBrowserHtml",
    "symbol": "thmBrowserHtml",
    "file": "components/events/themes.js",
    "line": 77,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-themes-js-thmRender-c6d750fb6d",
    "legacyId": "themes-thmRender",
    "name": "thmRender",
    "symbol": "thmRender",
    "file": "components/events/themes.js",
    "line": 105,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-themes-js-thmRecentHtml-0ab23b508e",
    "legacyId": "themes-thmRecentHtml",
    "name": "thmRecentHtml",
    "symbol": "thmRecentHtml",
    "file": "components/events/themes.js",
    "line": 257,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-themes-js-thmLandingRender-ef12fdcf10",
    "legacyId": "themes-thmLandingRender",
    "name": "thmLandingRender",
    "symbol": "thmLandingRender",
    "file": "components/events/themes.js",
    "line": 276,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-events-themes-js-thmBannerHtml-4b90b950e4",
    "legacyId": "themes-thmBannerHtml",
    "name": "thmBannerHtml",
    "symbol": "thmBannerHtml",
    "file": "components/events/themes.js",
    "line": 333,
    "category": "Events & themes",
    "tab": "events"
  },
  {
    "id": "components-feedback-enrich-js-coverCell-97deb91c5c",
    "legacyId": "enrich-coverCell",
    "name": "coverCell",
    "symbol": "coverCell",
    "file": "components/feedback/enrich.js",
    "line": 5,
    "category": "Loading & feedback",
    "tab": "home"
  },
  {
    "id": "components-feedback-enrich-js-showSkeletons-92f16bc4d7",
    "legacyId": "enrich-showSkeletons",
    "name": "showSkeletons",
    "symbol": "showSkeletons",
    "file": "components/feedback/enrich.js",
    "line": 16,
    "category": "Loading & feedback",
    "tab": "home"
  },
  {
    "id": "components-feedback-enrich-js-showHomeSkeleton-84a9c72337",
    "legacyId": "enrich-showHomeSkeleton",
    "name": "showHomeSkeleton",
    "symbol": "showHomeSkeleton",
    "file": "components/feedback/enrich.js",
    "line": 28,
    "category": "Loading & feedback",
    "tab": "home"
  },
  {
    "id": "components-feedback-status-html-790b1e4323",
    "name": "Status",
    "file": "components/feedback/status.html",
    "line": 1,
    "category": "Loading & feedback",
    "tab": "home",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-foundations-core-js-icon-dc177d1690",
    "legacyId": "core-icon",
    "name": "icon",
    "symbol": "icon",
    "file": "components/foundations/core.js",
    "line": 21,
    "category": "Foundations",
    "tab": "home",
    "contract": {
      "summary": "Render a decorative inline icon from the site SVG sprite.",
      "params": [
        "{string} id - Trusted sprite identifier such as i-play.",
        "{number} [size=16] - Trusted numeric width and height in pixels."
      ],
      "returns": "{string} aria-hidden SVG inheriting currentColor.",
      "requires": [
        "The matching sprite symbol must exist in the document; .ico styles."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "id and size are interpolated unchanged. Use application constants, not external input. The containing control needs its own accessible name.",
      "examples": [
        "icon(\"i-play\", 20);"
      ]
    }
  },
  {
    "id": "components-foundations-core-js-glyph-176731b3d7",
    "legacyId": "core-glyph",
    "name": "glyph",
    "symbol": "glyph",
    "file": "components/foundations/core.js",
    "line": 36,
    "category": "Foundations",
    "tab": "home",
    "contract": {
      "summary": "Render either a sprite icon or caller-supplied emoji content.",
      "params": [
        "{string} v - Values starting with i- are sprite IDs; other values render in .emo.",
        "{number} [size=16] - Icon size in pixels."
      ],
      "returns": "{string} Icon SVG or emoji span.",
      "requires": [
        "icon and sprite symbols for i- values; .emo styles otherwise."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Non-icon values are inserted unchanged as HTML. Escape external text before calling; icon identifiers and size must be trusted.",
      "examples": [
        "glyph(escapeHtml(userEmoji), 20);"
      ]
    }
  },
  {
    "id": "components-foundations-core-js-fmtCell-2581b473e0",
    "legacyId": "core-fmtCell",
    "name": "fmtCell",
    "symbol": "fmtCell",
    "file": "components/foundations/core.js",
    "line": 52,
    "category": "Foundations",
    "tab": "home",
    "contract": {
      "summary": "Format a table cell using its declared column type.",
      "params": [
        "{*} value - Empty/nullish values show an em dash; arrays are joined with commas.",
        "{string} type - rating, bool, hours, date, number, money, or plain text for other types."
      ],
      "returns": "{string} Formatted cell HTML.",
      "requires": [
        "ratingClass, fmtHours, fmtDate and escapeHtml; table value styles."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Text, date, number and money output is escaped. Rating/hours inputs must satisfy the numeric formatter contracts.",
      "examples": [
        "fmtCell(0.85, \"rating\");"
      ]
    }
  },
  {
    "id": "components-foundations-core-js-escapeHtml-2c515a26e3",
    "legacyId": "core-escapeHtml",
    "name": "escapeHtml",
    "symbol": "escapeHtml",
    "file": "components/foundations/core.js",
    "line": 86,
    "category": "Foundations",
    "tab": "home",
    "contract": {
      "summary": "Escape text for HTML text nodes and quoted attribute values.",
      "params": [
        "{string} s - String to escape; convert nonstrings explicitly before calling."
      ],
      "returns": "{string} Text with ampersand, angle brackets and quotes encoded.",
      "requires": [
        "None."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Does not validate URL schemes or make content safe for JavaScript/CSS contexts. Avoid escaping an already escaped string twice.",
      "examples": [
        "escapeHtml(String(row.title ?? \"\"));"
      ]
    }
  },
  {
    "id": "components-foundations-core-js-copyResultText-3b78e3875a",
    "legacyId": "core-copyResultText",
    "name": "copyResultText",
    "symbol": "copyResultText",
    "file": "components/foundations/core.js",
    "line": 92,
    "category": "Foundations",
    "tab": "home"
  },
  {
    "id": "components-foundations-core-js-acAttach-3f4a259486",
    "legacyId": "core-acAttach",
    "name": "acAttach",
    "symbol": "acAttach",
    "file": "components/foundations/core.js",
    "line": 125,
    "category": "Foundations",
    "tab": "home",
    "contract": {
      "summary": "Attach title autocomplete to an existing input.",
      "params": [
        "{HTMLInputElement} input - Connected input; call once per input, before the caller installs its Enter handler.",
        "{function():Array<{t:string,f:string}>} getItems - Synchronous titles with precomputed acFold values."
      ],
      "returns": "{undefined} Mutates the input wrapper and installs handlers; no disposer is returned.",
      "requires": [
        "acFold from core.js; browser DOM and .ac-* styles."
      ],
      "events": [
        "Input/focus updates suggestions after two folded characters. Arrow keys navigate; Enter consumes a highlighted choice; Escape closes. Picking assigns input.value without emitting an input/change event."
      ],
      "cleanup": "Remove the input/wrapper subtree on teardown. Do not reattach to a retained input: listeners and lists would accumulate. A pending blur timeout may run briefly after removal.",
      "escaping": "Suggestion titles are assigned with textContent and input.value; they are not interpreted as HTML.",
      "examples": [
        "acAttach(input, () => titles.map(t => ({ t, f: acFold(t) })));"
      ]
    }
  },
  {
    "id": "components-foundations-icons-svg-17250b59a6",
    "name": "Icons",
    "file": "components/foundations/icons.svg",
    "line": 1,
    "category": "Foundations",
    "tab": "home",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-games-dexle-js-renderDexle-ddf084d0c3",
    "legacyId": "dexle-renderDexle",
    "name": "renderDexle",
    "symbol": "renderDexle",
    "file": "components/games/dexle.js",
    "line": 6,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-dexle-js-dxPracticeHtml-f5dfc0e71e",
    "legacyId": "dexle-dxPracticeHtml",
    "name": "dxPracticeHtml",
    "symbol": "dxPracticeHtml",
    "file": "components/games/dexle.js",
    "line": 65,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-dexle-js-dxClueHtml-978a135d88",
    "legacyId": "dexle-dxClueHtml",
    "name": "dxClueHtml",
    "symbol": "dxClueHtml",
    "file": "components/games/dexle.js",
    "line": 90,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-dexle-js-dxRedact-28a11dd5bc",
    "legacyId": "dexle-dxRedact",
    "name": "dxRedact",
    "symbol": "dxRedact",
    "file": "components/games/dexle.js",
    "line": 136,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-dexle-js-dxDotsHtml-37f78b8c10",
    "legacyId": "dexle-dxDotsHtml",
    "name": "dxDotsHtml",
    "symbol": "dxDotsHtml",
    "file": "components/games/dexle.js",
    "line": 140,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-dexle-js-dxEndHtml-164bfbd40d",
    "legacyId": "dexle-dxEndHtml",
    "name": "dxEndHtml",
    "symbol": "dxEndHtml",
    "file": "components/games/dexle.js",
    "line": 149,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-dexle-js-wireDexleTune-770abcf01e",
    "legacyId": "dexle-wireDexleTune",
    "name": "wireDexleTune",
    "symbol": "wireDexleTune",
    "file": "components/games/dexle.js",
    "line": 171,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-dexle-js-dxCelebrate-93e8d20f70",
    "legacyId": "dexle-dxCelebrate",
    "name": "dxCelebrate",
    "symbol": "dxCelebrate",
    "file": "components/games/dexle.js",
    "line": 192,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-dexle-js-renderDaily-bb0e90e04c",
    "legacyId": "dexle-renderDaily",
    "name": "renderDaily",
    "symbol": "renderDaily",
    "file": "components/games/dexle.js",
    "line": 206,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-dexle-js-dailyHomeCardHtml-576a3e570d",
    "legacyId": "dexle-dailyHomeCardHtml",
    "name": "dailyHomeCardHtml",
    "symbol": "dailyHomeCardHtml",
    "file": "components/games/dexle.js",
    "line": 292,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-hilo-js-renderHilo-3d85d67b0d",
    "legacyId": "hilo-renderHilo",
    "name": "renderHilo",
    "symbol": "renderHilo",
    "file": "components/games/hilo.js",
    "line": 6,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-hilo-js-hlCardHtml-8a3434a211",
    "legacyId": "hilo-hlCardHtml",
    "name": "hlCardHtml",
    "symbol": "hlCardHtml",
    "file": "components/games/hilo.js",
    "line": 55,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-hilo-js-hlEndHtml-441514dc20",
    "legacyId": "hilo-hlEndHtml",
    "name": "hlEndHtml",
    "symbol": "hlEndHtml",
    "file": "components/games/hilo.js",
    "line": 85,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-hilo-js-hlPracticeHtml-d7e9adb461",
    "legacyId": "hilo-hlPracticeHtml",
    "name": "hlPracticeHtml",
    "symbol": "hlPracticeHtml",
    "file": "components/games/hilo.js",
    "line": 103,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-hilo-js-hlCelebrate-cc74366b2c",
    "legacyId": "hilo-hlCelebrate",
    "name": "hlCelebrate",
    "symbol": "hlCelebrate",
    "file": "components/games/hilo.js",
    "line": 127,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-picross-js-renderPicross-7922119a2a",
    "legacyId": "picross-renderPicross",
    "name": "renderPicross",
    "symbol": "renderPicross",
    "file": "components/games/picross.js",
    "line": 6,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-picross-js-pxWinHtml-953538ecd9",
    "legacyId": "picross-pxWinHtml",
    "name": "pxWinHtml",
    "symbol": "pxWinHtml",
    "file": "components/games/picross.js",
    "line": 102,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-games-picross-js-pxCelebrate-5e0aec2411",
    "legacyId": "picross-pxCelebrate",
    "name": "pxCelebrate",
    "symbol": "pxCelebrate",
    "file": "components/games/picross.js",
    "line": 121,
    "category": "Daily games",
    "tab": "daily"
  },
  {
    "id": "components-lists-filters-js-renderFacets-f6f2d99861",
    "legacyId": "filters-renderFacets",
    "name": "renderFacets",
    "symbol": "renderFacets",
    "file": "components/lists/filters.js",
    "line": 5,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-filters-js-_renderFacets-d629196433",
    "legacyId": "filters-_renderFacets",
    "name": "_renderFacets",
    "symbol": "_renderFacets",
    "file": "components/lists/filters.js",
    "line": 60,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-poster-card-js-vrBadgeHtml-b49c20370b",
    "legacyId": "poster-card-vrBadgeHtml",
    "name": "vrBadgeHtml",
    "symbol": "vrBadgeHtml",
    "file": "components/lists/poster-card.js",
    "line": 18,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Render the decorative VR badge for a game poster.",
      "params": [
        "{Object|null} row - Row with a truthy vr flag; absent or non-VR rows produce no badge."
      ],
      "returns": "{string} VR badge HTML or an empty string.",
      "requires": [
        "icon; i-vr sprite symbol and .vr-badge styles."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Only fixed application labels and icon identifiers are emitted; row text is not interpolated.",
      "examples": [
        "vrBadgeHtml({ vr: true });"
      ]
    }
  },
  {
    "id": "components-lists-poster-card-js-posterContentHtml-1427ecb8e2",
    "legacyId": "poster-card-posterContentHtml",
    "name": "posterContentHtml",
    "symbol": "posterContentHtml",
    "file": "components/lists/poster-card.js",
    "line": 42,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Render a poster cover, VR badge, and caller-supplied card body.",
      "params": [
        "{Object} row - Game row; _k selects the default enrichment record and vr controls the badge.",
        "{string} bodyHtml - Trusted content for .card-body.",
        "{Object} [options={}] - Cover options.",
        "{boolean} [options.pending=false] - Show a skeleton when no cover exists.",
        "{Object} [options.enrichment=ENRICH[row._k]] - Caller-resolved cover record for grouped/fallback data.",
        "{boolean} [options.eager=false] - Skip lazy loading and asynchronous decoding for picker/randomizer covers.",
        "{string} [options.placeholder=\"i-library\"] - Icon id shown when there is no cover and nothing is pending (the Hardware tab uses i-pad)."
      ],
      "returns": "{string} Card inner HTML; does not include an outer card element.",
      "requires": [
        "ENRICH when enrichment is omitted; coverSrc, coverIsPixelArt, escapeHtml, icon, vrBadgeHtml; .card-* styles."
      ],
      "events": [
        "Caller owns card clicks, row registration and preview wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Cover URLs are escaped but must be validated by the cover resolver. bodyHtml is trusted renderer output.",
      "examples": [
        "card.innerHTML = posterContentHtml(row, posterSummaryHtml(row), { pending: true });"
      ]
    }
  },
  {
    "id": "components-lists-poster-card-js-posterSummaryHtml-fd1737e4bd",
    "legacyId": "poster-card-posterSummaryHtml",
    "name": "posterSummaryHtml",
    "symbol": "posterSummaryHtml",
    "file": "components/lists/poster-card.js",
    "line": 66,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Render poster title, platform/year metadata and optional extra content.",
      "params": [
        "{Object} row - Uses title or game (fallback Untitled), platform and releaseYear.",
        "{Object} [options={}] - Additional content.",
        "{string} [options.note=\"\"] - Trusted note fragment; empty omits the note.",
        "{string} [options.afterHtml=\"\"] - Trusted fragment appended after metadata/note."
      ],
      "returns": "{string} Poster body HTML.",
      "requires": [
        "escapeHtml and .card-title/.card-sub/.card-note styles."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Title, platform and year are escaped. note and afterHtml are trusted HTML.",
      "examples": [
        "posterSummaryHtml(row, { note: \"Recommended\" });"
      ]
    }
  },
  {
    "id": "components-lists-poster-card-js-posterCardHtml-0e4db32130",
    "legacyId": "poster-card-posterCardHtml",
    "name": "posterCardHtml",
    "symbol": "posterCardHtml",
    "file": "components/lists/poster-card.js",
    "line": 93,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Compose an HTML button poster for Home and challenge surfaces.",
      "params": [
        "{Object} row - Game row passed to the content and summary renderers.",
        "{Object} [options={}] - Card options.",
        "{string} [options.cls=\"\"] - Extra card classes; no completion class is inferred.",
        "{string} [options.note=\"\"] - Trusted summary note.",
        "{string} [options.attrs=\"\"] - Trusted raw attribute fragment for caller hooks."
      ],
      "returns": "{string} A type=\"button\" card.",
      "requires": [
        "posterContentHtml and posterSummaryHtml, including their cover dependencies."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "cls and row metadata are escaped; note and attrs are trusted markup. Escape every external attribute value.",
      "examples": [
        "posterCardHtml(row, { attrs: `data-game=\"${escapeHtml(String(row._k))}\"` });"
      ]
    }
  },
  {
    "id": "components-lists-poster-card-js-posterClassName-7e7911a595",
    "legacyId": "poster-card-posterClassName",
    "name": "posterClassName",
    "symbol": "posterClassName",
    "file": "components/lists/poster-card.js",
    "line": 110,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Choose grid-style card classes with partial collections taking precedence.",
      "params": [
        "{Object} row - Game row understood by collectionStatus and rowCompleted."
      ],
      "returns": "{string} card, card partial, or card done.",
      "requires": [
        "collectionStatus and rowCompleted from the collection/data controllers."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Only fixed class strings are returned.",
      "examples": [
        "card.className = posterClassName(row);"
      ]
    }
  },
  {
    "id": "components-lists-preview-js-startShotPreview-59eabe46c0",
    "legacyId": "preview-startShotPreview",
    "name": "startShotPreview",
    "symbol": "startShotPreview",
    "file": "components/lists/preview.js",
    "line": 9,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-preview-js-startTrailerPreview-8109230f89",
    "legacyId": "preview-startTrailerPreview",
    "name": "startTrailerPreview",
    "symbol": "startTrailerPreview",
    "file": "components/lists/preview.js",
    "line": 43,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-preview-js-patchEnrichedCells-90167d07a0",
    "legacyId": "preview-patchEnrichedCells",
    "name": "patchEnrichedCells",
    "symbol": "patchEnrichedCells",
    "file": "components/lists/preview.js",
    "line": 98,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-preview-js-populateGridSort-26af3e06ff",
    "legacyId": "preview-populateGridSort",
    "name": "populateGridSort",
    "symbol": "populateGridSort",
    "file": "components/lists/preview.js",
    "line": 133,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-preview-js-renderPager-b027e51e9b",
    "legacyId": "preview-renderPager",
    "name": "renderPager",
    "symbol": "renderPager",
    "file": "components/lists/preview.js",
    "line": 157,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-scan-js-scanDialogHtml-93d1882113",
    "legacyId": "scan-scanDialogHtml",
    "name": "scanDialogHtml",
    "symbol": "scanDialogHtml",
    "file": "components/lists/scan.js",
    "line": 18,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Render the barcode scan dialog's shell: viewfinder, typed-digits form and answer area.",
      "params": [
        "{Object} options - Shell options.",
        "{boolean} options.camera - True when this browser can read barcodes from the camera; false shows only the digits form with a note."
      ],
      "returns": "{string} Dialog inner HTML for openUiDialog (family \"modal\").",
      "requires": [
        "escapeHtml, icon; .scan-* styles in style.css."
      ],
      "events": [
        "Caller wires #scanForm submit, #scanCode input and the [data-scan-*] buttons rendered into #scanAnswer."
      ],
      "cleanup": "No resources; the caller stops the camera stream when the dialog closes.",
      "escaping": "Static markup only.",
      "examples": [
        "openUiDialog({ html: scanDialogHtml({ camera: \"BarcodeDetector\" in window }), label: \"Scan a barcode\" });"
      ]
    }
  },
  {
    "id": "components-lists-scan-js-scanNoteHtml-54009af2fc",
    "legacyId": "scan-scanNoteHtml",
    "name": "scanNoteHtml",
    "symbol": "scanNoteHtml",
    "file": "components/lists/scan.js",
    "line": 48,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Render a one-line status note in the scan dialog (looking up, errors, empty picker).",
      "params": [
        "{string} msg - Plain text.",
        "{Object} [options={}] - Note options.",
        "{string} [options.tag=\"p\"] - \"p\" for the answer area, \"li\" inside a .scan-cands list."
      ],
      "returns": "{string} A .scan-note element.",
      "requires": [
        "escapeHtml; .scan-note styles."
      ],
      "events": [
        "None."
      ],
      "cleanup": "None.",
      "escaping": "msg is escaped.",
      "examples": [
        "host.innerHTML = scanNoteHtml(\"Looking up 045496870010\u2026\");"
      ]
    }
  },
  {
    "id": "components-lists-scan-js-scanChipsHtml-2018e3fcaf",
    "legacyId": "scan-scanChipsHtml",
    "name": "scanChipsHtml",
    "symbol": "scanChipsHtml",
    "file": "components/lists/scan.js",
    "line": 64,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Render the status chips for one game in your collection (Owned / Tracked / Completed / On order).",
      "params": [
        "{Object} st - Ownership summary: {owned, tracked, completed, onorder} booleans."
      ],
      "returns": "{string} Chip HTML using the global search's .s-chip styles; empty when nothing applies.",
      "requires": [
        ".s-chip styles (global search)."
      ],
      "events": [
        "None."
      ],
      "cleanup": "None.",
      "escaping": "Static labels only.",
      "examples": [
        "scanChipsHtml({ owned: true, completed: true });"
      ]
    }
  },
  {
    "id": "components-lists-scan-js-scanCandidateHtml-ef896416ba",
    "legacyId": "scan-scanCandidateHtml",
    "name": "scanCandidateHtml",
    "symbol": "scanCandidateHtml",
    "file": "components/lists/scan.js",
    "line": 86,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Render one possible game for a scanned barcode, with a button to teach it.",
      "params": [
        "{Object} c - {k, title, platform} for the game.",
        "{Object} st - Ownership summary for scanChipsHtml.",
        "{string} [action=\"It's this one\"] - Button label."
      ],
      "returns": "{string} A .scan-cand row with a [data-scan-learn] button carrying the match key.",
      "requires": [
        "escapeHtml, scanChipsHtml; .scan-cand styles."
      ],
      "events": [
        "Caller handles clicks on [data-scan-learn] (value: match key)."
      ],
      "cleanup": "None.",
      "escaping": "Title, platform, key and label are escaped.",
      "examples": [
        "scanCandidateHtml({ k: \"halo2|xbox|2004\", title: \"Halo 2\", platform: \"Xbox\" }, { owned: true });"
      ]
    }
  },
  {
    "id": "components-lists-scan-js-scanAnswerHtml-1263777734",
    "legacyId": "scan-scanAnswerHtml",
    "name": "scanAnswerHtml",
    "symbol": "scanAnswerHtml",
    "file": "components/lists/scan.js",
    "line": 108,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Render the answer for one scanned barcode: the verdict, the matched game and the alternatives.",
      "params": [
        "{Object} a - The /api/upc answer: {code, learned, status, product, query, platform, candidates, best}.",
        "{function(string):Object} ownership - Match key to {row, sheet, owned, tracked, completed, onorder}.",
        "{Object} [options={}] - View state.",
        "{boolean} [options.picking=false] - Show the alternatives and the library picker even when there is a confident match."
      ],
      "returns": "{string} Answer HTML for #scanAnswer.",
      "requires": [
        "escapeHtml, posterCardHtml, scanChipsHtml, scanCandidateHtml; .scan-* styles."
      ],
      "events": [
        "Caller handles [data-scan-learn], [data-scan-forget], [data-scan-wrong], [data-scan-search], [data-scan-again], [data-scan-open] and #scanPick input."
      ],
      "cleanup": "None.",
      "escaping": "Product titles, codes, queries and game fields are escaped; poster markup comes from posterCardHtml.",
      "examples": [
        "host.innerHTML = scanAnswerHtml(answer, scanOwnership);"
      ]
    }
  },
  {
    "id": "components-lists-scan-js-scanPaint-6db0becb7f",
    "legacyId": "scan-scanPaint",
    "name": "scanPaint",
    "symbol": "scanPaint",
    "file": "components/lists/scan.js",
    "line": 162,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Paint the scan dialog's answer area: a note, an answer, or nothing.",
      "params": [
        "{Object|null} content - {note: string} for a status line, {answer, ownership, picking} for an answer, or null to clear."
      ],
      "returns": "{void}",
      "requires": [
        "#scanAnswer from scanDialogHtml; scanNoteHtml and scanAnswerHtml."
      ],
      "events": [
        "Caller's delegated listener on the dialog host keeps working across repaints."
      ],
      "cleanup": "None; a missing #scanAnswer (dialog closed) is a no-op.",
      "escaping": "Delegates to scanNoteHtml / scanAnswerHtml.",
      "examples": [
        "scanPaint({ note: \"Looking up 045496870010\u2026\" });"
      ]
    }
  },
  {
    "id": "components-lists-scan-js-scanPaintPicked-6cc4498e59",
    "legacyId": "scan-scanPaintPicked",
    "name": "scanPaintPicked",
    "symbol": "scanPaintPicked",
    "file": "components/lists/scan.js",
    "line": 182,
    "category": "Game tiles & lists",
    "tab": "games",
    "contract": {
      "summary": "Paint the library picker's results under \"Pick it from your games\".",
      "params": [
        "{Array<Object>|null} rows - Sheet rows ({_k, title|game, platform}) best first; null clears the list; [] says nothing matched.",
        "{function(string):Object} ownership - Match key to the summary scanChipsHtml reads."
      ],
      "returns": "{void}",
      "requires": [
        "#scanPicked from scanAnswerHtml; scanCandidateHtml, scanNoteHtml."
      ],
      "events": [
        "Rows carry [data-scan-learn]; the caller's delegated listener handles them."
      ],
      "cleanup": "None; a missing #scanPicked is a no-op.",
      "escaping": "Delegates to scanCandidateHtml / scanNoteHtml.",
      "examples": [
        "scanPaintPicked(rows.slice(0, 8), scanOwnership);"
      ]
    }
  },
  {
    "id": "components-lists-search-js-renderSearch-a71738b7ef",
    "legacyId": "search-renderSearch",
    "name": "renderSearch",
    "symbol": "renderSearch",
    "file": "components/lists/search.js",
    "line": 6,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-search-js-renderSearchResults-b7dfada450",
    "legacyId": "search-renderSearchResults",
    "name": "renderSearchResults",
    "symbol": "renderSearchResults",
    "file": "components/lists/search.js",
    "line": 22,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-search-js-_renderSearchResults-a6250a62c9",
    "legacyId": "search-_renderSearchResults",
    "name": "_renderSearchResults",
    "symbol": "_renderSearchResults",
    "file": "components/lists/search.js",
    "line": 28,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-search-js-searchPager-ffc7ef8e42",
    "legacyId": "search-searchPager",
    "name": "searchPager",
    "symbol": "searchPager",
    "file": "components/lists/search.js",
    "line": 120,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-table-js-renderTable-2e4d1c54d1",
    "legacyId": "table-renderTable",
    "name": "renderTable",
    "symbol": "renderTable",
    "file": "components/lists/table.js",
    "line": 6,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-table-js-_renderTable-6e85b4f3d7",
    "legacyId": "table-_renderTable",
    "name": "_renderTable",
    "symbol": "_renderTable",
    "file": "components/lists/table.js",
    "line": 12,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-table-js-renderTableView-89d5193ef6",
    "legacyId": "table-renderTableView",
    "name": "renderTableView",
    "symbol": "renderTableView",
    "file": "components/lists/table.js",
    "line": 86,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-table-js-sortValueHtml-4814df89be",
    "legacyId": "table-sortValueHtml",
    "name": "sortValueHtml",
    "symbol": "sortValueHtml",
    "file": "components/lists/table.js",
    "line": 133,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-table-js-cardBodyHtml-b3e4663cc8",
    "legacyId": "table-cardBodyHtml",
    "name": "cardBodyHtml",
    "symbol": "cardBodyHtml",
    "file": "components/lists/table.js",
    "line": 147,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-table-js-renderGrid-658b62c183",
    "legacyId": "table-renderGrid",
    "name": "renderGrid",
    "symbol": "renderGrid",
    "file": "components/lists/table.js",
    "line": 188,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-timeline-js-tlEntry-92e5edeef8",
    "legacyId": "timeline-tlEntry",
    "name": "tlEntry",
    "symbol": "tlEntry",
    "file": "components/lists/timeline.js",
    "line": 5,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-timeline-js-patchTimelineCovers-5d20b090c2",
    "legacyId": "timeline-patchTimelineCovers",
    "name": "patchTimelineCovers",
    "symbol": "patchTimelineCovers",
    "file": "components/lists/timeline.js",
    "line": 47,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-timeline-js-renderTimeline-cffbd0d374",
    "legacyId": "timeline-renderTimeline",
    "name": "renderTimeline",
    "symbol": "renderTimeline",
    "file": "components/lists/timeline.js",
    "line": 65,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-timeline-js-_renderTimeline-30efe350ba",
    "legacyId": "timeline-_renderTimeline",
    "name": "_renderTimeline",
    "symbol": "_renderTimeline",
    "file": "components/lists/timeline.js",
    "line": 71,
    "category": "Game tiles & lists",
    "tab": "games"
  },
  {
    "id": "components-lists-toolbar-html-617cd99de8",
    "name": "Toolbar",
    "file": "components/lists/toolbar.html",
    "line": 1,
    "category": "Game tiles & lists",
    "tab": "games",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-media-attract-shell-html-50a5cd6d67",
    "name": "Attract Shell",
    "file": "components/media/attract-shell.html",
    "line": 1,
    "category": "Media & audio",
    "tab": "games",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-media-attract-js-openAttract-6752000559",
    "legacyId": "attract-openAttract",
    "name": "openAttract",
    "symbol": "openAttract",
    "file": "components/media/attract.js",
    "line": 5,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-attract-js-closeAttract-754362790c",
    "legacyId": "attract-closeAttract",
    "name": "closeAttract",
    "symbol": "closeAttract",
    "file": "components/media/attract.js",
    "line": 30,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-attract-js-attractBuildStage-68e1f4b32d",
    "legacyId": "attract-attractBuildStage",
    "name": "attractBuildStage",
    "symbol": "attractBuildStage",
    "file": "components/media/attract.js",
    "line": 57,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-attract-js-attractArtImg-2f324cc740",
    "legacyId": "attract-attractArtImg",
    "name": "attractArtImg",
    "symbol": "attractArtImg",
    "file": "components/media/attract.js",
    "line": 123,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-attract-js-attractShowArt-8648940b5a",
    "legacyId": "attract-attractShowArt",
    "name": "attractShowArt",
    "symbol": "attractShowArt",
    "file": "components/media/attract.js",
    "line": 150,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-attract-js-attractRunShots-db21297189",
    "legacyId": "attract-attractRunShots",
    "name": "attractRunShots",
    "symbol": "attractRunShots",
    "file": "components/media/attract.js",
    "line": 160,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-attract-js-attractPlayVideo-3a0c92e469",
    "legacyId": "attract-attractPlayVideo",
    "name": "attractPlayVideo",
    "symbol": "attractPlayVideo",
    "file": "components/media/attract.js",
    "line": 183,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-attract-js-attractFillDetail-8772ecdea9",
    "legacyId": "attract-attractFillDetail",
    "name": "attractFillDetail",
    "symbol": "attractFillDetail",
    "file": "components/media/attract.js",
    "line": 230,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-attract-js-attractApplyMuteBtn-5bf670464d",
    "legacyId": "attract-attractApplyMuteBtn",
    "name": "attractApplyMuteBtn",
    "symbol": "attractApplyMuteBtn",
    "file": "components/media/attract.js",
    "line": 250,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-jukebox-js-jbDraw-be9131191c",
    "legacyId": "jukebox-jbDraw",
    "name": "jbDraw",
    "symbol": "jbDraw",
    "file": "components/media/jukebox.js",
    "line": 6,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-lightbox-html-efd91bb22b",
    "name": "Lightbox",
    "file": "components/media/lightbox.html",
    "line": 1,
    "category": "Media & audio",
    "tab": "games",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-media-media-carousel-js-media-d1f4565c24",
    "legacyId": "media-carousel-media",
    "name": "media",
    "symbol": "media",
    "file": "components/media/media-carousel.js",
    "line": 6,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-media-carousel-js-wireCarousel-25aece1d3b",
    "legacyId": "media-carousel-wireCarousel",
    "name": "wireCarousel",
    "symbol": "wireCarousel",
    "file": "components/media/media-carousel.js",
    "line": 19,
    "category": "Media & audio",
    "tab": "games",
    "contract": {
      "summary": "Wire a drawer carousel of trailers, screenshots and artwork.",
      "params": [
        "{HTMLElement} el - Root containing .shots with .shot-view, .shot-count and .shot-cap; prev/next controls are optional.",
        "{Array<Object>|null} items - Ordered entries: {kind:\"video\",id,name} or {kind:\"image\",id,art?}; videos autoplay muted."
      ],
      "returns": "{undefined} Installs navigation/click handlers and displays the first item; no carousel or no items returns early.",
      "requires": [
        "media/shotIds/shotIdx shared globals; YT_BLOCKED, ytSrc, ytWatch, ytFallback, IMG, escapeHtml, openShotSet; .shots styles."
      ],
      "events": [
        "Previous/next cycle slides. Image clicks open the still-only lightbox. This uses shared carousel state; it is intended for the single active drawer."
      ],
      "cleanup": "Remove/replace the carousel subtree to stop embedded playback. No disposer is returned; callers should not mount concurrent independent carousels.",
      "escaping": "Caption text is escaped and image URLs use DOM properties. Items must contain validated media IDs understood by IMG/ytSrc.",
      "examples": [
        "wireCarousel(drawer, [{ kind: \"image\", id: screenshotId }]);"
      ]
    }
  },
  {
    "id": "components-media-media-carousel-js-ytFallback-59a976697f",
    "legacyId": "media-carousel-ytFallback",
    "name": "ytFallback",
    "symbol": "ytFallback",
    "file": "components/media/media-carousel.js",
    "line": 80,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-media-carousel-js-lbShow-4aa89e3e95",
    "legacyId": "media-carousel-lbShow",
    "name": "lbShow",
    "symbol": "lbShow",
    "file": "components/media/media-carousel.js",
    "line": 93,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-media-carousel-js-openLightbox-ee204711ee",
    "legacyId": "media-carousel-openLightbox",
    "name": "openLightbox",
    "symbol": "openLightbox",
    "file": "components/media/media-carousel.js",
    "line": 103,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-media-carousel-js-openShotSet-24507f22a7",
    "legacyId": "media-carousel-openShotSet",
    "name": "openShotSet",
    "symbol": "openShotSet",
    "file": "components/media/media-carousel.js",
    "line": 118,
    "category": "Media & audio",
    "tab": "games",
    "contract": {
      "summary": "Open the shared lightbox with caller-provided still images.",
      "params": [
        "{Array<{url?:string,igdb?:string}>} entries - Nonempty still list; each entry supplies a validated URL or IGDB image ID.",
        "{number} [i=0] - Nonnegative initial index; navigation wraps through the list."
      ],
      "returns": "{undefined} Replaces the shared lightbox image set and opens it.",
      "requires": [
        "openLightbox/lbShow, IMG, $, syncScrollLock; #lightbox, #lbImg, #lbCount, #lbPrev and #lbNext shell elements."
      ],
      "events": [
        "The app wires lightbox navigation and dismissal; this function only selects and opens the set."
      ],
      "cleanup": "Call closeLightbox() to dismiss and release the scroll lock. Keep the shared shell mounted; concurrent sets replace one another.",
      "escaping": "Image URLs are assigned through img.src, not HTML; callers must still supply validated image URLs/IDs.",
      "examples": [
        "openShotSet([{ url: screenshotUrl }], 0);"
      ]
    }
  },
  {
    "id": "components-media-media-carousel-js-closeLightbox-b678395122",
    "legacyId": "media-carousel-closeLightbox",
    "name": "closeLightbox",
    "symbol": "closeLightbox",
    "file": "components/media/media-carousel.js",
    "line": 130,
    "category": "Media & audio",
    "tab": "games",
    "contract": {
      "summary": "Dismiss the shared lightbox and synchronize page scroll locking.",
      "params": [
        "None."
      ],
      "returns": "{undefined} Hides #lightbox.",
      "requires": [
        "$, syncScrollLock and the persistent #lightbox shell."
      ],
      "events": [
        "Called by app dismissal controls and keyboard handling."
      ],
      "cleanup": "Safe to call when already hidden; the shared shell stays mounted.",
      "escaping": "No external text or markup is accepted.",
      "examples": [
        "closeLightbox();"
      ]
    }
  },
  {
    "id": "components-media-media-carousel-js-lightboxOpen-1e6f5ea736",
    "legacyId": "media-carousel-lightboxOpen",
    "name": "lightboxOpen",
    "symbol": "lightboxOpen",
    "file": "components/media/media-carousel.js",
    "line": 131,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-soundtrack-js-soundtrackHtml-a3ee282b49",
    "legacyId": "soundtrack-soundtrackHtml",
    "name": "soundtrackHtml",
    "symbol": "soundtrackHtml",
    "file": "components/media/soundtrack.js",
    "line": 6,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-soundtrack-js-wireSoundtrack-2d2090c818",
    "legacyId": "soundtrack-wireSoundtrack",
    "name": "wireSoundtrack",
    "symbol": "wireSoundtrack",
    "file": "components/media/soundtrack.js",
    "line": 49,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-soundtrack-js-buildOstDock-68dc1e87c5",
    "legacyId": "soundtrack-buildOstDock",
    "name": "buildOstDock",
    "symbol": "buildOstDock",
    "file": "components/media/soundtrack.js",
    "line": 91,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-soundtrack-js-drawOstDock-54e5449b1b",
    "legacyId": "soundtrack-drawOstDock",
    "name": "drawOstDock",
    "symbol": "drawOstDock",
    "file": "components/media/soundtrack.js",
    "line": 125,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-soundtrack-js-drawOstProgress-dc6cb80530",
    "legacyId": "soundtrack-drawOstProgress",
    "name": "drawOstProgress",
    "symbol": "drawOstProgress",
    "file": "components/media/soundtrack.js",
    "line": 136,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-media-soundtrack-js-setOstPlayIcon-ef8c989a24",
    "legacyId": "soundtrack-setOstPlayIcon",
    "name": "setOstPlayIcon",
    "symbol": "setOstPlayIcon",
    "file": "components/media/soundtrack.js",
    "line": 146,
    "category": "Media & audio",
    "tab": "games"
  },
  {
    "id": "components-navigation-app-js-renderAll-55b6e6b7d2",
    "legacyId": "app-renderAll",
    "name": "renderAll",
    "symbol": "renderAll",
    "file": "components/navigation/app.js",
    "line": 5,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-app-js-renderEnrichWait-b3a7c0e665",
    "legacyId": "app-renderEnrichWait",
    "name": "renderEnrichWait",
    "symbol": "renderEnrichWait",
    "file": "components/navigation/app.js",
    "line": 13,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-app-js-updateNavHere-1072447495",
    "legacyId": "app-updateNavHere",
    "name": "updateNavHere",
    "symbol": "updateNavHere",
    "file": "components/navigation/app.js",
    "line": 26,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-app-js-setFreshness-4c317cf051",
    "legacyId": "app-setFreshness",
    "name": "setFreshness",
    "symbol": "setFreshness",
    "file": "components/navigation/app.js",
    "line": 48,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-chrome-js-cmdkRender-debc936a31",
    "legacyId": "chrome-cmdkRender",
    "name": "cmdkRender",
    "symbol": "cmdkRender",
    "file": "components/navigation/chrome.js",
    "line": 5,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-chrome-js-showToast-525209e90a",
    "legacyId": "chrome-showToast",
    "name": "showToast",
    "symbol": "showToast",
    "file": "components/navigation/chrome.js",
    "line": 39,
    "category": "Navigation & account",
    "tab": "home",
    "contract": {
      "summary": "Show a short status message in the persistent app toast.",
      "params": [
        "{string} msg - Plain message text.",
        "{string} [ico] - Optional trusted sprite identifier."
      ],
      "returns": "{undefined} Updates #toast and schedules its dismissal.",
      "requires": [
        "$, icon, escapeHtml; persistent #toast element and .toast styles."
      ],
      "events": [
        "No action events; the toast fades after 2.5 seconds."
      ],
      "cleanup": "Keep #toast mounted for the app lifetime. The function manages its display timer and returns no disposer.",
      "escaping": "msg is escaped. ico must be a trusted application icon identifier.",
      "examples": [
        "showToast(\"Saved\", \"i-check\");"
      ]
    }
  },
  {
    "id": "components-navigation-chrome-js-applyAdminUI-14750e8f29",
    "legacyId": "chrome-applyAdminUI",
    "name": "applyAdminUI",
    "symbol": "applyAdminUI",
    "file": "components/navigation/chrome.js",
    "line": 50,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-chrome-js-openAuthModal-66fe8611aa",
    "legacyId": "chrome-openAuthModal",
    "name": "openAuthModal",
    "symbol": "openAuthModal",
    "file": "components/navigation/chrome.js",
    "line": 90,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-chrome-js-openLoginDialog-3872d0104b",
    "legacyId": "chrome-openLoginDialog",
    "name": "openLoginDialog",
    "symbol": "openLoginDialog",
    "file": "components/navigation/chrome.js",
    "line": 97,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-chrome-js-openAccountMenu-bb12cdea9d",
    "legacyId": "chrome-openAccountMenu",
    "name": "openAccountMenu",
    "symbol": "openAccountMenu",
    "file": "components/navigation/chrome.js",
    "line": 129,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-chrome-js-openPasswordDialog-be56a23080",
    "legacyId": "chrome-openPasswordDialog",
    "name": "openPasswordDialog",
    "symbol": "openPasswordDialog",
    "file": "components/navigation/chrome.js",
    "line": 146,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-command-palette-html-ee01f8757f",
    "name": "Command Palette",
    "file": "components/navigation/command-palette.html",
    "line": 1,
    "category": "Navigation & account",
    "tab": "home",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-navigation-gamepad-js-gpVisible-b4865d4987",
    "legacyId": "gamepad-gpVisible",
    "name": "gpVisible",
    "symbol": "gpVisible",
    "file": "components/navigation/gamepad.js",
    "line": 10,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-gamepad-js-gpSvg-3b9a8152b3",
    "legacyId": "gamepad-gpSvg",
    "name": "gpSvg",
    "symbol": "gpSvg",
    "file": "components/navigation/gamepad.js",
    "line": 24,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-gamepad-js-gpGlyphs-8128d3c3c2",
    "legacyId": "gamepad-gpGlyphs",
    "name": "gpGlyphs",
    "symbol": "gpGlyphs",
    "file": "components/navigation/gamepad.js",
    "line": 29,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-gamepad-js-gpRenderHints-a15b86e124",
    "legacyId": "gamepad-gpRenderHints",
    "name": "gpRenderHints",
    "symbol": "gpRenderHints",
    "file": "components/navigation/gamepad.js",
    "line": 38,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-header-html-1b0acf8bb7",
    "name": "Header",
    "file": "components/navigation/header.html",
    "line": 1,
    "category": "Navigation & account",
    "tab": "home",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-navigation-konami-js-konamiSprite-60717f6454",
    "legacyId": "konami-konamiSprite",
    "name": "konamiSprite",
    "symbol": "konamiSprite",
    "file": "components/navigation/konami.js",
    "line": 5,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-konami-js-konamiRun-50590696bf",
    "legacyId": "konami-konamiRun",
    "name": "konamiRun",
    "symbol": "konamiRun",
    "file": "components/navigation/konami.js",
    "line": 25,
    "category": "Navigation & account",
    "tab": "home"
  },
  {
    "id": "components-navigation-mobile-controls-html-8f9a371377",
    "name": "Mobile Controls",
    "file": "components/navigation/mobile-controls.html",
    "line": 1,
    "category": "Navigation & account",
    "tab": "home",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-navigation-sidebar-html-522dab3c0c",
    "name": "Sidebar",
    "file": "components/navigation/sidebar.html",
    "line": 1,
    "category": "Navigation & account",
    "tab": "home",
    "description": "Component source discovered automatically from its folder."
  },
  {
    "id": "components-panels-panel-js-panelHtml-8638176a6a",
    "legacyId": "panel-panelHtml",
    "name": "panelHtml",
    "symbol": "panelHtml",
    "file": "components/panels/panel.js",
    "line": 20,
    "category": "Detail drawer",
    "tab": "games",
    "contract": {
      "summary": "Render the shared shell for source and feature panels.",
      "params": [
        "{Object|null} config - Null hides the panel.",
        "{string} [config.headingHtml=\"\"] - Trusted heading fragment; empty omits the heading.",
        "{string} [config.bodyHtml=\"\"] - Trusted body fragment.",
        "{string} [config.className=\"\"] - Additional feature classes.",
        "{Object<string,*>} [config.data={}] - data-* suffixes and values; keys must match /^[a-z][a-z0-9-]*$/."
      ],
      "returns": "{string} Panel HTML, or an empty string for null; invalid data keys throw TypeError.",
      "requires": [
        "escapeHtml; .hltb and .hltb-head styles."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "headingHtml and bodyHtml are trusted renderer output; escape external data before composing them. Classes and data values are escaped.",
      "examples": [
        "panelHtml({ className: \"my-panel\", data: { \"game-key\": key }, headingHtml: \"Details\", bodyHtml: escapeHtml(title) });"
      ]
    }
  },
  {
    "id": "components-panels-panel-js-sourcePanelHtml-e11320b47d",
    "legacyId": "panel-sourcePanelHtml",
    "name": "sourcePanelHtml",
    "symbol": "sourcePanelHtml",
    "file": "components/panels/panel.js",
    "line": 41,
    "category": "Detail drawer",
    "tab": "games",
    "contract": {
      "summary": "Adapt source data into the shared panel shell.",
      "params": [
        "{string} source - Own key of SOURCE_PANEL_DATA; unknown keys throw TypeError.",
        "{*} data - Input expected by that source adapter, usually a game key; hltb accepts a record."
      ],
      "returns": "{string} Panel HTML; adapters return null to hide unavailable content.",
      "requires": [
        "SOURCE_PANEL_DATA from panels/sources.js and panelHtml; each adapter documents its source globals in its implementation."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Adapters must escape external text and URLs before returning trusted heading/body fragments.",
      "examples": [
        "sourcePanelHtml(\"hltb\", { main: 18, mainPlus: 25, hundred: 40 });"
      ]
    }
  },
  {
    "id": "components-panels-panel-js-panelRowHtml-e1385ffa60",
    "legacyId": "panel-panelRowHtml",
    "name": "panelRowHtml",
    "symbol": "panelRowHtml",
    "file": "components/panels/panel.js",
    "line": 62,
    "category": "Detail drawer",
    "tab": "games",
    "contract": {
      "summary": "Render a label/value row inside a shared panel.",
      "params": [
        "{Object} options - Required row configuration.",
        "{string} options.labelHtml - Trusted label fragment.",
        "{string} options.valueHtml - Trusted value fragment inside a b element.",
        "{string} [options.className=\"\"] - Extra row classes.",
        "{string|null} [options.valueClass=null] - Value classes; null omits the class attribute."
      ],
      "returns": "{string} A .hltb-row element.",
      "requires": [
        "escapeHtml and .hltb-row styles."
      ],
      "events": [
        "None. The caller owns state and event wiring."
      ],
      "cleanup": "No resources or listeners are allocated; the caller owns any inserted DOM.",
      "escaping": "Label and value fragments are inserted as HTML. Class names are escaped.",
      "examples": [
        "panelRowHtml({ labelHtml: \"Status\", valueHtml: escapeHtml(status), valueClass: \"good\" });"
      ]
    }
  },
  {
    "id": "components-panels-sources-js-_PCGW_TONE-ff36ff1e5a",
    "legacyId": "sources-_PCGW_TONE",
    "name": "_PCGW_TONE",
    "symbol": "_PCGW_TONE",
    "file": "components/panels/sources.js",
    "line": 5,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-panels-sources-js-pcgwCell-52fae8a69c",
    "legacyId": "sources-pcgwCell",
    "name": "pcgwCell",
    "symbol": "pcgwCell",
    "file": "components/panels/sources.js",
    "line": 6,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-panels-sources-js-SOURCE_PANEL_DATA-17d6f10238",
    "legacyId": "sources-SOURCE_PANEL_DATA",
    "name": "SOURCE_PANEL_DATA",
    "symbol": "SOURCE_PANEL_DATA",
    "file": "components/panels/sources.js",
    "line": 9,
    "category": "Detail drawer",
    "tab": "games"
  },
  {
    "id": "components-recommendations-recs-js-recsMsg-ae836c1b38",
    "legacyId": "recs-recsMsg",
    "name": "recsMsg",
    "symbol": "recsMsg",
    "file": "components/recommendations/recs.js",
    "line": 5,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-recs-js-recsReady-61f9a96e3b",
    "legacyId": "recs-recsReady",
    "name": "recsReady",
    "symbol": "recsReady",
    "file": "components/recommendations/recs.js",
    "line": 11,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-recs-js-recsPredictBadge-b5373a6c17",
    "legacyId": "recs-recsPredictBadge",
    "name": "recsPredictBadge",
    "symbol": "recsPredictBadge",
    "file": "components/recommendations/recs.js",
    "line": 58,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-recs-js-recsDrawerHtml-1123a3f0cc",
    "legacyId": "recs-recsDrawerHtml",
    "name": "recsDrawerHtml",
    "symbol": "recsDrawerHtml",
    "file": "components/recommendations/recs.js",
    "line": 66,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-swipe-js-swipePlatformHtml-cea71f7459",
    "legacyId": "swipe-swipePlatformHtml",
    "name": "swipePlatformHtml",
    "symbol": "swipePlatformHtml",
    "file": "components/recommendations/swipe.js",
    "line": 5,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-swipe-js-swipeMessage-8b6fe2525f",
    "legacyId": "swipe-swipeMessage",
    "name": "swipeMessage",
    "symbol": "swipeMessage",
    "file": "components/recommendations/swipe.js",
    "line": 29,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-swipe-js-openSwipeSettings-6548e1e46c",
    "legacyId": "swipe-openSwipeSettings",
    "name": "openSwipeSettings",
    "symbol": "openSwipeSettings",
    "file": "components/recommendations/swipe.js",
    "line": 34,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-swipe-js-swipeCardHtml-4e430f25d5",
    "legacyId": "swipe-swipeCardHtml",
    "name": "swipeCardHtml",
    "symbol": "swipeCardHtml",
    "file": "components/recommendations/swipe.js",
    "line": 122,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-swipe-js-renderSwipe-a5ed174ca4",
    "legacyId": "swipe-renderSwipe",
    "name": "renderSwipe",
    "symbol": "renderSwipe",
    "file": "components/recommendations/swipe.js",
    "line": 177,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-translations-js-twMsg-9232adbc1d",
    "legacyId": "translations-twMsg",
    "name": "twMsg",
    "symbol": "twMsg",
    "file": "components/recommendations/translations.js",
    "line": 5,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-translations-js-twAlertsHtml-0d9f18700c",
    "legacyId": "translations-twAlertsHtml",
    "name": "twAlertsHtml",
    "symbol": "twAlertsHtml",
    "file": "components/recommendations/translations.js",
    "line": 10,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-translations-js-translationsReady-ffedea1b37",
    "legacyId": "translations-translationsReady",
    "name": "translationsReady",
    "symbol": "translationsReady",
    "file": "components/recommendations/translations.js",
    "line": 50,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-translations-js-twDrawerHtml-b1f507ddfa",
    "legacyId": "translations-twDrawerHtml",
    "name": "twDrawerHtml",
    "symbol": "twDrawerHtml",
    "file": "components/recommendations/translations.js",
    "line": 79,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-wishlist-js-wishlistDealHtml-917e2fdfa7",
    "legacyId": "wishlist-wishlistDealHtml",
    "name": "wishlistDealHtml",
    "symbol": "wishlistDealHtml",
    "file": "components/recommendations/wishlist.js",
    "line": 8,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-wishlist-js-wishlistMapHtml-1138af294b",
    "legacyId": "wishlist-wishlistMapHtml",
    "name": "wishlistMapHtml",
    "symbol": "wishlistMapHtml",
    "file": "components/recommendations/wishlist.js",
    "line": 50,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-wishlist-js-wishlistPriceBadge-565b0254e0",
    "legacyId": "wishlist-wishlistPriceBadge",
    "name": "wishlistPriceBadge",
    "symbol": "wishlistPriceBadge",
    "file": "components/recommendations/wishlist.js",
    "line": 68,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-recommendations-wishlist-js-wishlistPriceLine-59f18daf76",
    "legacyId": "wishlist-wishlistPriceLine",
    "name": "wishlistPriceLine",
    "symbol": "wishlistPriceLine",
    "file": "components/recommendations/wishlist.js",
    "line": 84,
    "category": "Recommendations & wishlist",
    "tab": "recs"
  },
  {
    "id": "components-shelf-hardware-js-renderHardware-1c28174ccc",
    "legacyId": "hardware-renderHardware",
    "name": "renderHardware",
    "symbol": "renderHardware",
    "file": "components/shelf/hardware.js",
    "line": 9,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hwOpen-bf8cf2ce6e",
    "legacyId": "hardware-hwOpen",
    "name": "hwOpen",
    "symbol": "hwOpen",
    "file": "components/shelf/hardware.js",
    "line": 19,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-HW_KIND_LABEL-6c66df2c15",
    "legacyId": "hardware-HW_KIND_LABEL",
    "name": "HW_KIND_LABEL",
    "symbol": "HW_KIND_LABEL",
    "file": "components/shelf/hardware.js",
    "line": 31,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-HW_COND_LABEL-0e4a247e1c",
    "legacyId": "hardware-HW_COND_LABEL",
    "name": "HW_COND_LABEL",
    "symbol": "HW_COND_LABEL",
    "file": "components/shelf/hardware.js",
    "line": 32,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hwMoney-3f59bd624b",
    "legacyId": "hardware-hwMoney",
    "name": "hwMoney",
    "symbol": "hwMoney",
    "file": "components/shelf/hardware.js",
    "line": 34,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hwMonth-2667eeca80",
    "legacyId": "hardware-hwMonth",
    "name": "hwMonth",
    "symbol": "hwMonth",
    "file": "components/shelf/hardware.js",
    "line": 37,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hardwareValueHtml-7064b622f3",
    "legacyId": "hardware-hardwareValueHtml",
    "name": "hardwareValueHtml",
    "symbol": "hardwareValueHtml",
    "file": "components/shelf/hardware.js",
    "line": 44,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hwSubline-54ba4af177",
    "legacyId": "hardware-hwSubline",
    "name": "hwSubline",
    "symbol": "hwSubline",
    "file": "components/shelf/hardware.js",
    "line": 60,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hardwareCardHtml-d10bb7c82a",
    "legacyId": "hardware-hardwareCardHtml",
    "name": "hardwareCardHtml",
    "symbol": "hardwareCardHtml",
    "file": "components/shelf/hardware.js",
    "line": 65,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hwSummary-3e4dbaf93a",
    "legacyId": "hardware-hwSummary",
    "name": "hwSummary",
    "symbol": "hwSummary",
    "file": "components/shelf/hardware.js",
    "line": 72,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hardwarePageHtml-2bdd209bac",
    "legacyId": "hardware-hardwarePageHtml",
    "name": "hardwarePageHtml",
    "symbol": "hardwarePageHtml",
    "file": "components/shelf/hardware.js",
    "line": 88,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hwPriceRows-9db0ff4d62",
    "legacyId": "hardware-hwPriceRows",
    "name": "hwPriceRows",
    "symbol": "hwPriceRows",
    "file": "components/shelf/hardware.js",
    "line": 126,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hardwareDetailHtml-0038f35d22",
    "legacyId": "hardware-hardwareDetailHtml",
    "name": "hardwareDetailHtml",
    "symbol": "hardwareDetailHtml",
    "file": "components/shelf/hardware.js",
    "line": 132,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hardwareCandidatesHtml-bb1c0d0894",
    "legacyId": "hardware-hardwareCandidatesHtml",
    "name": "hardwareCandidatesHtml",
    "symbol": "hardwareCandidatesHtml",
    "file": "components/shelf/hardware.js",
    "line": 165,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-gameyeThumb-1a04f78687",
    "legacyId": "hardware-gameyeThumb",
    "name": "gameyeThumb",
    "symbol": "gameyeThumb",
    "file": "components/shelf/hardware.js",
    "line": 183,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hardwareFormHtml-ad8351cd3a",
    "legacyId": "hardware-hardwareFormHtml",
    "name": "hardwareFormHtml",
    "symbol": "hardwareFormHtml",
    "file": "components/shelf/hardware.js",
    "line": 189,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-openHardwareDetail-8550126db5",
    "legacyId": "hardware-openHardwareDetail",
    "name": "openHardwareDetail",
    "symbol": "openHardwareDetail",
    "file": "components/shelf/hardware.js",
    "line": 247,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-hwPlatforms-8f88b07096",
    "legacyId": "hardware-hwPlatforms",
    "name": "hwPlatforms",
    "symbol": "hwPlatforms",
    "file": "components/shelf/hardware.js",
    "line": 257,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-hardware-js-openHardwareEditor-d80cc89405",
    "legacyId": "hardware-openHardwareEditor",
    "name": "openHardwareEditor",
    "symbol": "openHardwareEditor",
    "file": "components/shelf/hardware.js",
    "line": 265,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-media-js-objHtml-b93425fbaa",
    "legacyId": "media-objHtml",
    "name": "objHtml",
    "symbol": "objHtml",
    "file": "components/shelf/media.js",
    "line": 5,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-media-js-discHtml-fd17981d4f",
    "legacyId": "media-discHtml",
    "name": "discHtml",
    "symbol": "discHtml",
    "file": "components/shelf/media.js",
    "line": 40,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-media-js-mediaModelHtml-dd34824fe0",
    "legacyId": "media-mediaModelHtml",
    "name": "mediaModelHtml",
    "symbol": "mediaModelHtml",
    "file": "components/shelf/media.js",
    "line": 57,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-media-js-mediaPanelHtml-92cf20fd3a",
    "legacyId": "media-mediaPanelHtml",
    "name": "mediaPanelHtml",
    "symbol": "mediaPanelHtml",
    "file": "components/shelf/media.js",
    "line": 67,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-media-js-openManual-05d6df156a",
    "legacyId": "media-openManual",
    "name": "openManual",
    "symbol": "openManual",
    "file": "components/shelf/media.js",
    "line": 104,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-media-js-mediaRimColour-0b96f8c8b9",
    "legacyId": "media-mediaRimColour",
    "name": "mediaRimColour",
    "symbol": "mediaRimColour",
    "file": "components/shelf/media.js",
    "line": 166,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-PC_PART_LABEL-79660b483a",
    "legacyId": "pc-builds-PC_PART_LABEL",
    "name": "PC_PART_LABEL",
    "symbol": "PC_PART_LABEL",
    "file": "components/shelf/pc-builds.js",
    "line": 10,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-PC_PART_ORDER-234aca4ff5",
    "legacyId": "pc-builds-PC_PART_ORDER",
    "name": "PC_PART_ORDER",
    "symbol": "PC_PART_ORDER",
    "file": "components/shelf/pc-builds.js",
    "line": 15,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-PC_BUILD_LABEL-a062acef2a",
    "legacyId": "pc-builds-PC_BUILD_LABEL",
    "name": "PC_BUILD_LABEL",
    "symbol": "PC_BUILD_LABEL",
    "file": "components/shelf/pc-builds.js",
    "line": 16,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-PCW_SITE-623c358b04",
    "legacyId": "pc-builds-PCW_SITE",
    "name": "PCW_SITE",
    "symbol": "PCW_SITE",
    "file": "components/shelf/pc-builds.js",
    "line": 18,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcwAttributionHtml-c6100b6b2d",
    "legacyId": "pc-builds-pcwAttributionHtml",
    "name": "pcwAttributionHtml",
    "symbol": "pcwAttributionHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 22,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcPartTitle-d47dd71dc0",
    "legacyId": "pc-builds-pcPartTitle",
    "name": "pcPartTitle",
    "symbol": "pcPartTitle",
    "file": "components/shelf/pc-builds.js",
    "line": 27,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcSortParts-5d9c157675",
    "legacyId": "pc-builds-pcSortParts",
    "name": "pcSortParts",
    "symbol": "pcSortParts",
    "file": "components/shelf/pc-builds.js",
    "line": 28,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcEstimate-7222be282c",
    "legacyId": "pc-builds-pcEstimate",
    "name": "pcEstimate",
    "symbol": "pcEstimate",
    "file": "components/shelf/pc-builds.js",
    "line": 34,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcEstimateHtml-8eb64e38f8",
    "legacyId": "pc-builds-pcEstimateHtml",
    "name": "pcEstimateHtml",
    "symbol": "pcEstimateHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 49,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcPartRowHtml-14bdbffd56",
    "legacyId": "pc-builds-pcPartRowHtml",
    "name": "pcPartRowHtml",
    "symbol": "pcPartRowHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 54,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcPanelHtml-5a2003b646",
    "legacyId": "pc-builds-pcPanelHtml",
    "name": "pcPanelHtml",
    "symbol": "pcPanelHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 65,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-hardwarePcHtml-727209590b",
    "legacyId": "pc-builds-hardwarePcHtml",
    "name": "hardwarePcHtml",
    "symbol": "hardwarePcHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 79,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcMarketHtml-9db6ec3020",
    "legacyId": "pc-builds-pcMarketHtml",
    "name": "pcMarketHtml",
    "symbol": "pcMarketHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 104,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcMarketOptionsHtml-13c8e12352",
    "legacyId": "pc-builds-pcMarketOptionsHtml",
    "name": "pcMarketOptionsHtml",
    "symbol": "pcMarketOptionsHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 125,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcPartDetailHtml-c9e6c0dcf4",
    "legacyId": "pc-builds-pcPartDetailHtml",
    "name": "pcPartDetailHtml",
    "symbol": "pcPartDetailHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 142,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcPartFormHtml-eef7247043",
    "legacyId": "pc-builds-pcPartFormHtml",
    "name": "pcPartFormHtml",
    "symbol": "pcPartFormHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 172,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-pcBuildFormHtml-07dbc12a7e",
    "legacyId": "pc-builds-pcBuildFormHtml",
    "name": "pcBuildFormHtml",
    "symbol": "pcBuildFormHtml",
    "file": "components/shelf/pc-builds.js",
    "line": 203,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-openPartDetail-f55dc127e2",
    "legacyId": "pc-builds-openPartDetail",
    "name": "openPartDetail",
    "symbol": "openPartDetail",
    "file": "components/shelf/pc-builds.js",
    "line": 222,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-openPartEditor-4600503d6e",
    "legacyId": "pc-builds-openPartEditor",
    "name": "openPartEditor",
    "symbol": "openPartEditor",
    "file": "components/shelf/pc-builds.js",
    "line": 239,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-openBuildEditor-b0305867e9",
    "legacyId": "pc-builds-openBuildEditor",
    "name": "openBuildEditor",
    "symbol": "openBuildEditor",
    "file": "components/shelf/pc-builds.js",
    "line": 291,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-pc-builds-js-openBuildRemove-907c42845a",
    "legacyId": "pc-builds-openBuildRemove",
    "name": "openBuildRemove",
    "symbol": "openBuildRemove",
    "file": "components/shelf/pc-builds.js",
    "line": 322,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-stdSpineHtml-2bc1e50411",
    "legacyId": "shelf-stdSpineHtml",
    "name": "stdSpineHtml",
    "symbol": "stdSpineHtml",
    "file": "components/shelf/shelf.js",
    "line": 31,
    "category": "Shelf & physical media",
    "tab": "shelf",
    "contract": {
      "summary": "The printed spine of a box with no scanned spine, as the inner markup of a\n  `.std` spine: an Evercade cartridge's numbered spine, the platform's learned template\n  with the title set on it, or the hand-drawn brand band and title.",
      "params": [
        "{object} g - A shelf payload row: `t` title, `p` platform, `case` {w,h,d} in mm,\n  `hue` the spine colour, and `cart` {line, n} on an Evercade cartridge."
      ],
      "returns": "{string} Spans for a `.sh-spine.std` button or a `.f-left.std` case wall; one\n  `.sp-name` holds the title in every variant, for shFitName to fit.",
      "requires": [
        "shelfState.spines (learned templates), spineStyle, EVERCADE_LINES, shTitlePx,\n  shPx and spineTplUrl from static/shelf.js; escapeHtml."
      ],
      "events": [
        "None; the shelf delegates clicks on the spine that holds it."
      ],
      "cleanup": "Markup only, replaced whenever the shelf repaints.",
      "escaping": "The title goes through escapeHtml; the cartridge number is formatted from an\n  integer and the colours come from tables in code or the server's learned meta.",
      "examples": [
        "`<button class=\"sh-spine std\" style=\"background:${spineStyle(g.p).base}\">${stdSpineHtml(g)}</button>`"
      ]
    }
  },
  {
    "id": "components-shelf-shelf-js-renderShelf-8dea98df57",
    "legacyId": "shelf-renderShelf",
    "name": "renderShelf",
    "symbol": "renderShelf",
    "file": "components/shelf/shelf.js",
    "line": 55,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-_renderShelf-4e8d66d320",
    "legacyId": "shelf-_renderShelf",
    "name": "_renderShelf",
    "symbol": "_renderShelf",
    "file": "components/shelf/shelf.js",
    "line": 61,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-shSpineHtml-23b98bac3b",
    "legacyId": "shelf-shSpineHtml",
    "name": "shSpineHtml",
    "symbol": "shSpineHtml",
    "file": "components/shelf/shelf.js",
    "line": 108,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-SHELF_SHORT-11c6bb70e1",
    "legacyId": "shelf-SHELF_SHORT",
    "name": "SHELF_SHORT",
    "symbol": "SHELF_SHORT",
    "file": "components/shelf/shelf.js",
    "line": 131,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-shRunNames-e4a85964ed",
    "legacyId": "shelf-shRunNames",
    "name": "shRunNames",
    "symbol": "shRunNames",
    "file": "components/shelf/shelf.js",
    "line": 147,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-shLabelCtx-bee1209086",
    "legacyId": "shelf-shLabelCtx",
    "name": "shLabelCtx",
    "symbol": "shLabelCtx",
    "file": "components/shelf/shelf.js",
    "line": 159,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-shLabelPx-055cabe909",
    "legacyId": "shelf-shLabelPx",
    "name": "shLabelPx",
    "symbol": "shLabelPx",
    "file": "components/shelf/shelf.js",
    "line": 160,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-shRunMin-1ddc43f6c0",
    "legacyId": "shelf-shRunMin",
    "name": "shRunMin",
    "symbol": "shRunMin",
    "file": "components/shelf/shelf.js",
    "line": 175,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-shRunLabel-ef43763313",
    "legacyId": "shelf-shRunLabel",
    "name": "shRunLabel",
    "symbol": "shRunLabel",
    "file": "components/shelf/shelf.js",
    "line": 176,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-shHandHtml-128849df7e",
    "legacyId": "shelf-shHandHtml",
    "name": "shHandHtml",
    "symbol": "shHandHtml",
    "file": "components/shelf/shelf.js",
    "line": 197,
    "category": "Shelf & physical media",
    "tab": "shelf",
    "contract": {
      "summary": "The in-hand toolbar on the pulled box's card: the box before and after it on the\n  shelf, turn it over, and look closer.",
      "params": [
        "{void} none - Takes no arguments; the labels are the resting state."
      ],
      "returns": "{string} A `.sh-hand` row with `#shPrev`, `#shTurn`, `#shZoom` and `#shNext`.",
      "requires": [
        "static/shelf.js binds the buttons (shelfStep, shelfTurn, shelfZoom) after each\n  build and keeps their labels, pressed state and disabled ends current (shSyncHand)."
      ],
      "events": [
        "None of its own; the shelf card binds onclick on each button after it renders."
      ],
      "cleanup": "Markup only. The card's innerHTML is replaced with each pulled box, taking the handlers with it.",
      "escaping": "Static labels only; nothing from the data is interpolated.",
      "examples": [
        "el.innerHTML = `<h3>\u2026</h3>${shHandHtml()}`;"
      ]
    }
  },
  {
    "id": "components-shelf-shelf-js-paintShelfRows-e448b8cca8",
    "legacyId": "shelf-paintShelfRows",
    "name": "paintShelfRows",
    "symbol": "paintShelfRows",
    "file": "components/shelf/shelf.js",
    "line": 206,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-shelfCase-18b42fc91e",
    "legacyId": "shelf-shelfCase",
    "name": "shelfCase",
    "symbol": "shelfCase",
    "file": "components/shelf/shelf.js",
    "line": 290,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-shBuild-576f04f2e1",
    "legacyId": "shelf-shBuild",
    "name": "shBuild",
    "symbol": "shBuild",
    "file": "components/shelf/shelf.js",
    "line": 301,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-shelf-shelf-js-openCoverEditor-50080213f5",
    "legacyId": "shelf-openCoverEditor",
    "name": "openCoverEditor",
    "symbol": "openCoverEditor",
    "file": "components/shelf/shelf.js",
    "line": 542,
    "category": "Shelf & physical media",
    "tab": "shelf"
  },
  {
    "id": "components-statistics-charts-js-chartTipEl-bbebb19fac",
    "legacyId": "charts-chartTipEl",
    "name": "chartTipEl",
    "symbol": "chartTipEl",
    "file": "components/statistics/charts.js",
    "line": 5,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-charts-js-barsH-ac7ceae81d",
    "legacyId": "charts-barsH",
    "name": "barsH",
    "symbol": "barsH",
    "file": "components/statistics/charts.js",
    "line": 16,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-charts-js-barsV-1a8eeb84f5",
    "legacyId": "charts-barsV",
    "name": "barsV",
    "symbol": "barsV",
    "file": "components/statistics/charts.js",
    "line": 44,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-charts-js-donut-aeba305968",
    "legacyId": "charts-donut",
    "name": "donut",
    "symbol": "donut",
    "file": "components/statistics/charts.js",
    "line": 69,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-charts-js-multiLine-d31fa1ab85",
    "legacyId": "charts-multiLine",
    "name": "multiLine",
    "symbol": "multiLine",
    "file": "components/statistics/charts.js",
    "line": 101,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-charts-js-heatmap-ba16ccbd3d",
    "legacyId": "charts-heatmap",
    "name": "heatmap",
    "symbol": "heatmap",
    "file": "components/statistics/charts.js",
    "line": 191,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-charts-js-intervals-8af8a4ee59",
    "legacyId": "charts-intervals",
    "name": "intervals",
    "symbol": "intervals",
    "file": "components/statistics/charts.js",
    "line": 255,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-charts-js-scatter-3fdfaaa24b",
    "legacyId": "charts-scatter",
    "name": "scatter",
    "symbol": "scatter",
    "file": "components/statistics/charts.js",
    "line": 315,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-charts-js-radar-6515512754",
    "legacyId": "charts-radar",
    "name": "radar",
    "symbol": "radar",
    "file": "components/statistics/charts.js",
    "line": 348,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-charts-js-posterRow-621e5dbcb1",
    "legacyId": "charts-posterRow",
    "name": "posterRow",
    "symbol": "posterRow",
    "file": "components/statistics/charts.js",
    "line": 389,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-reviews-js-reviewStats-b4e95e509d",
    "legacyId": "reviews-reviewStats",
    "name": "reviewStats",
    "symbol": "reviewStats",
    "file": "components/statistics/reviews.js",
    "line": 5,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-svgBarsH-0c97c2e85b",
    "legacyId": "stats-svgBarsH",
    "name": "svgBarsH",
    "symbol": "svgBarsH",
    "file": "components/statistics/stats.js",
    "line": 5,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-svgBarsV-5051641cb9",
    "legacyId": "stats-svgBarsV",
    "name": "svgBarsV",
    "symbol": "svgBarsV",
    "file": "components/statistics/stats.js",
    "line": 20,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-svgDonut-4c808f3807",
    "legacyId": "stats-svgDonut",
    "name": "svgDonut",
    "symbol": "svgDonut",
    "file": "components/statistics/stats.js",
    "line": 34,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-statCard-bad1fe1560",
    "legacyId": "stats-statCard",
    "name": "statCard",
    "symbol": "statCard",
    "file": "components/statistics/stats.js",
    "line": 58,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-statPanel-25db5606b7",
    "legacyId": "stats-statPanel",
    "name": "statPanel",
    "symbol": "statPanel",
    "file": "components/statistics/stats.js",
    "line": 72,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-sect-91621f9886",
    "legacyId": "stats-sect",
    "name": "sect",
    "symbol": "sect",
    "file": "components/statistics/stats.js",
    "line": 77,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-statsNav-53b18378a3",
    "legacyId": "stats-statsNav",
    "name": "statsNav",
    "symbol": "statsNav",
    "file": "components/statistics/stats.js",
    "line": 82,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-statsNavGrid-d0fd54ba53",
    "legacyId": "stats-statsNavGrid",
    "name": "statsNavGrid",
    "symbol": "statsNavGrid",
    "file": "components/statistics/stats.js",
    "line": 88,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-yearInReview-3e0589f748",
    "legacyId": "stats-yearInReview",
    "name": "yearInReview",
    "symbol": "yearInReview",
    "file": "components/statistics/stats.js",
    "line": 96,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-burnDown-2a59f64125",
    "legacyId": "stats-burnDown",
    "name": "burnDown",
    "symbol": "burnDown",
    "file": "components/statistics/stats.js",
    "line": 171,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-predictionPanel-11b5426f0b",
    "legacyId": "stats-predictionPanel",
    "name": "predictionPanel",
    "symbol": "predictionPanel",
    "file": "components/statistics/stats.js",
    "line": 200,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-renderStats-d4d5132aff",
    "legacyId": "stats-renderStats",
    "name": "renderStats",
    "symbol": "renderStats",
    "file": "components/statistics/stats.js",
    "line": 245,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-renderStatsOverview-9ec339cacd",
    "legacyId": "stats-renderStatsOverview",
    "name": "renderStatsOverview",
    "symbol": "renderStatsOverview",
    "file": "components/statistics/stats.js",
    "line": 279,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-renderStatsCompleted-b982b4ade8",
    "legacyId": "stats-renderStatsCompleted",
    "name": "renderStatsCompleted",
    "symbol": "renderStatsCompleted",
    "file": "components/statistics/stats.js",
    "line": 321,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-renderStatsBacklog-1b1cbd5d7f",
    "legacyId": "stats-renderStatsBacklog",
    "name": "renderStatsBacklog",
    "symbol": "renderStatsBacklog",
    "file": "components/statistics/stats.js",
    "line": 503,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-renderStatsPurchases-ba51efc57a",
    "legacyId": "stats-renderStatsPurchases",
    "name": "renderStatsPurchases",
    "symbol": "renderStatsPurchases",
    "file": "components/statistics/stats.js",
    "line": 515,
    "category": "Charts & statistics",
    "tab": "stats"
  },
  {
    "id": "components-statistics-stats-js-renderStatsReviews-4f1f6dc123",
    "legacyId": "stats-renderStatsReviews",
    "name": "renderStatsReviews",
    "symbol": "renderStatsReviews",
    "file": "components/statistics/stats.js",
    "line": 629,
    "category": "Charts & statistics",
    "tab": "stats"
  }
];
