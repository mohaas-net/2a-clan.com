#!/usr/bin/env python3
"""
Static site generator for the 2a-clan website.

The original site was a small PHP application.  This script takes the rendered
HTML fragments captured from the public pages, cleans up the 2004-era markup and
rebuilds them as a self-contained static site in ../docs, ready for GitHub Pages.

No third-party Python packages are required.
"""

from __future__ import annotations

import datetime
import html
import json
import math
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = ROOT.parent
DOCS = SITE / "docs"
CONTENT = ROOT / "content"
DATA = ROOT / "data"

# ---------------------------------------------------------------------------
# Tiny DOM
# ---------------------------------------------------------------------------

VOID = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent", "text")

    def __init__(self, tag=None, attrs=None, text=None):
        self.tag = tag
        self.attrs = dict(attrs or {})
        self.children = []
        self.parent = None
        self.text = text

    # -- tree helpers -------------------------------------------------------
    def append(self, node):
        node.parent = self
        self.children.append(node)
        return node

    def insert(self, index, node):
        node.parent = self
        self.children.insert(index, node)
        return node

    def remove(self):
        if self.parent is not None:
            self.parent.children.remove(self)
            self.parent = None

    def replace_with(self, *nodes):
        if self.parent is None:
            return
        idx = self.parent.children.index(self)
        self.parent.children[idx:idx + 1] = list(nodes)
        for node in nodes:
            node.parent = self.parent
        self.parent = None

    def unwrap(self):
        if self.parent is None:
            return
        idx = self.parent.children.index(self)
        for child in list(self.children):
            child.parent = self.parent
        self.parent.children[idx:idx + 1] = self.children
        self.children = []
        self.parent = None

    def clone_shallow(self):
        return Node(self.tag, self.attrs)

    # -- output -------------------------------------------------------------
    def inner_html(self):
        return "".join(child.to_html() for child in self.children)

    def to_html(self):
        if self.tag is None:
            return html.escape(self.text or "", quote=False)
        attrs = []
        for key, value in self.attrs.items():
            if value is None:
                attrs.append(f" {key}")
            else:
                attrs.append(f' {key}="{html.escape(str(value), quote=True)}"')
        opening = f"<{self.tag}{''.join(attrs)}>"
        if self.tag in VOID:
            return opening
        return opening + self.inner_html() + f"</{self.tag}>"


class Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#document")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = self.stack[-1].append(Node(tag, attrs))
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].append(Node(tag, attrs))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return
        # stray close tag: ignore

    def handle_data(self, data):
        if data:
            self.stack[-1].append(Node(text=data))

    def handle_comment(self, data):
        pass


def parse(fragment: str) -> Node:
    parser = Parser()
    parser.feed(fragment)
    parser.close()
    return parser.root


def text_of(node: Node) -> str:
    if node.tag is None:
        return node.text or ""
    return "".join(text_of(child) for child in node.children)


def norm(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "")).strip()


def walk(node: Node):
    for child in list(node.children):
        yield child
        yield from walk(child)


def find_all(node: Node, tag=None, cls=None, id=None):
    out = []
    for child in walk(node):
        if child.tag is None:
            continue
        if tag is not None and child.tag != tag:
            continue
        if cls is not None:
            classes = (child.attrs.get("class") or "").split()
            if cls not in classes:
                continue
        if id is not None and child.attrs.get("id") != id:
            continue
        out.append(child)
    return out


def find_first(node: Node, tag=None, cls=None, id=None):
    for child in walk(node):
        if child.tag is None:
            continue
        if tag is not None and child.tag != tag:
            continue
        if cls is not None:
            classes = (child.attrs.get("class") or "").split()
            if cls not in classes:
                continue
        if id is not None and child.attrs.get("id") != id:
            continue
        return child
    return None


def is_blank(node: Node) -> bool:
    if node.tag is None:
        return not (node.text or "").strip()
    if node.tag in {"img", "br", "hr"}:
        return False
    return not text_of(node).strip() and not find_all(node, "img")


def text_node(value: str) -> Node:
    return Node(text=value)


def el(tag, *children, **attrs):
    node = Node(tag, {k.replace("_", "-"): v for k, v in attrs.items()})
    for child in children:
        if isinstance(child, str):
            child = text_node(child)
        node.append(child)
    return node


# ---------------------------------------------------------------------------
# Page metadata and navigation
# ---------------------------------------------------------------------------

PAGE = {
    # key: (title, section, subtitle, description)
    "home": (
        "Home", "2a-clan",
        "One of the best-known clans in Medal of Honor: Allied Assault.",
        "The official home of 2a-clan, a Medal of Honor: Allied Assault clan "
        "founded in 2004. Spearhead, Breakthrough, and the clan's history, "
        "roster and game servers.",
    ),
    "news": (
        "News", "News",
        "Anniversary events, game nights and news from the clan.",
        "News and anniversary announcements from the 2a-clan community.",
    ),
    "clan": (
        "Clan Details", "The clan",
        "Who we are, where we came from and what ={2A?}= means.",
        "About 2a-clan: a Medal of Honor: Allied Assault clan founded in 2004 "
        "by a Swiss school class.",
    ),
    "history": (
        "History", "The clan",
        "Two decades of Spearhead, Breakthrough, Countdown and friendship.",
        "The history of 2a-clan, from a school LAN in "
        "Switzerland in 2003 to the European community it became.",
    ),
    "polls": (
        "Polls", "The clan",
        "The clan's public votes on servers, maps, events and everyday questions.",
        "The public polls of 2a-clan from 2007 to 2018: the questions, the "
        "options and the vote counts. Votes about individual members are not "
        "published.",
    ),
    "strategy": (
        "Strategy", "The clan",
        "How the clan is organised and how decisions are made.",
        "How 2a-clan organises itself: equal votes for every member, "
        "recruiting and the founder's veto.",
    ),
    "join_2a-clan": (
        "Join 2a-clan", "Join 2a-clan",
        "Play with us on the server and meet us on Telegram or Discord.",
        "How to join 2a-clan: play on our server, meet us on Telegram or "
        "Discord, get a tryout and pass the final vote.",
    ),
    "clan_rules": (
        "Clan Rules", "Rules",
        "The short, current rules for 2a-clan.",
        "The current 2a-clan rules: respect, fair play, membership, tryouts and communication.",
    ),
    "roster": (
        "Roster", "Members",
        "The member lists and the vote-based recruiting system.",
        "The 2a-clan roster: official members and tryout history.",
    ),
    "members": (
        "Official Members", "Members",
        "The people behind the tags.",
        "The official 2a-clan member roster.",
    ),
    "tryouts": (
        "Tryouts", "Members",
        "All recorded 2a-clan tryouts since 2010.",
        "The 2a-clan tryout list: active, promoted and former tryouts since 2010.",
    ),
    "community": (
        "Community", "Community",
        "Discord, Telegram and the wider 2a-clan community.",
        "The 2a-clan community on Discord, Telegram and Facebook.",
    ),
    "logos": (
        "Logos", "Community",
        "The ={2A?}= badge and the clan's visual identity.",
        "The 2a-clan badge and logo.",
    ),
    "screenshots": (
        "Screenshots", "Community",
        "In-game screenshots from the clan's own collection, 2008–2017.",
        "Hundreds of Medal of Honor: Allied Assault screenshots gathered from "
        "the 2a-clan community archive, 2008 to 2017.",
    ),
    "rules": (
        "Rules", "Rules",
        "The current rules and where to find the old ones.",
        "2a-clan rules overview: current clan rules and archived original rules.",
    ),
    "paypal": (
        "Donate via PayPal", "Donate",
        "PayPal donations are still welcome.",
        "Support 2a-clan with a PayPal or credit card donation to "
        "paypal@2a-clan.com.",
    ),
    "imprint": (
        "Imprint", "Legal",
        "Contact, disclaimer and copyright information.",
        "Imprint and legal information for the 2a-clan website.",
    ),
}

NAV = [
    ("Home", "index.html", None),
    ("News", "news.html", None),
    ("Clan", "clan.html", [
        ("Clan Details", "clan.html"),
        ("History", "history.html"),
        ("Polls", "polls.html"),
        ("Strategy", "strategy.html"),
        ("Join 2a-clan", "join_2a-clan.html"),
    ]),
    ("Members", "roster.html", [
        ("Roster", "roster.html"),
        ("Official Members", "members.html"),
        ("Tryouts", "tryouts.html"),
    ]),
    ("Community", "community.html", [
        ("Community", "community.html"),
        ("Logos", "logos.html"),
        ("Screenshots", "screenshots.html"),
    ]),
    ("Rules", "rules.html", [
        ("Rules Overview", "rules.html"),
        ("Clan Rules", "clan_rules.html"),
    ]),
    ("Donate", "paypal.html", None),
]

FILE_FOR = {key: ("index.html" if key == "home" else f"{key}.html") for key in PAGE}
FILE_FOR["news"] = "news.html"
FILE_FOR["diary"] = "diary.html"  # Redirect stub only; not in PAGE/NAV.

# ---------------------------------------------------------------------------
# Link and asset rewriting
# ---------------------------------------------------------------------------

ASSET_IMAGES = {
    "multimedia/design/statistics.jpg": "assets/img/statistics.jpg",
    "multimedia/design/players.jpg": "assets/img/players.jpg",
    "multimedia/design/background.jpg": "assets/img/background.jpg",
    "multimedia/design/rightarrow.gif": "assets/img/rightarrow.gif",
    "multimedia/design/forum.gif": "assets/img/forum.gif",
    "multimedia/flags/EU.gif": "assets/img/flag-eu.gif",
    "multimedia/logos/cobi8.jpg": "assets/img/logo.jpg",
    "multimedia/partners/wservices.png": "assets/img/partner-wservices.png",
}

SMILIES = {
    "nav_bye.gif": "smile-nav_bye.gif",
    "nav_spinsmile.gif": "smile-nav_spinsmile.gif",
    "vb_smile.gif": "smile-vb_smile.gif",
}


def local_page(key: str, anchor: str = "") -> str:
    target = FILE_FOR.get(key, "index.html")
    return target + (f"#{anchor}" if anchor else "")


def rewrite_href(href: str, current: str) -> tuple[str, bool]:
    """Return (url, is_external)."""
    raw = (href or "").strip()
    if not raw:
        return "#", False

    low = raw.lower()
    if low.startswith(("mailto:", "tel:", "ftp:")):
        return raw, False
    if raw.startswith("#"):
        return raw, False

    # Old query-string routes.
    m = re.match(r"^(?:https?://(?:www\.)?2a-clan\.com)?/?index\.php\?page=([a-zA-Z0-9_\-]+)(?:&.*)?$", raw)
    if not m:
        m = re.match(r"^(?:https?://(?:www\.)?2a-clan\.com)?/?\?page=([a-zA-Z0-9_\-]+)(?:&.*)?$", raw)
    if m:
        key = m.group(1)
        if key == "serverstatus" or key.startswith("serverstatus_") or key == "servertool":
            return "https://www.2a-server.com", True
        if key == "recruiting":
            return local_page("join_2a-clan"), False
        if key == "donate":
            return local_page("paypal"), False
        if key in FILE_FOR:
            if key == "diary":
                return "history.html#clan-diary", False
            return local_page(key), False
        return "index.html", False

    if re.match(r"^https?://(?:www\.)?2a-clan\.com/Gallery/?$", raw, re.I):
        return "screenshots.html", False
    if re.match(r"^https?://(?:www\.)?2a-clan\.com/?$", raw, re.I):
        return "index.html", False

    # Forum links are kept on the original phpBB installation.
    if raw.startswith("forum/"):
        return "https://forum.2a-clan.com/" + raw[len("forum/"):], True
    if low.startswith("http://forum.2a-clan.com") or low.startswith("https://forum.2a-clan.com"):
        return "https://" + raw.split("://", 1)[1], True

    # Old image paths inside content.
    if raw in ASSET_IMAGES:
        return ASSET_IMAGES[raw], False
    if raw.startswith("multimedia/"):
        return "assets/img/" + raw[len("multimedia/"):], False
    if raw.startswith("forum/images/smilies/"):
        name = raw.rsplit("/", 1)[-1]
        return "assets/img/smilies/" + SMILIES.get(name, name), False
    if raw.startswith("forum/images/"):
        return "assets/img/" + raw[len("forum/images/"):], False

    # A handful of links are worth upgrading to https.
    if low.startswith("http://www.paypal.com"):
        return "https://" + raw.split("://", 1)[1], True
    if low.startswith("http://www.fb.me"):
        return "https://" + raw.split("://", 1)[1], True
    if low.startswith("http://www.youtube.com"):
        return "https://" + raw.split("://", 1)[1], True
    if low.startswith("http://www.teamspeak.com"):
        return "https://" + raw.split("://", 1)[1], True
    if low.startswith("http://www.microsoft.com"):
        return "https://" + raw.split("://", 1)[1], True

    if low.startswith("http://") or low.startswith("https://"):
        return raw, True

    # Other relative links are left alone but treated as local.
    return raw, False


