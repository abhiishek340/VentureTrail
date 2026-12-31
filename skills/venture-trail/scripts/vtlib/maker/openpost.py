"""Read one public post from Bluesky, Mastodon or Hacker News through their open interfaces. No login, no cookies, no page scraping.

The addresses and the shape of the answer come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/social-fetch/references/strategies.md, skills/social-fetch/references/output-schema.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: written as code. The ways that need someone's session, a scraper or a paid service are left out.
"""
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

from .books import strip
from ..values import require

CLOSED = {"x.com": "X", "twitter.com": "X", "linkedin.com": "LinkedIn", "instagram.com": "Instagram", "tiktok.com": "TikTok", "threads.net": "Threads", "threads.com": "Threads", "facebook.com": "Facebook", "reddit.com": "Reddit"}


class _Same(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        same = urllib.parse.urlsplit(newurl)[:2] == urllib.parse.urlsplit(req.full_url)[:2]
        return super().redirect_request(req, fp, code, msg, headers, newurl) if same else None


def public(host):
    """Refuse names that lead into the own network."""
    try:
        found = {ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except OSError:
        raise ValueError(f"{host} could not be found") from None
    require(found and all(a.is_global for a in found), f"{host} is not on the public internet")


def get(url, opener=None):
    ask = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "venturetrail"})
    host = urllib.parse.urlsplit(url).hostname
    try:
        with (opener or urllib.request.build_opener(_Same)).open(ask, timeout=20) as answer:
            raw = answer.read(5_000_001)
        require(len(raw) <= 5_000_000, f"{host} sent too much")
        return json.loads(raw)
    except urllib.error.HTTPError as error:
        raise ValueError({404: "There is no such public post", 401: "This post is not public", 403: "This post is not public", 429: f"{host} wants fewer requests. Try again later"}.get(error.code, f"{host} answered {error.code}")) from None
    except json.JSONDecodeError:
        raise ValueError(f"{host} did not answer as this kind of site does") from None
    except OSError as error:
        raise ValueError(f"{host} could not be reached: {error}") from None


def shape(platform, url, **known):
    """The same fields for every site. What a site does not say stays None, which is not zero."""
    return dict(dict(platform=platform, url=url, author=None, name=None, posted_at=None, text="", likes=None, reposts=None, replies=None, links=[], thread=[]), **known)


def bluesky(who, key, url, ask):
    base = "https://public.api.bsky.app/xrpc/"
    did = who if who.startswith("did:") else ask(base+"com.atproto.identity.resolveHandle?"+urllib.parse.urlencode(dict(handle=who)))["did"]
    found = ask(base+"app.bsky.feed.getPostThread?"+urllib.parse.urlencode(dict(uri=f"at://{did}/app.bsky.feed.post/{key}", depth=6, parentHeight=0)))["thread"]
    require("post" in found, "This post was removed or is not public")

    def one(p):
        return p["record"].get("text", "")
    post, said = found["post"], []
    replies = found.get("replies") or []
    while True:  # The writer's own answers are the rest of the thread.
        own = next((r for r in replies if r.get("post", {}).get("author", {}).get("did") == post["author"]["did"]), None)
        if not own:
            break
        said.append(one(own["post"]))
        replies = own.get("replies") or []
    links = [f["uri"] for facet in post["record"].get("facets") or () for f in facet.get("features") or () if f.get("uri")]
    return shape("Bluesky", url, author=post["author"].get("handle"), name=post["author"].get("displayName"), posted_at=post["record"].get("createdAt"), text=one(post), likes=post.get("likeCount"), reposts=post.get("repostCount"),
                 replies=post.get("replyCount"), links=links, thread=said)


def mastodon(host, key, url, ask):
    p = ask(f"https://{host}/api/v1/statuses/{key}")
    require(isinstance(p, dict) and "content" in p, f"{host} did not answer as a Mastodon server does")
    return shape("Mastodon", p.get("url") or url, author=p["account"].get("acct"), name=p["account"].get("display_name"), posted_at=p.get("created_at"), text=strip(p["content"])[0], likes=p.get("favourites_count"),
                 reposts=p.get("reblogs_count"), replies=p.get("replies_count"), links=re.findall(r'href="(https?://[^"]+)"(?![^>]*class="[^"]*(?:mention|hashtag))', p["content"]))


def hacker_news(key, url, ask, most=30):
    p = ask(f"https://hn.algolia.com/api/v1/items/{key}")

    def answers(kids, depth=0):
        for k in kids or ():
            if k.get("text"):
                yield "  "*depth+f"{k.get('author')}: {strip(k['text'])[0]}"
                if depth < 1:
                    yield from answers(k.get("children"), depth+1)
    text = "\n\n".join(x for x in (p.get("title"), strip(p["text"])[0] if p.get("text") else None) if x)
    return shape("Hacker News", url, author=p.get("author"), posted_at=p.get("created_at"), text=text, likes=p.get("points"), links=[p["url"]] if p.get("url") else [], thread=[a for a, _ in zip(answers(p.get("children")), range(most))])


def read(url, ask=get, check=public):
    """One post in one shape. Says plainly which sites cannot be read without an account."""
    parts = urllib.parse.urlsplit(url.strip())
    require(parts.scheme == "https" and parts.hostname and parts.port in (None, 443) and not parts.username, "Give the https address of one post")
    host = parts.hostname.lower()
    host = host[4:] if host.startswith("www.") else host
    shut = next((n for d, n in CLOSED.items() if host == d or host.endswith("."+d)), None)
    require(not shut, f"{shut} does not let programs read posts without an account. Copy the text yourself and add it with `import`")
    try:
        found = re.fullmatch(r"/profile/([\w.:-]+)/post/(\w+)/?", parts.path)
        if host == "bsky.app" and found:
            return bluesky(found[1], found[2], url, ask)
        if host == "news.ycombinator.com":
            key = urllib.parse.parse_qs(parts.query).get("id", [""])[0]
            require(key.isdigit(), "Give the address of one item, with its id")
            return hacker_news(key, url, ask)
        found = re.fullmatch(r"/(?:@[\w.@-]+|users/[\w.-]+/statuses|web/statuses)/(\d+)/?", parts.path)
        require(found, "This is not the address of a post on Bluesky, Mastodon or Hacker News")
        check(host)
        return mastodon(host, found[1], url, ask)
    except (KeyError, TypeError, AttributeError):
        raise ValueError(f"{host} sent an answer of another shape than expected") from None


def markdown(p):
    """The post as a note that says where it came from."""
    numbers = ", ".join(f"{p[k]} {k}" for k in ("likes", "reposts", "replies") if p[k] is not None)
    head = f"# {p['platform']} post by {p['name'] or p['author'] or 'unknown'}\n\nSource: {p['url']}\nPosted: {p['posted_at'] or 'unknown'}\n"+(f"Numbers when read: {numbers}\n" if numbers else "")
    return head+"\n"+p["text"].strip()+"\n"+("\nLinks: "+" ".join(p["links"])+"\n" if p["links"] else "")+("\n## Thread and answers\n\n"+"\n\n".join(p["thread"])+"\n" if p["thread"] else "")
