#!/usr/bin/env python3
"""README の更新履歴を書き換える。どれか 1 つでも取得に失敗したら、書き換えずに異常終了する。"""
import html, json, os, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

ZENN = "https://zenn.dev/yoshiki_hidaka/feed"
ENTROPY = "https://entropy-notes.dev/index.xml"
OWNERS = ["radish-miyazaki", "getkeystile"]
TOTAL, PER_KIND, NEW_DAYS = 10, 5, 7
NEW = (' <picture><source media="(prefers-reduced-motion: reduce)" srcset="assets/new.png">'
       '<img src="assets/new.gif" alt="NEW!" align="top"></picture>')
JST = timezone(timedelta(hours=9))
QUERY = """query($login: String!, $after: String) { repositoryOwner(login: $login) {
  repositories(first: 100, after: $after, isFork: false, privacy: PUBLIC, ownerAffiliations: OWNER) {
    pageInfo { hasNextPage endCursor }
    nodes { name releases(first: 5, orderBy: {field: CREATED_AT, direction: DESC}) {
      nodes { name tagName url publishedAt isDraft } } } } } }"""


def fetch(url, data=None, headers={}):
    req = urllib.request.Request(url, data, {"User-Agent": "profile-readme", **headers})
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read()


def feed(url):
    items = [(parsedate_to_datetime(i.findtext("pubDate")), i.findtext("title").strip(), i.findtext("link"))
             for i in ET.fromstring(fetch(url)).iter("item")]
    if not items:
        raise ValueError(f"記事が 1 件もない: {url}")
    return items


def zenn():
    return [(d, "Zenn", t, u) for d, t, u in feed(ZENN)]


def entropy():
    books = {}  # 章は「本の題名 › 章の題名」で並ぶので、本ごとに 1 件へまとめる
    for d, title, url in feed(ENTROPY):
        book, _, chapter = title.partition(" › ")
        url = url.rsplit("/", 1)[0] if chapter else url
        books[book] = max(books.get(book, (d, "Entropy", book, url)), (d, "Entropy", book, url))
    return list(books.values())


def releases():
    found = []
    for login in OWNERS:
        after = None
        while True:
            body = json.dumps({"query": QUERY, "variables": {"login": login, "after": after}}).encode()
            res = json.loads(fetch("https://api.github.com/graphql", body,
                                   {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"]}))
            if res.get("errors"):
                raise ValueError(res["errors"])
            repos = res["data"]["repositoryOwner"]["repositories"]
            for repo in repos["nodes"]:
                for r in repo["releases"]["nodes"]:
                    if not r["isDraft"]:
                        name = r["name"] or r["tagName"]
                        title = name if repo["name"] in name else f'{repo["name"]} {name}'
                        found.append((datetime.fromisoformat(r["publishedAt"].replace("Z", "+00:00")),
                                      "Release", title, r["url"]))
            after = repos["pageInfo"]["endCursor"]
            if not repos["pageInfo"]["hasNextPage"]:
                break
    return found


def main(path):
    rows = sorted((e for kind in (zenn(), entropy(), releases())
                   for e in sorted(kind, reverse=True)[:PER_KIND]), reverse=True)[:TOTAL]
    limit = datetime.now(timezone.utc) - timedelta(days=NEW_DAYS)
    lines = []
    for date, kind, title, url in rows:
        new = NEW if date > limit else ""
        lines.append(f"・{date.astimezone(JST):%Y/%m/%d}　{kind}　"
                     f'<a href="{html.escape(url)}">{html.escape(title)}</a>{new}')
    with open(path, encoding="utf-8") as f:
        before = f.read()
    after, n = re.subn(r"(<!-- 更新履歴ここから -->\n).*?(<!-- 更新履歴ここまで -->)",
                       lambda m: m[1] + "<br>\n".join(lines) + "\n" + m[2], before, flags=re.S)
    if n != 1:
        raise ValueError("README に更新履歴の印がない")
    if after != before:
        with open(path, "w", encoding="utf-8") as f:
            f.write(after)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "README.md")