def rewrite_image_src(src: str) -> str:
    raw = (src or "").strip()
    if raw in ASSET_IMAGES:
        return ASSET_IMAGES[raw]
    if raw.startswith("multimedia/"):
        return "assets/img/" + raw[len("multimedia/"):]
    if raw.startswith("forum/images/smilies/"):
        name = raw.rsplit("/", 1)[-1]
        return "assets/img/smilies/" + SMILIES.get(name, name)
    if raw.startswith("forum/images/"):
        return "assets/img/" + raw[len("forum/images/"):]
    return raw


# ---------------------------------------------------------------------------
# Content cleaning
# ---------------------------------------------------------------------------

SKIP_TAGS = {"script", "style", "iframe", "form", "input", "button", "select", "textarea", "noscript"}

COLOR_CLASSES = {
    "#ff0000": "status-red",
    "#f00": "status-red",
    "red": "status-red",
    "#00ff00": "status-green",
    "#0f0": "status-green",
    "green": "status-green",
    "#0000ff": "status-blue",
    "#00f": "status-blue",
    "blue": "status-blue",
    "#344c74": "text-navy",
    "#ffffff": "text-light",
    "#fff": "text-light",
}


def clean_style(node: Node):
    style = (node.attrs.get("style") or "").lower().replace(" ", "")
    classes = (node.attrs.get("class") or "").split()
    if "font-size:150%" in style:
        classes.append("lead")
    if "text-decoration:underline" in style:
        classes.append("date-label")
    for color, cls in COLOR_CLASSES.items():
        if f"color:{color}" in style:
            classes.append(cls)
    if "font-weight:bold" in style:
        classes.append("bold")
    if classes:
        node.attrs["class"] = " ".join(dict.fromkeys(classes))
    node.attrs.pop("style", None)
    node.attrs.pop("align", None)
    if node.tag == "font":
        node.tag = "span"


def strip_presentation(node: Node):
    for attr in ("background", "bgcolor", "border", "cellpadding", "cellspacing",
                 "valign", "width", "height", "hspace", "vspace", "face", "size"):
        node.attrs.pop(attr, None)
    if "color" in node.attrs:
        node.attrs.pop("color", None)
    node.attrs.pop("style", None)


def page_title_matches(value: str, title: str) -> bool:
    a = re.sub(r"[^a-z0-9]+", "", norm(value).lower())
    b = re.sub(r"[^a-z0-9]+", "", norm(title).lower())
    if not a or not b:
        return False
    return a == b or a in {b, b + "s", b + "page"} or (len(a) > 6 and a in b)


def remove_toc_block(strong: Node):
    """Remove a legacy "Contents" heading and the list that follows it."""
    parent = strong.parent
    if parent is None:
        return
    idx = parent.children.index(strong)
    doomed = [strong]
    i = idx + 1
    # consume whitespace / <br> / empty text, then the first list
    while i < len(parent.children):
        node = parent.children[i]
        if node.tag == "br" or (node.tag is None and not (node.text or "").strip()):
            doomed.append(node)
            i += 1
            continue
        if node.tag in {"ul", "ol"}:
            doomed.append(node)
            i += 1
        break
    for node in doomed:
        node.remove()


def slugify(value: str) -> str:
    value = norm(value).lower()
    value = value.replace("&", " and ")
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "section"


def linkify(root: Node):
    """Turn bare URLs and e-mail addresses in text nodes into links."""
    url_re = re.compile(r"(?<![\w\"'=])(https?://[^\s<>\"']+|www\.[^\s<>\"']+)", re.I)
    mail_re = re.compile(r"\b([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})\b")

    def replace_text(node: Node):
        if node.tag is not None:
            if node.tag in {"a", "code", "pre"}:
                return
            for child in list(node.children):
                replace_text(child)
            return

        value = node.text or ""
        if not value.strip():
            return
        # split into URL / email / plain pieces
        pieces = []
        pos = 0
        for match in url_re.finditer(value):
            if match.start() > pos:
                pieces.append(("text", value[pos:match.start()]))
            url = match.group(0)
            trailing = ""
            while url and url[-1] in ".,;:!?)]'\"":
                trailing = url[-1] + trailing
                url = url[:-1]
            href = url if url.lower().startswith("http") else "https://" + url
            pieces.append(("url", href, url))
            pieces.append(("text", trailing))
            pos = match.end()
        if pos < len(value):
            pieces.append(("text", value[pos:]))

        # e-mails in the remaining text pieces
        final = []
        for piece in pieces:
            if piece[0] != "text":
                final.append(piece)
                continue
            chunk = piece[1]
            p = 0
            for match in mail_re.finditer(chunk):
                if match.start() > p:
                    final.append(("text", chunk[p:match.start()]))
                final.append(("mail", match.group(1)))
                p = match.end()
            if p < len(chunk):
                final.append(("text", chunk[p:]))

        if not any(piece[0] != "text" for piece in final):
            return

        nodes = []
        for piece in final:
            if piece[0] == "text":
                nodes.append(text_node(piece[1]))
            elif piece[0] == "mail":
                nodes.append(el("a", piece[1], href="mailto:" + piece[1]))
            else:
                a = el("a", piece[2], href=piece[1])
                a.attrs["target"] = "_blank"
                a.attrs["rel"] = "noopener noreferrer"
                nodes.append(a)
        node.replace_with(*nodes)

    for child in list(root.children):
        replace_text(child)


FORUM_REPLACEMENTS = [
    ("You needed to be registered to the old forum (which is now offline).",
     "You needed to be reachable via Discord or Telegram."),
    ("Bans must be reasoned on viewtopic.php?t=211.",
     "Bans must be reasoned with the clan leadership."),
    ("Bans must be reasoned on ", "Bans must be reasoned with "),
    ("viewtopic.php?t=211", "the clan leadership"),
    ("you needed to make a post on the old forum with the request",
     "you needed to request the change from the clan leadership"),
    ("Bans must be reasoned on the old forum (thread t=211).",
     "Bans must be reasoned with the clan leadership."),
    ("Bans must be reasoned on viewtopic.php?t=211.",
     "Bans must be reasoned with the clan leadership."),
    ("Bans must be reasoned on ", "Bans must be reasoned with "),
    ("viewtopic.php?t=211", "the clan leadership"),
    ("services like homepages, domains, forums, e-mail system",
     "services like homepages, domains, e-mail system"),
    ("Forum administration", "Community administration"),
    ("There is a dedicated forum section in the member area for all votes.",
     "There was a dedicated members-only area for all votes."),
    ("private section of the forum", "private member area"),
    ("write an application in the related forum category",
     "write an application in the related member area"),
    ("read more in the News forum", "read more in the news section"),
    ("Today was an interesting day in the forum.",
     "Today was an interesting day in the community."),
    ("managing the servers and forum.", "managing the servers."),
    ("download the game on our internal forum when you have joined our clan",
     "get the game from the clan when you have joined"),
    ("register to our forum", "get in touch with the clan"),
    ("Fill in your fields in the forum about birthdate, hobbies, occupation etc.",
     "Share your birthdate, hobbies, occupation etc. with the clan."),
    ("Click here to start a thread", "Contact the clan via Discord or Telegram"),
    ("Support via Windows Live Messenger, ICQ, XFire, forum and e-mail",
     "Support via Windows Live Messenger, ICQ, XFire and e-mail"),
    ("SMS, Phone calls, E-mail, Forum, Windows Live Messenger",
     "SMS, Phone calls, E-mail, Windows Live Messenger"),
    ("The panel only works if you are logged in the forum. Please note you need to be 2a-clan member or 2a-server customer to profit of this service!",
     "The panel was only available to logged-in 2a-clan members and 2a-server customers."),
    ("While our website, forum and server are not very active anymore",
     "While our website and server are not very active anymore"),
    ("posts of other users (e.g. in the old forum)", "posts of other users"),
    ("LINK", ""),
]


def scrub_forum_text(value: str) -> str:
    for old, new in FORUM_REPLACEMENTS:
        value = value.replace(old, new)
    return value


FORUM_HTML_REPLACEMENTS = [
    ("You needed to be registered to the old forum (which is now offline).",
     "You needed to be reachable via Discord or Telegram."),
    ("Bans must be reasoned on viewtopic.php?t=211.",
     "Bans must be reasoned with the clan leadership."),
    ("Bans must be reasoned on ", "Bans must be reasoned with "),
    ("viewtopic.php?t=211", "the clan leadership"),
    ("write an application in the related forum category",
     "write an application in the related member area"),
    ("you can download the game on our ", "you can get "),
    ("internal forum when you have joined our clan",
     "the game from the clan when you have joined"),
    ("LINK", ""),
    ("The forum is no longer online; only the public names and flags are reproduced here.",
     "Only the public names and flags are reproduced here."),
    ("Support via Windows Live Messenger, ICQ, XFire, forum and e-mail",
     "Support via Windows Live Messenger, ICQ, XFire and e-mail"),
    ("The control panel and the forum login it depended on are no longer online.",
     "The control panel is no longer online."),
    ("posts of other users (e.g. in the old forum)", "posts of other users"),
    ("LINK", ""),
    ("The forum is no longer online; ", ""),
]


def scrub_forum_html(value: str) -> str:
    for old, new in FORUM_HTML_REPLACEMENTS:
        value = value.replace(old, new)
    return value


def scrub_download_html(value: str) -> str:
    value = value.replace(
        'Gaming is not for free. Maybe you can download a game from the internet or play a game as Spearhead Demo. But there is a place where the players come together, called "gameserver".',
        'Gaming is not for free. Playing a game may cost nothing, but there is a place where the players come together, called a "gameserver".',
    )
    value = value.replace(
        "These days, we are adding back some information to our homepage (download section for example).",
        "These days, we are adding back some information to our homepage.",
    )
    value = re.sub(
        r"\s*Use the MoHAAS\.NET Tool \(you can download it here: <a [^>]*>.*?</a>\)",
        "",
        value,
    )
    value = re.sub(
        r"\s*Use Windows Live Messenger and Teamspeak \(you can download it\s*<br\s*/?>\s*here: <a [^>]*>.*?</a>\)",
        "",
        value,
    )
    value = re.sub(
        r"\s*\(you can get\s*<br\s*/?>\s*the game from the clan when you have joined\)",
        "",
        value,
    )
    value = re.sub(r"Break-\s*<br\s*/?>\s*through", "Breakthrough", value)
    return value


