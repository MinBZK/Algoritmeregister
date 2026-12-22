"""Domain rules for AR static content (brok 4.4).

Unlike Algoritmekader, where a page's own frontmatter says everything about
it, an AR static-content field's meaning lives entirely in how
``frontend/app/`` consumes it via ``useTextLoader()``'s ``p('Group.field')``.
Whether a field's ``body`` is safe to treat as rich HTML (``v-html``) or must
stay plain text is therefore a property of *where it's rendered*, not
something derivable from the field itself.

See the internal design notes, "Scoping 4.4" for the full writeup.
"""

# (group_key, field_key) pairs whose body is rendered as raw HTML somewhere
# in frontend/app/ (v-html, or a prop that is itself rendered via v-html one
# level down, e.g. FrontpageInfoBlock's `html` prop, FaqAccordionRow's
# `answer`). Every field key NOT in this set is treated as plain text
# (server strips all HTML on save) -- the safe default: an unclassified
# field can never come back from a save wrapped in stray markup, at worst it
# loses formatting it should have had.
#
# Built by exhaustively grepping every `p(` call site in frontend/app/ and
# tracing each one to its final rendering context (see the audit referenced
# in the plan doc). NOT a guess -- every entry below has a confirmed
# `v-html`/`:html` (or equivalent) call site. Two real gotchas this
# uncovered, both reflected below:
#   - "Sjablonen-overzicht"/"content" is the ONE group whose "content" field
#     is plain text (`{{ }}`), unlike every other group's "content" field --
#     proof this table must be keyed on (group_key, field_key), never on
#     field_key alone.
#   - "Footer: Vragen" is rich for `answer1..19` but PLAIN for
#     `question1..19`/`group1..6`, despite sharing one group -- the FAQ
#     question/group labels are never HTML-rendered, only the answers are.
RICH_TEXT_FIELDS: set[tuple[str, str]] = {
    ("Footer: API", "content"),
    ("Footer: Archief", "content"),
    ("Footer: Contact", "content"),
    ("Footer: Cookies", "content"),
    ("Footer: Copyright", "content"),
    ("Footer: Kwetsbaarheid melden", "content"),
    ("Footer: Over", "content"),
    ("Footer: Over algoritmes", "content"),
    ("Footer: Over algoritmes", "content2"),
    ("Footer: Privacyverklaring", "content"),
    ("Footer: Registreer je algoritme", "content"),
    ("Footer: Release-notes", "content"),
    ("Footer: Sitemap", "content"),
    ("Footer: Soevereiniteit", "content"),
    ("Footer: Toegankelijkheid", "content"),
    ("Organisatie niet aangesloten", "content"),
    ("Organisatie niet gepubliceerd", "content"),
    ("language-disclaimer", "content"),
    ("Home", "about"),
    ("Home", "aboutRegister"),
    ("Home", "toDo"),
    ("Home", "highlightTextBottom"),
    ("Home", "documents"),
    *[("Footer: Vragen", f"answer{n}") for n in range(1, 20)],
    # NOTE: "Footer: Meedoen" and "Footer: Zelf aan de slag" carry a
    # "content" field in the migrated data (static_content_pub_prd.json) but
    # have NO p() call site anywhere in frontend/app/ today -- unused by the
    # live site. Left classified as plain (the safe default) rather than
    # guessed at; reclassify here the day something actually renders them.
}


def is_rich_field(group_key: str, field_key: str) -> bool:
    return (group_key, field_key) in RICH_TEXT_FIELDS


# Empirically derived from every <a>/<img> tag across the real production
# export (frontend-cms/static_content_pub_prd.json, 432 rows) -- the exact
# set of tags/attributes actually in use today, not a generic allowlist.
AR_CONTENT_ALLOWED_TAGS = [
    "p",
    "br",
    "div",
    "ul",
    "ol",
    "li",
    "h1",
    "h2",
    "h3",
    "strong",
    "em",
    "b",
    "a",
    "img",
]
AR_CONTENT_SAFE_ATTRS = ["href", "target", "rel", "src", "alt", "title", "class"]