def clean_fragment(key: str, title: str, fragment: str, heading_base: int = 2,
                   heading_from_strong: bool = True, date_labels: bool = False) -> Node:
    """Parse an old content fragment and return a clean block-level DOM."""
    doc = parse(fragment)

    # The captured fragments wrap the real content in <td class="main">.
    main = find_first(doc, "td", cls="main")
    source = main if main is not None else doc
    wrapper = Node("div")
    for child in list(source.children):
        wrapper.append(child)

    # Drop scripts, forms and other dynamic elements.
    for node in list(walk(wrapper)):
        if node.tag in SKIP_TAGS:
            node.remove()

    # Remove the leading page heading; the new shell renders it in the hero.
    def titleish(node: Node) -> bool:
        if node.tag in {"h1", "h2"}:
            return True
        if node.tag == "div" and node.attrs.get("align") == "center":
            return True
        if node.tag == "span":
            style = (node.attrs.get("style") or "").lower()
            classes = (node.attrs.get("class") or "").split()
            return "lead" in classes or "font-size:150%" in style
        return False

    first_text = None
    for node in walk(wrapper):
        if node.tag is None and norm(node.text):
            first_text = node
            break
    if first_text is not None:
        ancestors = []
        cur = first_text.parent
        while cur is not None and cur is not wrapper:
            if titleish(cur):
                ancestors.append(cur)
            cur = cur.parent
        if ancestors:
            # Remove the outermost title-like element (the one closest to the root).
            target = ancestors[-1]
            parent = target.parent
            target.remove()
            while parent is not None and parent is not wrapper and parent.tag in {"p", "div", "span"} and is_blank(parent):
                grand = parent.parent
                parent.remove()
                parent = grand

    # Remove legacy "Contents" blocks.  A fresh table of contents is generated
    # later for long pages.
    for node in list(walk(wrapper)):
        if node.tag in {"strong", "b"} and norm(text_of(node)).lower() == "contents":
            remove_toc_block(node)

    # Remove "Comment this page" links and their now-empty paragraph.
    for node in list(walk(wrapper)):
        if node.tag == "a" and norm(text_of(node)).lower().startswith("comment this page"):
            parent = node.parent
            node.remove()
            if parent is not None and is_blank(parent) and parent.tag in {"p", "div"}:
                parent.remove()

    # Convert legacy headings.
    for node in list(walk(wrapper)):
        if node.tag in {"strong", "b"}:
            classes = (node.attrs.get("class") or "").split()
            value = norm(text_of(node))
            if not value:
                continue
            in_table = False
            p = node.parent
            while p is not None:
                if p.tag == "table":
                    in_table = True
                    break
                p = p.parent
            if in_table:
                continue
            if value.startswith("={"):
                p = el("p", el("code", value))
                p.attrs["class"] = "rank-example"
                node.replace_with(p)
                continue
            if heading_from_strong and "text-strong" in classes:
                level = "h" + str(heading_base)
                node.tag = level
                node.attrs = {}
                node.children = [text_node(value)]
                node.attrs["id"] = slugify(value)
                continue
            if "text-strong" in classes:
                node.tag = "strong"
                node.attrs = {}
        elif node.tag in {"em", "i"}:
            classes = (node.attrs.get("class") or "").split()
            value = norm(text_of(node))
            if "text-italics" in classes and value:
                node.tag = "h" + str(heading_base + 1)
                node.attrs = {"id": slugify(value)}
                node.children = [text_node(value)]

    # Convert legacy sized/underlined spans into real headings.
    for node in list(walk(wrapper)):
        if node.tag != "span":
            continue
        style = (node.attrs.get("style") or "").lower().replace(" ", "")
        value = norm(text_of(node))
        if not value:
            continue
        if "font-size:125%" in style or "font-size:150%" in style:
            node.tag = "h2"
            node.attrs = {"id": slugify(value)}
            node.children = [text_node(value)]
        elif "text-decoration:underline" in style:
            node.tag = "h3"
            node.attrs = {
                "class": "date-label" if date_labels else "subhead",
                "id": slugify(value),
            }
            node.children = [text_node(value)]

    # Normalize presentational attributes and legacy tags.
    for node in list(walk(wrapper)):
        if node.tag is None:
            continue
        if node.tag in {"center"}:
            node.tag = "div"
            node.attrs["class"] = "center"
        strip_presentation(node)
        classes = (node.attrs.get("class") or "").split()
        if "lead" in classes and node.tag == "span":
            node.tag = "h" + str(heading_base)
            node.attrs["id"] = slugify(text_of(node))
        if node.tag == "font":
            node.tag = "span"
        clean_style(node)

    # Tidy tables and images.
    for table in find_all(wrapper, "table"):
        table.attrs = {"class": "data-table"}
        wrapper_div = el("div")
        wrapper_div.attrs["class"] = "table-wrap"
        table.replace_with(wrapper_div)
        wrapper_div.append(table)

    for img in find_all(wrapper, "img"):
        src = img.attrs.get("src", "")
        if "download/file.php" in src:
            # Forum attachments were login-only and are not recoverable here.
            img.remove()
            continue
        img.attrs["src"] = rewrite_image_src(src)
        img.attrs.setdefault("loading", "lazy")
        img.attrs.setdefault("alt", "")
        img.attrs.pop("border", None)

    # Rewrite links.
    for a in list(find_all(wrapper, "a")):
        href = a.attrs.get("href", "")
        if href.startswith("forum/") or "forum.2a-clan.com" in href:
            # The forum no longer exists; keep the text, drop the dead link.
            a.unwrap()
            continue
        if "bank_transfer" in href or "editdata" in href:
            # Those pages were removed; keep any historical text, drop the link.
            a.unwrap()
            continue
        url, external = rewrite_href(href, key)
        a.attrs["href"] = url
        a.attrs.pop("class", None)
        if external:
            a.attrs["target"] = "_blank"
            a.attrs["rel"] = "noopener noreferrer"
        if href.startswith("#") and not url.startswith("#"):
            a.attrs.pop("target", None)
        if norm(text_of(a)).upper() == "LINK":
            a.children = [text_node("Edit your profile")]
        if "websc" in href and "send-money" in norm(text_of(a)):
            a.attrs["href"] = "https://www.paypal.com/us/cgi-bin/webscr?cmd=_send-money"
            a.children = [text_node("https://www.paypal.com/us/cgi-bin/webscr?cmd=_send-money")]
        if norm(text_of(a)).lower() == "clan logos":
            a.attrs["href"] = "logos.html"

    if key == "paypal":
        for a in find_all(wrapper, "a"):
            if "webscr" in a.attrs.get("href", ""):
                a.children = [text_node("Donate with PayPal")]

    # Remove leftover forum URLs from text nodes.
    for node in walk(wrapper):
        if node.tag is None and node.text:
            node.text = re.sub(
                r"https?://(?:www\.)?forum\.2a-clan\.com\S*",
                "(which is now offline)",
                node.text,
            )

    # Drop empty paragraphs / divs / spans.
    for node in reversed(list(walk(wrapper))):
        if node.tag in {"p", "div", "span"} and is_blank(node):
            node.remove()

    # Linkify bare URLs and e-mails.
    linkify(wrapper)

    # Normalise common text artefacts.
    for node in walk(wrapper):
        if node.tag is None:
            value = node.text or ""
            value = value.replace("info at 2a-clan dot com", "info@2a-clan.com")
            value = value.replace("paypal at 2a-clan dot com", "paypal@2a-clan.com")
            value = value.replace("contact at 2a-clan dot com", "contact@2a-clan.com")
            value = value.replace("2a-clan dot com", "2a-clan.com")
            value = value.replace("Ens, Netherlands: November 23, 2006", "November 23, 2006")
            value = value.replace(
                "You need to be registered to our forum ",
                "You needed to be registered to the old forum ",
            )
            value = value.replace(
                "you need to make a post on the forum with the request",
                "you needed to make a post on the old forum with the request",
            )
            value = scrub_forum_text(value)
            node.text = value

    # Re-linkify any addresses introduced by the replacements above.
    linkify(wrapper)

    return wrapper


# ---------------------------------------------------------------------------
# Page-specific builders
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Small HTML builders
# ---------------------------------------------------------------------------

BLOCK_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "table",
              "div", "blockquote", "pre", "figure"}


def paragraphize(container: Node) -> Node:
    """Turn a legacy inline blob with <br><br> separators into paragraphs."""
    out = Node("div")
    current = None

    def ensure_p():
        nonlocal current
        if current is None:
            current = Node("p")
            out.append(current)
        return current

    i = 0
    children = list(container.children)
    while i < len(children):
        child = children[i]
        if child.tag == "br":
            count = 0
            j = i
            while j < len(children):
                candidate = children[j]
                if candidate.tag == "br":
                    count += 1
                    j += 1
                elif candidate.tag is None and not (candidate.text or "").strip():
                    # Whitespace between two <br> tags is just formatting.
                    j += 1
                else:
                    break
            i = j
            if count >= 2:
                current = None
            else:
                ensure_p().append(Node("br"))
            continue
        if child.tag in BLOCK_TAGS:
            current = None
            out.append(child)
            i += 1
            continue
        ensure_p().append(child)
        i += 1

    for p in list(out.children):
        if p.tag != "p":
            continue
        while p.children:
            first = p.children[0]
            if first.tag == "br" or (first.tag is None and not (first.text or "").strip()):
                p.children.pop(0)
            else:
                break
        while p.children:
            last = p.children[-1]
            if last.tag == "br" or (last.tag is None and not (last.text or "").strip()):
                p.children.pop()
            else:
                break
        if is_blank(p) or norm(text_of(p)) in {".", "..", "..."}:
            p.remove()
    return out


def content_file(key: str) -> str:
    path = CONTENT / f"{key}.html"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def data_file(key: str) -> dict:
    path = DATA / f"{key}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"]


def fmt_iso_date(value: str | None) -> str:
    """Render an ISO date the way the historical page wrote its dates."""
    if not value:
        return "&mdash;"
    try:
        dt = datetime.date.fromisoformat(value)
    except ValueError:
        pass
    else:
        return f"{dt.day:02d} {_MONTHS[dt.month - 1]} {dt.year}"
    # Month precision ("2006-04") and year precision ("2005") for events the
    # archive documents without an exact day.
    m = re.fullmatch(r"(\d{4})-(\d{2})", value)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{_MONTHS[int(m.group(2)) - 1]} {m.group(1)}"
    m = re.fullmatch(r"(\d{4})", value)
    if m:
        return m.group(1)
    return html.escape(value)


def parse_loose_date(text: str | None) -> datetime.date | None:
    """Best-effort parse of the date formats used by the historical list
    ("05 March 2012", "21 Dec 2012", "01July 2015", "20 sep 2012", ...)."""
    if not text:
        return None
    cleaned = re.sub(r"\s+", " ", text).strip().strip(".")
    try:
        return datetime.date.fromisoformat(cleaned)
    except ValueError:
        pass
    month_map = {m[:3].lower(): i for i, m in enumerate(_MONTHS, 1)}
    # day month year ("05 March 2012", "01July 2015", "3 August 2014")
    m = re.search(r"(\d{1,2})\s*([A-Za-z]+)\.?\s+(\d{4})", cleaned)
    if m:
        month = month_map.get(m.group(2)[:3].lower())
        if month:
            return datetime.date(int(m.group(3)), month, int(m.group(1)))
    # month day year ("March 05 2012")
    m = re.search(r"([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})", cleaned)
    if m:
        month = month_map.get(m.group(1)[:3].lower())
        if month:
            return datetime.date(int(m.group(3)), month, int(m.group(2)))
    return None


def dedupe_heading_ids(wrapper: Node):
    seen = {}
    for node in find_all(wrapper, "h2") + find_all(wrapper, "h3"):
        value = norm(text_of(node))
        if not value:
            continue
        base = node.attrs.get("id") or slugify(value)
        count = seen.get(base, 0)
        seen[base] = count + 1
        node.attrs["id"] = base if count == 0 else f"{base}-{count + 1}"


def build_toc(wrapper: Node, min_headings: int = 3) -> str:
    headings = [n for n in walk(wrapper) if n.tag == "h2" and norm(text_of(n))]
    if len(headings) < min_headings:
        return ""
    items = []
    seen = {}
    section = ""
    for node in headings:
        value = norm(text_of(node))
        if value.upper() == "RCON":
            section = "RCON"
        label = value
        if value in seen and section and not value.upper().startswith(section):
            label = f"{section}: {value}"
        seen[value] = True
        items.append(
            f'<li><a href="#{node.attrs.get("id", slugify(value))}">'
            f'{html.escape(label)}</a></li>'
        )
    return (
        '<nav class="toc" aria-label="On this page">'
        '<p class="toc-title">On this page</p><ul>'
        + "".join(items)
        + "</ul></nav>"
    )


def clean_news_cell(cell: Node) -> Node:
    """Clean the phpBB-ish HTML inside a news item."""
    for tag in ("r", "t", "s", "e"):
        for node in list(find_all(cell, tag)):
            node.unwrap()

    for node in list(walk(cell)):
        if node.tag is None:
            value = node.text or ""
            value = re.sub(r"\[/?(?:b|u|i|color|size|attachment[^\]]*|quote|url[^\]]*)\]", "", value, flags=re.I)
            node.text = scrub_forum_text(value)
        elif node.tag.lower() == "email":
            address = node.attrs.get("email", norm(text_of(node)))
            node.tag = "a"
            node.attrs = {"href": "mailto:" + address}
        elif node.tag.lower() == "url":
            address = node.attrs.get("url", norm(text_of(node)))
            node.tag = "a"
            node.attrs = {"href": address, "target": "_blank", "rel": "noopener noreferrer"}
        elif node.tag.lower() == "attachment":
            node.remove()
        elif node.tag.lower() == "b":
            node.tag = "strong"
        elif node.tag.lower() == "u":
            node.tag = "u"

    for a in find_all(cell, "a"):
        url, external = rewrite_href(a.attrs.get("href", ""), "news")
        a.attrs["href"] = url
        if external:
            a.attrs["target"] = "_blank"
            a.attrs["rel"] = "noopener noreferrer"

    return paragraphize(cell)


def _markdown_inline(text: str) -> str:
    """Convert the small Markdown subset used by src/news.md."""
    def link(match):
        label, url = match.group(1), match.group(2)
        attrs = ""
        if url.startswith(("http://", "https://")):
            attrs = ' target="_blank" rel="noopener noreferrer"'
        return f'<a href="{url}"{attrs}>{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text


def markdown_to_html(value: str) -> str:
    blocks = re.split(r"\n\s*\n", value.strip())
    output = []
    for block in blocks:
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        if all(re.match(r"^\s*[-*]\s+", line) for line in lines):
            items = []
            for line in lines:
                item = re.sub(r"^\s*[-*]\s+", "", line)
                items.append(f"<li>{_markdown_inline(html.escape(item, quote=False))}</li>")
            output.append("<ul>" + "".join(items) + "</ul>")
            continue
        heading = re.match(r"^\s*#{1,6}\s+(.*)$", lines[0])
        if heading and len(lines) == 1:
            output.append(f"<h3>{_markdown_inline(html.escape(heading.group(1), quote=False))}</h3>")
            continue
        text = " ".join(lines)
        output.append(f"<p>{_markdown_inline(html.escape(text, quote=False))}</p>")
    return "\n".join(output)


def parse_news_md(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8")
    raw = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    chunks = re.split(r"^\s*---\s*$", raw, flags=re.M)
    items = []
    for index, chunk in enumerate(chunks, 1):
        chunk = chunk.strip()
        if not chunk:
            continue
        lines = chunk.splitlines()
        title = None
        title_index = 0
        for line_index, line in enumerate(lines):
            match = re.match(r"^\s*##\s+(.+?)\s*$", line)
            if match:
                title = match.group(1).strip()
                title_index = line_index
                break
        if not title:
            raise ValueError(f"{path.name}: entry {index} has no '## Title' line")
        meta = {}
        body_start = title_index + 1
        while body_start < len(lines) and not lines[body_start].strip():
            body_start += 1
        while body_start < len(lines):
            match = re.match(r"^\s*(Date|ID|Author|Link):\s*(.*?)\s*$", lines[body_start])
            if not match:
                break
            meta[match.group(1).lower()] = match.group(2)
            body_start += 1
        body_text = "\n".join(lines[body_start:]).strip()
        date_value = meta.get("date")
        if not date_value:
            raise ValueError(f"{path.name}: entry '{title}' has no Date: line")
        try:
            dt = datetime.datetime.fromisoformat(date_value)
        except ValueError as exc:
            raise ValueError(f"{path.name}: invalid Date for '{title}': {date_value!r}") from exc
        date_display = dt.strftime("%d %b %Y %H:%M") if (dt.hour or dt.minute) else dt.strftime("%d %b %Y")
        ident = meta.get("id") or f"{dt:%Y-%m-%d}-{slugify(title)}"
        body_html = markdown_to_html(body_text)
        plain = html.unescape(re.sub(r"<[^>]+>", " ", body_html))
        plain = re.sub(r"\s+", " ", plain).strip()
        excerpt = plain[:250].rsplit(" ", 1)[0] + ("…" if len(plain) > 250 else "")
        items.append({
            "id": ident,
            "title": title,
            "date": date_display,
            "html": body_html,
            "excerpt": excerpt,
            "_dt": dt,
        })
    items.sort(key=lambda item: item["_dt"], reverse=True)
    for item in items:
        item.pop("_dt", None)
    return items


def extract_news() -> list[dict]:
    news_path = ROOT / "news.md"
    if news_path.exists():
        return parse_news_md(news_path)
    doc = parse(content_file("home"))
    items = []
    seen = set()
    for table in find_all(doc, "table"):
        news_cell = find_first(table, "td", cls="news")
        if news_cell is None:
            continue
        author = find_first(table, "td", cls="newsauthor")
        title_link = find_first(table, "a")
        title = norm(text_of(title_link)) if title_link else "News"
        href = title_link.attrs.get("href", "") if title_link else ""
        match = re.search(r"[?&]t=(\d+)", href)
        ident = match.group(1) if match else str(len(items) + 1)
        if ident in seen:
            continue
        seen.add(ident)
        date = norm(text_of(author)).replace("&nbsp;", "") if author else ""
        date = re.sub(r"\s+", " ", date).strip()
        body = clean_news_cell(news_cell)
        body_html = body.inner_html()
        plain = html.unescape(re.sub(r"<[^>]+>", " ", body_html))
        plain = re.sub(r"\s+", " ", plain).strip()
        excerpt = plain[:250].rsplit(" ", 1)[0] + ("…" if len(plain) > 250 else "")
        items.append({
            "id": ident,
            "title": title,
            "date": date,
            "html": body_html,
            "excerpt": excerpt,
        })
    return items


def build_members() -> tuple[str, int]:
    raw = content_file("members")
    flags = data_file("member_flags").get("flags") or {}
    marker = "Inactive, Honored Members"

    def collect(doc) -> list[str]:
        names = []
        for td in find_all(doc, "td", cls="members"):
            value = norm(text_of(td))
            if not value or value.lower() == "click":
                continue
            value = re.sub(r"^(?:\=\{2A\?\}=)+", "", value).strip()
            if value:
                names.append(value)
        return names

    if marker in raw:
        active_names = collect(parse(raw.split(marker)[0]))
        inactive_names = collect(parse(marker.join(raw.split(marker)[1:])))
    else:
        active_names = collect(parse(raw))
        inactive_names = []

    names = active_names + inactive_names

    def card(n: str) -> str:
        code = flags.get(n, "EU")
        return (
            f'<li class="member-card" data-name="{html.escape(n.lower())}">'
            f'<img class="member-flag" src="assets/img/flag-{html.escape(code.lower())}.gif" alt="{html.escape(code)}" width="21" height="14" loading="lazy">'
            f'<span class="member-tag">={{2A?}}=</span>'
            f'<span class="member-name">{html.escape(n)}</span>'
            "</li>"
        )

    active_grid = "".join(card(n) for n in active_names)
    inactive_grid = "".join(card(n) for n in inactive_names)

    count_line = f"{len(names)} members"

    block = (
        '<div class="toolbar">'
        '<label class="search-label" for="member-search">Find a member</label>'
        '<input id="member-search" class="search-input" type="search" placeholder="Type a name…" autocomplete="off">'
        f'<span class="result-count" id="member-count">{count_line}</span>'
        "</div>"
        f'<h2>Members</h2>'
        f'<ul class="member-grid" id="member-grid">{active_grid}</ul>'
    )
    if inactive_names:
        block += (
            '<h2>Inactive, Honored Members</h2>'
            '<p class="fineprint">Former members kept on the roster for their history with the '
            'clan, exactly as the original page grouped them.</p>'
            f'<ul class="member-grid member-grid-inactive">{inactive_grid}</ul>'
        )
    block += (
        '<p class="empty-state" id="member-empty" hidden>No member matches that search.</p>'
        '<p class="fineprint">The original member page stated that detailed member information was '
        'only visible to logged-in 2a-clan members. Only the public names and flags are '
        'reproduced here, with the country each member recorded in the clan&rsquo;s own member '
        'database (EU = no country recorded); the active/inactive grouping follows the current '
        'roster on 2a-clan.com.</p>'
    )
    block += build_member_history()
    return block, len(names)


_MEMBER_EVENT_LABELS = {
    "joined": "Joined the clan",
    "tryout": "Started a tryout",
    "left": "Left the clan",
    "kicked": "Kicked from the clan",
    "returned": "Returned to the clan",
    "downgraded": "Downgraded to tryout",
    "founded": "Founded the clan",
    "private": "Promoted to Private",
    "general": "Promoted to General",
    "captain": "Promoted to Captain",
    "leader": "Promoted to Leader",
    "stepped_down": "Stepped down from leadership",
}

_MEMBER_STATUS_LABELS = {
    "member": "Member",
    "inactive": "Inactive",
    "left": "Left",
    "kicked": "Kicked",
    "unknown": "Unknown",
}


def build_member_history() -> str:
    """Membership timeline recovered from the clan archive."""
    data = data_file("members")
    history = data.get("history") or []
    if not history:
        return ""

    rows = []
    for entry in sorted(history, key=lambda e: min((ev["date"] for ev in e.get("events", []) if ev.get("date")), default="9999")):
        name = entry.get("name", "")
        status = _MEMBER_STATUS_LABELS.get(entry.get("status"), "Unknown")
        events = entry.get("events") or []
        dates = [ev["date"] for ev in events if ev.get("date")]
        span = ""
        if dates:
            span = f"{fmt_iso_date(dates[0])}" if len(dates) == 1 else \
                f"{fmt_iso_date(min(dates))} &ndash; {fmt_iso_date(max(dates))}"
        first = True
        for ev in events:
            label = _MEMBER_EVENT_LABELS.get(ev.get("type"), ev.get("type", ""))
            date = fmt_iso_date(ev.get("date"))
            rows.append(
                f'<tr data-name="{html.escape(name.lower())}">'
                f'<td data-label="Member" class="tryout-name">{html.escape(name) if first else ""}</td>'
                f'<td data-label="Event">{html.escape(label)}</td>'
                f'<td data-label="Date">{date}</td>'
                f'<td data-label="Status">{status if first else ""}</td>'
                "</tr>"
            )
            first = False

    count = len(history)
    block = (
        '<h2>Member history</h2>'
        '<p class="fineprint">Join, leave, return and rank events recovered from the clan&rsquo;s '
        'own records and member lists (2004&ndash;2019). Only names, dates and decision '
        'types are listed &mdash; never reasons or private details. For rank events the date '
        'marks the earliest record of that rank. Members without recorded '
        'events keep the simple card above.</p>'
        '<div class="table-wrap tryout-wrap"><table class="data-table tryout-table" id="member-history-table">'
        '<thead><tr><th>Member</th><th>Event</th><th>Date</th><th>Last known status</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
        f'<p class="fineprint">{count} members with recorded history.</p>'
    )
    return block


def build_tryouts() -> str:
    doc = parse(content_file("tryouts"))
    rows = []
    for tr in find_all(doc, "tr"):
        cells = find_all(tr, "td")
        if len(cells) != 4:
            continue
        values = [norm(text_of(c)) for c in cells]
        if not any(values) or values[0] == "Player Name":
            continue
        first_span = find_first(cells[0], "span")
        style = (first_span.attrs.get("style") or "").lower() if first_span else ""
        if "ff0000" in style:
            status, label = "denied", "Denied"
        elif "00ff00" in style:
            status, label = "promoted", "Promoted"
        elif "0000ff" in style:
            status, label = "inactive", "Inactive"
        else:
            status, label = "unknown", "—"
        values = [re.sub(r"\[/?color\]", "", v, flags=re.I) for v in values]
        rows.append({
            "name": values[0], "start": values[1], "end": values[2],
            "responsible": values[3], "status": status, "label": label,
        })

    # Corrections recovered from the clan's own records (e.g. mis-typed years).
    for corr in (data_file("tryouts").get("corrections") or []):
        match = corr.get("match") or {}
        for row in rows:
            if all(row.get(k) == v for k, v in match.items()):
                for field in ("start", "end", "responsible", "status"):
                    if field in corr:
                        row[field] = corr[field]
                if row.get("status") in _TRYOUT_LABELS:
                    row["label"] = _TRYOUT_LABELS[row["status"]]

    # Merge with the records recovered from the clan's own records into one
    # chronological table.
    def _norm_date(value: str) -> str:
        parsed = parse_loose_date(value)
        return fmt_iso_date(parsed.isoformat()) if parsed else html.escape(value)

    merged = []
    for row in rows:
        merged.append({
            "name": html.escape(row["name"]),
            "start": _norm_date(row["start"]),
            "end": _norm_date(row["end"]),
            "responsible": html.escape(row["responsible"]),
            "status": row["status"],
            "label": row["label"],
            "sort": parse_loose_date(row["start"]) or parse_loose_date(row["end"]),
        })
    for entry in (data_file("tryouts").get("rows") or []):
        status = entry.get("status") or "unknown"
        merged.append({
            "name": html.escape(entry.get("name", "")),
            "start": fmt_iso_date(entry.get("start")),
            "end": fmt_iso_date(entry.get("end")),
            "responsible": html.escape(entry["responsible"]) if entry.get("responsible") else "&mdash;",
            "status": status,
            "label": _TRYOUT_LABELS.get(status, "—"),
            "sort": parse_loose_date(entry.get("start")) or parse_loose_date(entry.get("end")),
        })
    merged.sort(key=lambda r: r["sort"] or datetime.date.min, reverse=True)

    body_rows = []
    for row in merged:
        plain_name = re.sub(r"&[a-z]+;", "", row["name"].replace("&#x27;", "'")).lower()
        body_rows.append(
            f'<tr data-status="{row["status"]}" data-name="{html.escape(plain_name, quote=True)}">'
            f'<td data-label="Player" class="tryout-name">{row["name"]}</td>'
            f'<td data-label="Start">{row["start"]}</td>'
            f'<td data-label="End">{row["end"]}</td>'
            f'<td data-label="Responsible">{row["responsible"]}</td>'
            f'<td data-label="Status"><span class="badge badge-{row["status"]}">{row["label"]}</span></td>'
            "</tr>"
        )

    total = len(merged)
    block = (
        '<div class="notice notice-info"><strong>No active tryouts at the moment.</strong> '
        'The original page had an &ldquo;Active 2a-clan Tryouts&rdquo; section, which was empty at '
        'the time of the capture. Want to become a tryout? Contact the clan via '
        '<a href="https://discord.gg/MBuYmvv5pk" target="_blank" rel="noopener noreferrer">Discord</a> '
        'or <a href="https://t.me/+adOdydKo5gtiYWU0" target="_blank" rel="noopener noreferrer">Telegram</a>.</div>'
        '<div class="toolbar toolbar-wrap">'
        '<label class="search-label" for="tryout-search">Search tryouts</label>'
        '<input id="tryout-search" class="search-input" type="search" placeholder="Player or responsible…" autocomplete="off">'
        '<div class="filter-group" role="group" aria-label="Filter by status">'
        '<button class="filter-btn is-active" data-filter="all">All</button>'
        '<button class="filter-btn" data-filter="promoted">Promoted</button>'
        '<button class="filter-btn" data-filter="denied">Denied</button>'
        '<button class="filter-btn" data-filter="inactive">Inactive</button>'
        '</div>'
        f'<span class="result-count" id="tryout-count">{total} tryouts</span>'
        '</div>'
        '<div class="table-wrap tryout-wrap"><table class="data-table tryout-table" id="tryout-table">'
        '<thead><tr><th>Player</th><th>Tryout start</th><th>Tryout end</th><th>Responsible</th><th>Status</th></tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div>'
        '<p class="empty-state" id="tryout-empty" hidden>No tryout matches those filters.</p>'
        '<h3>Colors</h3>'
        '<div class="legend">'
        '<span><i class="dot dot-promoted"></i> Green: Added to Privates</span>'
        '<span><i class="dot dot-denied"></i> Red: Tryout denied, kicked out of clan</span>'
        '<span><i class="dot dot-inactive"></i> Blue: Moved to inactivity memberlist</span>'
        '</div>'
        '<p class="fineprint">Status labels follow the colour key from the original list.</p>'
        '<h3>Remarks</h3>'
        '<ul>'
        '<li>This list is maintained by the 2a-clan generals and leaders.</li>'
        '<li>A tryout can start whenever a player is recruited.</li>'
        '<li>A tryout ends on 1 January, April, July or October, provided the player '
        'has been in the trial period for at least 3 months (a tryout lasts between 3 and 6 months).</li>'
        '<li>The &ldquo;Tryout end&rdquo; date is when the tryout was officially voted on by the clan '
        'or ended otherwise.</li>'
        '<li>The list combines the rows captured from the original page with additional records '
        'recovered from the clan&rsquo;s own archives (2007&ndash;2019), sorted by start date. '
        'Applications that were declined before a tryout began are listed as '
        '&ldquo;Denied&rdquo;.</li>'
        '<li>&ldquo;&mdash;&rdquo; means a date or outcome was not documented.</li>'
        '</ul>'
    )
    return block


_TRYOUT_LABELS = {
    "denied": "Denied",
    "promoted": "Promoted",
    "inactive": "Inactive",
    "unknown": "—",
}


def build_imprint() -> str:
    return """
<div class="info-grid">
  <section class="info-card">
    <h2>Contact</h2>
    <p><strong>2a-clan</strong><br>Switzerland</p>
    <p><a href="mailto:contact@2a-clan.com">contact@2a-clan.com</a></p>
    <p class="fineprint">The online contact form of the original website is no longer available.</p>
  </section>
  <section class="info-card">
    <h2>Origin</h2>
    <p>Founded in Switzerland in 2004.</p>
    <p class="fineprint">The clan's home is in Switzerland.</p>
  </section>
</div>

<h2>General information</h2>
<p>2a-clan was founded in Switzerland in 2004. If you have any
questions, please contact us by e-mail.</p>

<h2>Disclaimer</h2>
<p>2a-clan is responsible only for the content shown on this website. Posts and
messages written by other users are the responsibility of their authors.</p>

<h2>Links</h2>
<p>Links on this page may lead to other websites. 2a-clan takes no responsibility
for their content: visitors follow links to external websites (anything not on
2a-clan.com) at their own risk.</p>

<h2>Copyright</h2>
<p>This homepage was designed by 2a-clan in 2008. All rights reserved. All pictures
are the copyright of 2a-clan, with the exception of the server graphs in the archived
server section, which are the copyright of Game-Monitor.</p>
"""


def build_logos() -> str:
    return """
<div class="logo-showcase">
  <img src="assets/img/logo.jpg" alt="The ={2A?}= 2a-clan badge" class="logo-large">
  <div>
    <h2>The ={2A?}= badge</h2>
    <p>The 2a-clan badge combines the clan tag with the <strong>2A</strong> mark and the
    words <em>Too Anxious?</em>. The mark has appeared in different colour versions,
    including red and blue; the version shown here is the red one used on the original
    homepage.</p>
    <p class="fineprint">The original logo page also showed several historical logo
    variations. Those images are not included in this static archive.</p>
  </div>
</div>
"""


def build_screenshots() -> str:
    shots = data_file("screenshots").get("shots") or []
    if not shots:
        return (
            '<div class="notice notice-archive">'
            '<strong>The images are not included in this static archive.</strong>'
            "</div>"
        )
    months = _MONTHS
    slides = []
    for shot in shots:
        name = shot.get("file", "")
        ym = (shot.get("date") or "")[:7]
        cap = ""
        if re.fullmatch(r"(\d{4})-(\d{2})", ym):
            cap = f"{months[int(ym[5:7]) - 1]} {ym[:4]}"
        author = (shot.get("by") or "").strip()
        caption = f"{cap} &middot; posted by {html.escape(author)}" if cap else f"posted by {html.escape(author)}"
        alt = f"2a-clan screenshot{', ' + cap if cap else ''}{', posted by ' + author if author else ''}"
        slides.append(
            f'<figure class="shot-slide" data-month="{html.escape(ym)}">'
            f'<img data-src="assets/img/screenshots/{html.escape(name)}" '
            f'alt="{html.escape(alt)}">'
            f'<figcaption>{caption}</figcaption></figure>'
        )
    return (
        '<div class="shot-slider" id="shot-slider">'
        '<div class="shot-toolbar">'
        '<button class="shot-btn" id="shot-prev" type="button" '
        'aria-label="Previous screenshot">&larr;</button>'
        '<span class="shot-counter" id="shot-counter"></span>'
        '<button class="shot-btn" id="shot-next" type="button" '
        'aria-label="Next screenshot">&rarr;</button>'
        '<label class="shot-jump-label" for="shot-jump">Jump to</label> '
        '<select id="shot-jump" class="shot-jump"></select>'
        "</div>"
        f'<div class="shot-stage" id="shot-stage">{"".join(slides)}</div>'
        "</div>"
        f'<p class="fineprint">{len(shots)} screenshots, shown as they were shared '
        'by the community. Captions show the month a shot was posted and the '
        'member or friend who shared it; use the arrows or the jump menu to '
        "browse.</p>"
        "<noscript><p class=\"fineprint\">Enable JavaScript to browse the "
        "screenshot viewer.</p></noscript>"
    )


def build_community() -> str:
    return """
<p class="lede">The 2a-clan community is reachable on Discord, Telegram and Facebook.</p>

<h2>Discord</h2>
<p>Join the 2A Discord to meet the community and stay in touch.</p>
<p><a class="btn btn-primary" href="https://discord.gg/MBuYmvv5pk" target="_blank" rel="noopener noreferrer">Join the Discord</a></p>

<h2>Telegram</h2>
<p>The long-running server chat shared by 2A and KLM.</p>
<p><a class="btn btn-primary" href="https://t.me/+adOdydKo5gtiYWU0" target="_blank" rel="noopener noreferrer">Open Telegram</a></p>

<h2>Facebook</h2>
<p>The official 2A page on Facebook, run by the clan since 2010.</p>
<p><a class="btn btn-primary" href="https://www.facebook.com/2Anxious" target="_blank" rel="noopener noreferrer">2A on Facebook</a></p>

<h2>Screenshots</h2>
<p>In-game memories from the 2A servers, gathered from the clan's own
screenshot collection &mdash; see the <a href="screenshots.html">screenshots page</a>.</p>

<h2>Official 2a-clan logos</h2>
<p>The public clan badge is available on the <a href="logos.html">logos page</a>.</p>
"""


def build_clan_rules() -> str:
    return """
<p class="lede">2a-clan is a community first. The tag <code>={2A?}=</code> has stood for
<strong>Too Anxious?</strong> since 2004, and these are the short rules that keep the
clan fun, fair and friendly today.</p>

<h2>Respect the community</h2>
<ul>
  <li>Treat members, guests and other clans with respect. Harassment, discrimination and personal attacks are not welcome.</li>
  <li>Keep disagreements out of the game. If something needs sorting, talk to a clan leader privately on Discord or Telegram.</li>
  <li>Do not share private information about other people.</li>
</ul>

<h2>Play fair</h2>
<ul>
  <li>No cheats, scripts, exploits, aimbots or wallhacks.</li>
  <li>No impersonation, tag faking or abusive player names.</li>
  <li>Do not ruin rounds for your own team: no deliberate team-killing, griefing or blocking.</li>
  <li>Camping is part of the game on 2a servers, but don't use it to stall a round forever or avoid playing with the team.</li>
  <li>Follow the instructions of server admins. If you think a decision was wrong, raise it with the clan leadership afterwards.</li>
</ul>

<h2>Membership</h2>
<ul>
  <li>Members wear the <code>={2A?}=</code> tag in front of their name while representing the clan in game.</li>
  <li>Stay reachable on Discord or Telegram and keep an eye on votes and announcements.</li>
  <li>If you need a break, tell the clan. Long-term inactive members may be moved to the inactive or honored list.</li>
  <li>If you leave the clan, do it respectfully. Returning members are welcome when the clan agrees.</li>
</ul>

<h2>Tryouts and recruiting</h2>
<ul>
  <li>New members start as tryouts. The usual tryout period is around three months.</li>
  <li>Members vote on tryouts. The result can be acceptance, a short extension or a no.</li>
  <li>If you are interested in joining, play on the 2a server and get in touch on Discord or Telegram.</li>
  <li>Tryouts are expected to be active on the server and friendly to other players.</li>
</ul>

<h2>Communication</h2>
<ul>
  <li>Discord and Telegram are the main channels for votes, announcements and staying in touch.</li>
  <li>Keep discussions civil. No spam, advertising or recruiting for other clans in 2a channels.</li>
  <li>Reports and complaints go to the clan leadership, not into public drama.</li>
</ul>

<h2>Changes and archive</h2>
<p>These rules can be updated by the clan leadership when the community needs it.
Significant changes will be discussed with the members. The original full contract and
RCON rules are preserved in the <a href="archive/page-clan_rules.html">Old Clan Rules archive</a>,
and the earlier detailed server rules are kept in the
<a href="archive/page-server_rules.html">Server Rules archive</a>.</p>
<p class="fineprint">Last updated: December 2026.</p>
"""


def build_rules_overview() -> str:
    return """
<p class="lede">2a-clan is a community, not a tournament ladder. A few clear rules keep the
servers fair and the community enjoyable.</p>

<div class="link-grid">
  <a class="link-card" href="clan_rules.html">
    <span class="link-card-kicker">Current</span>
    <strong>Clan Rules</strong>
    <span>Respect, fair play, membership, tryouts and communication.</span>
  </a>
  <a class="link-card" href="archive/page-clan_rules.html">
    <span class="link-card-kicker">Archive</span>
    <strong>Old Clan Rules</strong>
    <span>The original full contract and RCON rules.</span>
  </a>
  <a class="link-card" href="archive/page-server_rules.html">
    <span class="link-card-kicker">Archive</span>
    <strong>Server Rules</strong>
    <span>The earlier detailed server rules.</span>
  </a>
</div>

<h2>In short</h2>
<ul>
  <li>Play fair: no cheats, exploits or impersonation.</li>
  <li>Respect other players and keep the community friendly.</li>
  <li>Members represent 2a-clan with the <code>={2A?}=</code> tag.</li>
  <li>New members start as tryouts and are voted in by the clan.</li>
  <li>Discord and Telegram are the main community channels.</li>
</ul>

<p>The current rules are on the <a href="clan_rules.html">Clan Rules</a> page. The full
original contract, RCON rules and earlier server rules are preserved in the
<a href="archive/index.html">Archive</a>.</p>
"""



def build_roster() -> str:
    return """
<p class="lede">The 2a-clan roster is split into official members and tryouts. The clan
uses a simple, vote-based recruiting system: every member can recruit and vote on new
tryouts.</p>

<div class="link-grid">
  <a class="link-card" href="members.html">
    <span class="link-card-kicker">Official members</span>
    <strong>The people behind the tags</strong>
    <span>Browse the public member roster.</span>
  </a>
  <a class="link-card" href="tryouts.html">
    <span class="link-card-kicker">Tryouts</span>
    <strong>All tryouts since 2010</strong>
    <span>Promoted, denied and inactive tryouts.</span>
  </a>
  <a class="link-card" href="join_2a-clan.html">
    <span class="link-card-kicker">Recruiting</span>
    <strong>Want to join?</strong>
    <span>Read the tryout process and requirements.</span>
  </a>
</div>

<h2>Ranks</h2>
<p>Unofficial members are <strong>Tryouts</strong>. Official members are
<strong>Members</strong> and <strong>Inactive</strong> members.</p>

<h2>Recruiting system</h2>
<p>Every member can recruit and vote on new tryouts. Votes pass with at least five
participants and a two-thirds majority. The <a href="strategy.html">Strategy page</a>
explains the voting rules; the <a href="join_2a-clan.html">Join 2a-clan</a> page
describes the tryout process.</p>
"""


def prepared_fragment(key: str, title: str, heading_base: int = 2,
                      heading_from_strong: bool = True,
                      date_labels: bool = False) -> Node:
    wrapper = clean_fragment(key, title, content_file(key), heading_base,
                             heading_from_strong, date_labels)
    # The legacy fragments often wrap whole sections in a single <p>.  Unwrap
    # those paragraphs and rebuild real paragraphs from the <br><br> runs.
    for paragraph in list(find_all(wrapper, "p")):
        paragraph.unwrap()
    wrapper = paragraphize(wrapper)
    dedupe_heading_ids(wrapper)
    return wrapper


def build_generic(key: str, title: str, heading_base: int = 2,
                  heading_from_strong: bool = True, notice: str = "",
                  date_labels: bool = False) -> str:
    wrapper = prepared_fragment(key, title, heading_base, heading_from_strong, date_labels)
    toc = build_toc(wrapper)
    body = wrapper.inner_html()
    return notice + toc + body


def build_history() -> str:
    history = prepared_fragment("history", PAGE["history"][0])

    def insert_before_year(wrapper: Node, year: str, nodes: list[Node]):
        target = None
        for node in walk(wrapper):
            if node.tag == "h2" and node.attrs.get("id") == year:
                target = node
                break
        if target is None or target.parent is None:
            for node in nodes:
                wrapper.append(node)
            return
        parent = target.parent
        index = parent.children.index(target)
        for node in nodes:
            parent.insert(index, node)
            index += 1

    # The diary material is folded into the matching history years.  The
    # wording is tightened and the more personal moderation details are left
    # out; the dates and roster facts are kept.
    diary_2009 = [
        el("h3", "Clan life in 2009"),
        el("p", "Away from the server rankings, 2009 was a year of small turning "
                "points. In March the leadership extended the competitions by half a "
                "month because several members had gone inactive, and discussed "
                "adding more clan wars. A planned clan war "
                "against NrG started late and ended early when an NrG player left; "
                "2A was declared the winner. At the end of March the generals began "
                "discussing the April tryouts."),
        el("p", "Roster changes came quickly in April: JohnRambo was accepted as a "
                "member and SilvRefrizq began a tryout. In July, Fcrate and "
                "25_Cent_Be reached the tryout stage. By October Fcrate had passed "
                "his tryout and become a Private, Shadow began a tryout, and "
                "25_Cent was declined after a period of inactivity. Twiggy rejoined "
                "as a Private later that month. JohnRambo and Fcrate both donated to "
                "the clan and were promoted to General in October and November. In "
                "April the clan also mourned the loss of Bogoss, a tryout member."),
        el("p", "The servers were just as busy. The climb had its own milestones: in "
                "May the Spearhead server entered the world top three with nearly 20 "
                "players online, and by June it stood at worldwide rank two. The clan also began collecting money for 2010, with the "
                "first donations from NavNetsio and Fcrate. In November the "
                "leadership cancelled the remaining matches of the year and moved "
                "the current recruitment applications to the next period, while "
                "keeping the existing tryouts. The year closed with Christmas and "
                "New Year wishes and talk of a new recruiting system."),
    ]
    diary_2009[0].attrs["id"] = "clan-diary"

    diary_2010 = [
        el("h3", "Clan life in 2010"),
        el("p", "The new recruiting system went live in January: voting on the "
                "current tryouts had started on 1 January, and the system was "
                "officially applied on 5 January. ThE DeViL was its first recruit, "
                "followed by Moon™ (recruited by KeNoBot) and Thunderwolf (recruited "
                "by Fcrate). In February JohnRambo recruited Djuza and Coke, and the "
                "clan played home-and-away matches against F.u.D with a "
                "disappointing result."),
        el("p", "The roster changed again in the spring. Infinity, one of the "
                "oldest members, left in February but returned in March. Fighting "
                "Irish left for personal reasons. Nikola (Oko_sokolovo) was "
                "recruited by Fcrate after a long wait, and Stratos441 (PaceMaker) "
                "became an official tryout in April."),
    ]
    diary_2010[0].attrs["id"] = "clan-life-2010"

    insert_before_year(history, "2010", diary_2009)
    insert_before_year(history, "2011", diary_2010)

    for node in list(parse(build_activity_block()).children):
        history.append(node)

    dedupe_heading_ids(history)
    toc = build_toc(history)
    return toc + history.inner_html()


def build_activity_block() -> str:
    """Per-year activity counts (messages, shoutbox, polls, recorded play)."""
    doc = data_file("activity")
    years = doc.get("years") or []
    rows = []
    for entry in years:
        year = entry.get("year")
        play = entry.get("tool_hours") or entry.get("server_hours")
        posts = entry.get("posts")
        shouts = entry.get("shouts")
        polls = entry.get("polls")
        rows.append(
            "<tr>"
            f'<th scope="row">{year}</th>'
            f"<td>{posts if posts is not None else '&mdash;'}</td>"
            f"<td>{shouts if shouts is not None else '&mdash;'}</td>"
            f"<td>{polls if polls is not None else '&mdash;'}</td>"
            f"<td>{f'{play:,}' if play else '&mdash;'}</td>"
            "</tr>"
        )
    return (
        '<h2 id="activity">Activity by year</h2>'
        '<p>The story above in raw numbers: how much the clan talked and how '
        "much it played. Messages counts everything written on the clan "
        "website, shoutbox messages the short live chat on the homepage, and "
        "polls the public votes (see the <a href=\"polls.html\">poll "
        "archive</a>).</p>"
        '<div class="table-wrap"><table class="data-table activity-table">'
        "<thead><tr><th scope=\"col\">Year</th><th scope=\"col\">Messages</th>"
        '<th scope="col">Shoutbox</th><th scope="col">Polls</th>'
        '<th scope="col">Recorded play (hours)</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
        '<p class="fineprint">Recorded play comes from the 2a-server '
        "statistics (2011&ndash;2013) and the server tool statistics "
        "(2014&ndash;2021). From 2015 onwards most of the clan's activity "
        "moved off the website into the Telegram groups, and later Discord: "
        "the falling message counts say more about where people talked than "
        "about how alive the clan was, and the recorded play hours end in "
        "2021 &mdash; play time is no longer recorded. The homepage total is "
        "the combined play time of all players on the 2a servers since 2004: "
        "it adds an estimate for the missing 2004&ndash;2010 years, based on "
        "the recorded 2011&ndash;2021 average, and rounds to the nearest "
        "100k. Polls were voted on between 2007 and 2018; votes about "
        "individual members are not published.</p>"
    )


def build_polls() -> str:
    """Every public poll the clan voted on, grouped by year."""
    doc = data_file("decisions")
    polls = doc.get("polls") or []
    by_year: dict[str, list[dict]] = {}
    for poll in polls:
        by_year.setdefault((poll.get("date") or "0000")[:4], []).append(poll)
    years = sorted(by_year)

    jump = " ".join(
        f'<a href="#polls-{html.escape(y)}">{html.escape(y)}</a>' for y in years
    )
    parts = [
        "<p>Between 2007 and 2018 the clan voted "
        f"{len(polls)} times in public polls: on gametypes and servers, on "
        "clan war dates, on small everyday questions and on the big "
        "structural decisions. The questions and options are shown exactly "
        "as they were written back then; where a poll only makes sense with "
        "some background, a short note explains what it was about.</p>"
        '<p class="fineprint">Votes about individual members &mdash; tryouts, '
        "ranks, admissions and punishments &mdash; are not published. Votes "
        "are anonymous on this page in any case: only the totals are shown, "
        "never who voted for what.</p>"
        f'<p class="poll-jump">{jump}</p>'
    ]
    for year in years:
        year_polls = sorted(by_year[year], key=lambda p: p.get("date") or "")
        parts.append(f'<h2 id="polls-{html.escape(year)}">{html.escape(year)}</h2>')
        for poll in year_polls:
            options = poll.get("options") or []
            total = sum(o.get("votes", 0) for o in options)
            peak = max((o.get("votes", 0) for o in options), default=0)
            rows = []
            for opt in options:
                votes = opt.get("votes", 0)
                pct = round(votes * 100 / peak) if peak else 0
                img = ""
                if opt.get("image"):
                    img = (f'<img class="poll-img" src="{html.escape(opt["image"])}" '
                           f'alt="design for option {html.escape(opt.get("text", ""))}" loading="lazy">')
                rows.append(
                    '<div class="poll-row">'
                    f'<span class="poll-fill" style="width:{pct}%"></span>'
                    + img
                    + f'<span class="poll-text">{html.escape(opt.get("text", ""))}</span>'
                    f'<span class="poll-count">{votes}</span>'
                    "</div>"
                )
            context = (poll.get("context") or "").strip()
            parts.append(
                '<div class="poll">'
                f"<h3>{html.escape(poll.get('title', '(no question)'))}</h3>"
                f'<p class="fineprint">{fmt_iso_date(poll.get("date"))}'
                f" &middot; {total} votes</p>"
                + (f'<p class="poll-context">{html.escape(context)}</p>' if context else "")
                + "".join(rows)
                + "</div>"
            )
    parts.append(
        f'<p class="fineprint">{len(polls)} polls, '
        f"{years[0]}&ndash;{years[-1]}.</p>"
    )
    return "".join(parts)


TELEGRAM_URL = "https://t.me/+adOdydKo5gtiYWU0"


def render_telegram_redirect() -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="0; url={TELEGRAM_URL}">
<link rel="canonical" href="{TELEGRAM_URL}">
<title>Telegram &middot; 2a-clan</title>
</head>
<body>
<p>The clan chat lives on Telegram. Opening it &mdash; or <a href="{TELEGRAM_URL}">join the 2A Telegram group</a> directly.</p>
</body>
</html>
"""


def render_diary_redirect() -> str:
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="0; url=history.html">
<link rel="canonical" href="history.html">
<title>Diary moved &middot; 2a-clan</title>
</head>
<body>
<p>The clan diary is now part of the <a href="history.html">History</a> page.</p>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Shell rendering
# ---------------------------------------------------------------------------

BASE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%%TITLE%%</title>
<meta name="description" content="%%DESCRIPTION%%">
<meta name="theme-color" content="#344c74">
<meta property="og:type" content="website">
<meta property="og:site_name" content="2a-clan">
<meta property="og:title" content="%%OGTITLE%%">
<meta property="og:description" content="%%DESCRIPTION%%">
<meta property="og:image" content="assets/img/logo.jpg">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/x-icon" href="favicon.ico">
<link rel="shortcut icon" href="favicon.ico">
<link rel="stylesheet" href="assets/css/site.css">
</head>
<body class="%%BODYCLASS%%">
<a class="skip-link" href="#main">Skip to content</a>
<header class="site-header">
  <div class="utility-bar">
    <div class="wrap utility-inner">
      <p class="utility-note">Medal of Honor: Allied Assault &middot; Spearhead &middot; Breakthrough</p>
      <nav class="utility-nav" aria-label="Community links">
        <a href="https://discord.gg/MBuYmvv5pk" target="_blank" rel="noopener noreferrer">Discord <span aria-hidden="true">↗</span></a>
        <a href="https://t.me/+adOdydKo5gtiYWU0" target="_blank" rel="noopener noreferrer">Telegram <span aria-hidden="true">↗</span></a>
      </nav>
    </div>
  </div>
  <div class="server-bar">
    <div class="wrap server-bar-inner">
      <span class="server-online" role="status" aria-label="Server online">
        <span class="server-online-dot" aria-hidden="true"></span>
        <span class="server-online-text">Online</span>
      </span>
      <span class="server-label">2A &amp; KLM Server</span>
      <span class="server-name">Countdown-All-Rifles</span>
      <span class="server-address" title="49.12.235.211:12203">cd.mohaas.net:12203</span>
      <span class="server-meta">Spearhead &middot; Countdown</span>
      <span class="server-shared">with <a href="http://klm-clan.com/" target="_blank" rel="noopener noreferrer">KLM</a></span>
      <button class="server-live" type="button" aria-expanded="false" aria-controls="server-panel">Live status <span class="server-live-caret" aria-hidden="true">&#9662;</span></button>
    </div>
    <div class="server-panel" id="server-panel" hidden>
      <div class="wrap server-panel-body" id="server-panel-body"></div>
    </div>
    </div>
  </div>
  <div class="masthead">
    <div class="wrap masthead-inner">
      <a class="masthead-brand" href="index.html" aria-label="2a-clan home">
        <img class="masthead-logo" src="assets/img/logo.jpg" alt="2a-clan logo" width="596" height="177">
      </a>
    </div>
  </div>
  <div class="nav-bar">
    <div class="wrap nav-inner">
      <a class="nav-brand" href="index.html" aria-label="2a-clan home">
        <img class="nav-badge" src="assets/img/logo.jpg" alt="" width="596" height="177">
        <span>2a-clan</span>
      </a>
      <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="primary-nav">
        <span class="nav-toggle-bars" aria-hidden="true"></span> Menu
      </button>
      <nav class="primary-nav" id="primary-nav" aria-label="Main navigation">
        <ul>
%%NAV%%
        </ul>
      </nav>
    </div>
  </div>
</header>
%%MAIN%%
<footer class="site-footer">
  <div class="wrap footer-grid">
    <div class="footer-brand">
      <a href="index.html"><img src="assets/img/logo.jpg" alt="2a-clan" class="footer-logo" loading="lazy"></a>
      <p>A Medal of Honor: Allied Assault clan founded in 2004 by a Swiss school
      class. Spearhead and Breakthrough.</p>
      <p class="footer-tag">={2A?}= &nbsp; Too Anxious?</p>
    </div>
    <div class="footer-col">
      <h2>Clan</h2>
      <ul>
        <li><a href="clan.html">Clan details</a></li>
        <li><a href="history.html">History</a></li>
        <li><a href="strategy.html">Strategy</a></li>
        <li><a href="join_2a-clan.html">Join 2a-clan</a></li>
        <li><a href="roster.html">Roster</a></li>
      </ul>
    </div>
    <div class="footer-col">
      <h2>Community</h2>
      <ul>
        <li><a href="news.html">News</a></li>
        <li><a href="screenshots.html">Screenshots</a></li>
        <li><a href="logos.html">Logos</a></li>
      </ul>
    </div>
    <div class="footer-col">
      <h2>More</h2>
      <ul>
        <li><a href="paypal.html">Donate via PayPal</a></li>
        <li><a href="archive/index.html">Archive</a></li>
        <li><a href="rules.html">Rules</a></li>
        <li><a href="imprint.html">Imprint</a></li>
      </ul>
    </div>
  </div>
  <div class="wrap footer-bottom">
    <p>&copy; 2a-clan. All rights reserved. Original design 2008.</p>
    <p class="footer-note">Static archive of 2a-clan.com.</p>
  </div>
</footer>
<script src="assets/js/site.js" defer></script>
</body>
</html>
"""


def render_nav(current: str) -> str:
    out = []
    for label, href, children in NAV:
        is_active = href == FILE_FOR.get(current)
        if children:
            if any(child[1] == FILE_FOR.get(current) for child in children):
                is_active = True
            sub = []
            for child_label, child_href in children:
                child_active = child_href == FILE_FOR.get(current)
                sub.append(
                    f'<li><a{" class=\"is-active\"" if child_active else ""} href="{child_href}">'
                    f'{html.escape(child_label)}</a></li>'
                )
            out.append(
                f'<li class="has-sub{" is-active" if is_active else ""}">'
                f'<a class="nav-link" href="{href}" aria-haspopup="true">{html.escape(label)} '
                f'<span class="chev" aria-hidden="true">▾</span></a>'
                f'<ul class="subnav">{"".join(sub)}</ul></li>'
            )
        else:
            out.append(
                f'<li><a class="nav-link{" is-active" if is_active else ""}" href="{href}">'
                f'{html.escape(label)}</a></li>'
            )
    return "\n        ".join(out)


def breadcrumbs(section: str, title: str, key: str) -> str:
    section_href = {
        "The clan": "clan.html",
        "Members": "roster.html",
        "Community": "community.html",
        "Rules": "rules.html",
        "Donate": "paypal.html",
        "Join 2a-clan": "join_2a-clan.html",
        "Archive": "archive/index.html",
    }.get(section)
    parts = ['<a href="index.html">Home</a>']
    if section and section_href and section != title:
        parts.append(f'<a href="{section_href}">{html.escape(section)}</a>')
    if title:
        parts.append(f'<span aria-current="page">{html.escape(title)}</span>')
    return '<nav class="breadcrumbs" aria-label="Breadcrumb">' + '<span class="crumb-sep">/</span>'.join(parts) + "</nav>"


SIDEBAR = """
<aside class="sidebar">
  <section class="side-card">
    <h2>2A at a glance</h2>
    <dl class="facts">
      <div><dt>Founded</dt><dd>November 2004</dd></div>
      <div><dt>Games</dt><dd>Spearhead &middot; Breakthrough</dd></div>
      <div><dt>Gametype</dt><dd>Countdown</dd></div>
      <div><dt>Tag</dt><dd><code>={2A?}=</code></dd></div>
      <div><dt>Home</dt><dd>Switzerland</dd></div>
    </dl>
  </section>
  <section class="side-card">
    <h2>Community</h2>
    <ul class="side-links">
      <li><a href="https://discord.gg/MBuYmvv5pk" target="_blank" rel="noopener noreferrer">Discord <span>↗</span></a></li>
      <li><a href="https://t.me/+adOdydKo5gtiYWU0" target="_blank" rel="noopener noreferrer">Telegram <span>↗</span></a></li>
      <li><a href="https://www.facebook.com/2Anxious" target="_blank" rel="noopener noreferrer">Facebook <span>↗</span></a></li>
    </ul>
  </section>
</aside>
"""


def page(title: str, section: str, subtitle: str, description: str,
         current: str, main_html: str, body_class: str = "page") -> str:
    main_html = scrub_forum_html(main_html)
    main_html = scrub_download_html(main_html)
    main = f"""
<main id="main">
  <div class="wrap interior-wrap">
    <div class="page-layout">
      <article class="panel">
        <div class="panel-bar"><h1>{html.escape(title)}</h1></div>
        <div class="panel-body prose">
          {breadcrumbs(section, title, current)}
          <p class="lede">{html.escape(subtitle)}</p>
          {main_html}
        </div>
      </article>
      {SIDEBAR}
    </div>
  </div>
</main>
"""
    return (BASE
            .replace("%%TITLE%%", html.escape(title) + " · 2a-clan")
            .replace("%%OGTITLE%%", html.escape(title) + " · 2a-clan")
            .replace("%%DESCRIPTION%%", html.escape(description))
            .replace("%%BODYCLASS%%", body_class)
            .replace("%%NAV%%", render_nav(current))
            .replace("%%MAIN%%", main))


def render_home(news: list[dict], member_count: int) -> str:
    news_cards = []
    for item in news[:3]:
        news_cards.append(
            f'<article class="news-card">'
            f'<h3><a href="news.html#news-{item["id"]}">{html.escape(item["title"])}</a></h3>'
            f'<div class="news-card-body">'
            f'<p>{html.escape(item["excerpt"])}</p>'
            f'<div class="news-card-foot">'
            f'<span class="news-date">{html.escape(item["date"])}</span>'
            f'</div></div></article>'
        )

    # Homepage play-time stat: recorded hours cover 2011-2021.  Estimate the
    # missing 2004-2010 years from the recorded 2011-2021 average, then round
    # the total to the nearest 100k.
    activity = data_file("activity")
    play = {}
    for entry in activity.get("years", []):
        year = entry.get("year")
        if year is not None:
            play[year] = entry.get("tool_hours") or entry.get("server_hours") or 0
    recorded_years = [y for y in range(2011, 2022) if y in play]
    recorded = sum(play[y] for y in recorded_years)
    avg_recorded = recorded / len(recorded_years) if recorded_years else 0
    estimated_play = recorded + avg_recorded * 7  # 2004-2010
    rounded_play = round(estimated_play / 100000) * 100000
    hours_value = f"~{rounded_play // 1000:.0f}k"

    stats = [
        ("2004", "Founded in Switzerland"),
        (str(member_count), "Members on the public roster"),
        (hours_value, "Combined hours of all players on our servers since 2004 (est.)"),
        ("20+", "Years of community"),
    ]
    stat_html = "".join(
        f'<div class="stat"><strong>{html.escape(value)}</strong><span>{html.escape(label)}</span></div>'
        for value, label in stats
    )

    explore = [
        ("The clan", "clan.html", "Who we are", "From a Swiss school LAN to a European community."),
        ("History", "history.html", "Since 2004", "Two decades of Countdown, clan wars, friendships and member stories."),
        ("Members", "members.html", "The roster", "The people behind the ={2A?}= tags."),
        ("Logos", "logos.html", "The badge", "The ={2A?}= badge and logo."),
        ("Rules", "rules.html", "How we play", "Clan rules and server rules."),
        ("Join 2a-clan", "join_2a-clan.html", "New players", "Play on our server and meet us on Telegram or Discord."),
    ]
    explore_html = "".join(
        f'<a class="link-card" href="{href}">'
        f'<span class="link-card-kicker">{html.escape(kicker)}</span>'
        f'<strong>{html.escape(title)}</strong>'
        f'<span>{html.escape(text)}</span></a>'
        for title, href, kicker, text in explore
    )

    main = f"""
<main id="main">
  <div class="wrap home-wrap">
    <section class="panel welcome-panel">
      <div class="panel-bar panel-bar-center">Welcome</div>
      <div class="panel-body welcome-body">
        <div class="welcome-hero">
          <div class="welcome-main">
            <p class="welcome-kicker">Medal of Honor: Allied Assault &middot; Spearhead &middot; Breakthrough</p>
            <h1 class="welcome-title">Too Anxious? <span>2a-clan</span></h1>
            <p class="welcome-subtitle">Founded in Switzerland &middot; Since 2004</p>
            <div class="welcome-copy">
              <p>Welcome to the official homepage of 2a-clan, one of the best-known clans in MoH:AA!</p>
              <p><strong>={{2A?}}=</strong> may be a mathematically useless sign, but it stands for
              <strong>Too Anxious?</strong> — and for the relentless fighting spirit of this clan.</p>
              <p>2a-clan was founded in 2004 and is active in two games:
              <strong>Spearhead</strong> and <strong>Breakthrough</strong>.</p>
              <p>Here you will find everything about the clan and our partner
              servers. Enjoy your stay — and have fun on our homepage!</p>
            </div>
            <div class="hero-actions">
              <a class="btn btn-primary" href="join_2a-clan.html">Join 2a-clan</a>
              <a class="btn btn-ghost" href="https://discord.gg/MBuYmvv5pk" target="_blank" rel="noopener noreferrer">Join the Discord</a>
            </div>
          </div>
          <aside class="welcome-side" aria-label="2a-clan at a glance">
            <div class="field-dossier">
              <div class="dossier-head">2A Clan</div>
              <div class="welcome-mark" aria-hidden="true">={{2A?}}=</div>
              <p class="welcome-mark-caption">Too Anxious?</p>
              <div class="dossier-rule" aria-hidden="true"></div>
              <div class="stat-grid">{stat_html}</div>
              <p class="dossier-foot">Est. 2004 &middot; Switzerland</p>
            </div>
          </aside>
        </div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-bar panel-bar-center">News</div>
      <div class="panel-body">
        <div class="news-grid">{"".join(news_cards)}</div>
        <div class="panel-more"><a class="text-link" href="news.html">All news <span aria-hidden="true">→</span></a></div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-bar">Explore 2a-clan</div>
      <div class="panel-body">
        <div class="link-grid">{explore_html}</div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-bar">Community</div>
      <div class="panel-body">
        <div class="community-grid">
          <a class="community-card" href="https://discord.gg/MBuYmvv5pk" target="_blank" rel="noopener noreferrer"><span class="community-icon">◈</span><strong>Discord</strong><span>Join the 2A Discord.</span></a>
          <a class="community-card" href="https://t.me/+adOdydKo5gtiYWU0" target="_blank" rel="noopener noreferrer"><span class="community-icon">➤</span><strong>Telegram</strong><span>The 2A &amp; KLM server chat.</span></a>
          <a class="community-card" href="https://www.facebook.com/2Anxious" target="_blank" rel="noopener noreferrer"><span class="community-icon">f</span><strong>Facebook</strong><span>2A on Facebook.</span></a>
        </div>
      </div>
    </section>
  </div>
</main>
"""
    main = scrub_forum_html(main)
    return (BASE
            .replace("%%TITLE%%", "2a-clan · Too Anxious? · Medal of Honor clan since 2004")
            .replace("%%OGTITLE%%", "2a-clan · Too Anxious?")
            .replace("%%DESCRIPTION%%", html.escape(PAGE["home"][3]))
            .replace("%%BODYCLASS%%", "home")
            .replace("%%NAV%%", render_nav("home"))
            .replace("%%MAIN%%", main))


def render_news_page(news: list[dict]) -> str:
    items = []
    for item in news:
        items.append(
            f'<article class="news-post" id="news-{item["id"]}">'
            f'<header class="news-post-head"><p class="news-date">{html.escape(item["date"])}</p>'
            f'<h2>{html.escape(item["title"])}</h2></header>'
            f'<div class="news-body">{item["html"]}</div>'
            f'<footer class="news-post-foot"><span>2a-clan news</span>'
            f'<a href="#news-{item["id"]}">Permalink</a></footer>'
            "</article>"
        )
    body = (
        '<div class="notice notice-info"><strong>2a-clan news.</strong> Latest announcements from the '
        'clan. The community is still reachable on Telegram and Discord.</div>'
        + "".join(items)
    )
    return page("News", "News", PAGE["news"][2], PAGE["news"][3], "news", body, "page news-page")


def append_cta(body: str, links: list[tuple[str, str, str]]) -> str:
    buttons = "".join(
        f'<a class="btn {cls}" href="{href}"'
        + (' target="_blank" rel="noopener noreferrer"' if href.startswith("http") else "")
        + f'>{label}</a>'
        for label, href, cls in links
    )
    return body + f'<div class="cta-row">{buttons}</div>'


# ---------------------------------------------------------------------------
# Legacy website archive
# ---------------------------------------------------------------------------

LEGACY = ROOT / "legacy"
ARCHIVE_DIR = DOCS / "archive"

ARCHIVE_BANNER = (
    '<div role="note" style="background:#1b2a44;color:#fff;'
    'font:13px/1.45 Verdana,Arial,sans-serif;padding:9px 14px;text-align:center;'
    'border-bottom:3px solid #344C74;">'
    '<strong>Archived website.</strong> This is a read-only copy of the original '
    '2a-clan site and contains outdated information. '
    '<a href="../index.html" style="color:#b9d4ff;text-decoration:underline;'
    'white-space:nowrap;">Go to the current site</a>'
    '</div>'
)

ARCHIVE_REDIRECT = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="robots" content="noindex, nofollow">
<meta http-equiv="refresh" content="0; url=archive/index.html">
<link rel="canonical" href="archive/index.html">
<title>Archive · 2a-clan</title>
</head>
<body style="font-family:Verdana,Arial,sans-serif;padding:2rem;">
<p>The archive is now a full copy of the original website.
<a href="archive/index.html">Open the archived old website</a>.</p>
</body>
</html>
"""


SHOUTBOX_WIDGET = """<div id="sbx" style="margin:2px 0;font:11px/1.4 Verdana,Arial,sans-serif;color:#222;">
<button id="sbx-toggle" type="button" style="width:100%;box-sizing:border-box;padding:6px 4px;background:#344C74;color:#fff;border:1px solid #1b2a44;font:bold 11px Verdana,Arial,sans-serif;cursor:pointer;">Shoutbox archive</button>
<div id="sbx-note" style="margin-top:4px;padding:4px;background:#eef2f8;border:1px solid #c6cfdd;">All {total} messages of the old shoutbox (2012&ndash;2026) are kept here. Nothing is loaded until you open it.</div>
<div id="sbx-output" hidden style="margin-top:4px;height:640px;overflow-y:auto;border:1px solid #c6cfdd;background:#fff;"></div>
<div id="sbx-foot" hidden style="margin-top:4px;"><button id="sbx-older" type="button" style="width:100%;box-sizing:border-box;padding:5px 4px;background:#eef2f8;border:1px solid #c6cfdd;font:11px Verdana,Arial,sans-serif;cursor:pointer;">Load older entries</button><div id="sbx-progress" style="margin-top:3px;font-size:10px;color:#555;"></div></div>
<div style="margin-top:4px;font-size:10px;color:#555;">Connection data is not published; a few personal e-mail addresses and dead links were removed.</div>
</div>
<script>
(function () {
  "use strict";
  var toggle = document.getElementById("sbx-toggle");
  if (!toggle) return;
  var output = document.getElementById("sbx-output");
  var foot = document.getElementById("sbx-foot");
  var olderBtn = document.getElementById("sbx-older");
  var progressEl = document.getElementById("sbx-progress");
  var noteEl = document.getElementById("sbx-note");
  var BATCH = 50;
  var MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  var FLAGS = "am,ba,be,ca,ch,cs,cy,de,dk,eg,es,fi,fr,gr,hr,hu,iq,it,kw,lt,nl,pl,pt,ro,sa,se,sk,us".split(",");
  var entries = null, shown = 0, loaded = false;

  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function fmt(iso) {
    var m = /^(\\d{4})-(\\d{2})-(\\d{2}) (\\d{2}):(\\d{2})$/.exec(iso || "");
    if (!m) return esc(iso || "");
    return (+m[3]) + " " + MONTHS[(+m[2]) - 1] + " " + m[1] + " " + m[4] + ":" + m[5];
  }
  function renderOne(e) {
    var code = (e.c || "").toLowerCase();
    if (FLAGS.indexOf(code) === -1) code = "";
    var html = '<div style="padding:4px 5px;border-bottom:1px solid #e2e7ef;">'
      + '<div style="margin-bottom:2px;"><b>' + esc(e.n) + '</b>'
      + (code ? ' <img src="../assets/img/flags/' + code.toUpperCase() + '.gif" width="14" height="10" alt="" style="vertical-align:middle;" onerror="this.parentNode.removeChild(this)">'
              : '')
      + ' <span style="color:#777;">' + fmt(e.t) + '</span></div>'
      + '<div style="white-space:pre-line;overflow-wrap:anywhere;">' + esc(e.m) + '</div>'
      + '</div>';
    return html;
  }
  function progress(total) {
    if (shown >= total) {
      progressEl.textContent = "All " + total + " messages shown.";
      olderBtn.disabled = true;
    } else {
      progressEl.textContent = "Showing " + shown + " of " + total + " messages.";
    }
  }
  function renderOlder() {
    var start = Math.max(0, entries.length - shown - BATCH);
    var end = entries.length - shown;
    var html = "";
    for (var i = end - 1; i >= start; i--) html += renderOne(entries[i]);
    output.insertAdjacentHTML("beforeend", html);
    shown = entries.length - start;
    progress(entries.length);
  }
  toggle.addEventListener("click", function () {
    if (toggle.getAttribute("data-open") === "1") {
      toggle.setAttribute("data-open", "0");
      output.hidden = true;
      foot.hidden = true;
      toggle.textContent = "Shoutbox archive";
      return;
    }
    toggle.setAttribute("data-open", "1");
    toggle.textContent = "Hide shoutbox archive";
    if (loaded) { output.hidden = false; foot.hidden = false; return; }
    noteEl.textContent = "Loading\\u2026";
    fetch("../assets/data/shoutbox.json").then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    }).then(function (data) {
      entries = (data.entries || []).slice();
      if (!entries.length) { noteEl.textContent = "The archive is empty."; return; }
      loaded = true;
      noteEl.hidden = true;
      output.hidden = false;
      foot.hidden = false;
      renderOlder();
    }).catch(function () {
      noteEl.textContent = "The archive could not be loaded. Please try again later.";
    });
  });
  olderBtn.addEventListener("click", function () { if (entries) renderOlder(); });
})();
</script>"""

SHOUTBOX_IFRAME_RE = re.compile(
    r'<div class="forum"><iframe src="//forum\.2a-clan\.com/shoutbox/home\.php"[^>]*>'
    r"</iframe></div>", re.I,
)


def prepare_legacy_page(text: str) -> str:
    """Turn an old-site page into a navigable read-only archive page."""
    def rewrite_link(match: re.Match) -> str:
        quote, url = match.group(1), match.group(2)
        page = None
        prefixes = (
            "?page=",
            "index.php?page=",
            "http://www.2a-clan.com/?page=",
            "http://www.2a-clan.com/index.php?page=",
            "https://www.2a-clan.com/?page=",
            "https://www.2a-clan.com/index.php?page=",
        )
        for prefix in prefixes:
            if url.startswith(prefix):
                page = url[len(prefix):].split("&", 1)[0]
                break
        if page is None:
            return match.group(0)
        target = "index.html" if page == "home" else f"page-{page}.html"
        return f"href={quote}{target}{quote}"

    text = re.sub(r'href=(["\'])([^"\']+)\1', rewrite_link, text)
    # The live shoutbox was an iframe on the old homepage; in the archive it
    # becomes the toggleable shoutbox archive at the same spot.
    text = SHOUTBOX_IFRAME_RE.sub(
        lambda _m: SHOUTBOX_WIDGET.replace(
            "{total}", f"{(data_file('shoutbox').get('count') or 0):,}"
        ),
        text,
    )
    if re.search(r'<meta name="robots"', text, flags=re.I):
        text = re.sub(
            r'<meta name="robots" content="[^"]*"\s*/?>',
            '<meta name="robots" content="noindex, nofollow">',
            text, count=1, flags=re.I,
        )
    else:
        text = re.sub(
            r'</head>', '<meta name="robots" content="noindex, nofollow">\n</head>',
            text, count=1, flags=re.I,
        )
    return re.sub(
        r'(<body[^>]*>)', lambda m: m.group(1) + "\n" + ARCHIVE_BANNER,
        text, count=1, flags=re.I,
    )


def sync_legacy_archive() -> None:
    """Copy the original site into docs/archive and add the archive banner."""
    if ARCHIVE_DIR.exists():
        shutil.rmtree(ARCHIVE_DIR)
    shutil.copytree(LEGACY, ARCHIVE_DIR)
    for page_path in ARCHIVE_DIR.rglob("*.html"):
        text = page_path.read_text(encoding="utf-8", errors="replace")
        page_path.write_text(prepare_legacy_page(text), encoding="utf-8")


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def write_file(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main():
    DOCS.mkdir(parents=True, exist_ok=True)
    news = extract_news()
    members_html, member_count = build_members()

    generated: dict[str, str] = {}

    generated["home"] = render_home(news, member_count)
    generated["news"] = render_news_page(news)

    generated["members"] = page(
        "Official Members", "Members", PAGE["members"][2], PAGE["members"][3],
        "members", members_html,
    )
    generated["tryouts"] = page(
        "Tryouts", "Members", PAGE["tryouts"][2], PAGE["tryouts"][3],
        "tryouts", build_tryouts(),
    )
    generated["roster"] = page(
        "Roster", "Members", PAGE["roster"][2], PAGE["roster"][3],
        "roster", build_roster(),
    )
    generated["imprint"] = page(
        "Imprint", "Legal", PAGE["imprint"][2], PAGE["imprint"][3],
        "imprint", build_imprint(),
    )
    generated["logos"] = page(
        "Logos", "Community", PAGE["logos"][2], PAGE["logos"][3],
        "logos", build_logos(),
    )
    generated["screenshots"] = page(
        "Screenshots", "Community", PAGE["screenshots"][2], PAGE["screenshots"][3],
        "screenshots", build_screenshots(),
    )

    generated["community"] = page(
        "Community", "Community", PAGE["community"][2], PAGE["community"][3],
        "community", build_community(),
    )
    generated["rules"] = page(
        "Rules", "Rules", PAGE["rules"][2], PAGE["rules"][3],
        "rules", build_rules_overview(),
    )
    generated["clan_rules"] = page(
        "Clan Rules", "Rules", PAGE["clan_rules"][2], PAGE["clan_rules"][3],
        "clan_rules", build_clan_rules(),
    )
    generated["history"] = page(
        PAGE["history"][0], "The clan", PAGE["history"][2], PAGE["history"][3],
        "history", build_history(),
    )
    generated["polls"] = page(
        PAGE["polls"][0], "The clan", PAGE["polls"][2], PAGE["polls"][3],
        "polls", build_polls(),
    )
    generated["diary"] = render_diary_redirect()

    # Telegram shortcut: /telegram (and /telegram/) jumps straight to the group.
    write_file(DOCS / "telegram" / "index.html", render_telegram_redirect())

    generic = {
        "clan": (2, ""),
        "strategy": (2, ""),
        "join_2a-clan": (2, ""),
        "paypal": (2, ""),
    }

    for key, (heading_base, notice) in generic.items():
        title, section, subtitle, description = PAGE[key]
        body = build_generic(key, title, heading_base=heading_base, notice=notice)
        # Calls to action.
        if key == "join_2a-clan":
            body = append_cta(body, [
                ("Join the Discord", "https://discord.gg/MBuYmvv5pk", "btn-primary"),
                ("Open Telegram", "https://t.me/+adOdydKo5gtiYWU0", "btn-ghost"),
            ])
        elif key == "paypal":
            body = append_cta(body, [
                ("Donate with PayPal", "https://www.paypal.com/us/cgi-bin/webscr?cmd=_send-money", "btn-primary"),
                ("Contact us", "mailto:info@2a-clan.com", "btn-ghost"),
            ])
        generated[key] = page(title, section, subtitle, description, key, body)

    # Write every page.
    for key, html_text in generated.items():
        write_file(DOCS / FILE_FOR[key], html_text)

    # 404 page.
    not_found = page(
        "Page not found", "404",
        "That page does not exist — but the rest of the clan is here.",
        "The requested page could not be found.",
        "404",
        '<p class="lede">The page you were looking for does not exist.</p>'
        '<div class="link-grid">'
        '<a class="link-card" href="index.html"><span class="link-card-kicker">Start here</span>'
        '<strong>Home</strong><span>Back to the homepage.</span></a>'
        '<a class="link-card" href="news.html"><span class="link-card-kicker">Archive</span>'
        '<strong>News</strong><span>The latest news from the clan.</span></a>'
        '<a class="link-card" href="members.html"><span class="link-card-kicker">Roster</span>'
        '<strong>Members</strong><span>The people behind the tags.</span></a>'
        "</div>",
        "page error-page",
    )
    write_file(DOCS / "404.html", not_found)

    # The old website is the archive, linked from the footer.
    write_file(DOCS / "archive.html", ARCHIVE_REDIRECT)
    sync_legacy_archive()

    # Shoutbox archive data: fetched by assets/js/site.js only when the
    # visitor asks for it on the shoutbox page.
    shoutbox_doc = data_file("shoutbox")
    write_file(
        DOCS / "assets/data/shoutbox.json",
        json.dumps(shoutbox_doc, ensure_ascii=False, separators=(",", ":")) + "\n",
    )

    # GitHub Pages / static hosting helpers.
    write_file(DOCS / ".nojekyll", "")
    write_file(DOCS / "robots.txt", "User-agent: *\nAllow: /\n")

    print(f"Built {len(generated)} pages + 404.html in {DOCS}")
    print(f"Members: {member_count}, news items: {len(news)}")


if __name__ == "__main__":
    main()
