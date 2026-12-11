"""Judge the KGW42N release check by stage, from the checker's own log messages.

app:   the checker's activity started on the watch
feed:  what the Releases request came to. An empty list over a verified connection is
       "http-200-empty". "http-200-candidate" means that one is published, installed or not.
trust: which certificate path the accepted connection used

Whether a release tag is signed is not part of this: the watch never checks that. It is
verified on a PC by verify-w1-release.py.
"""
import re

TERMINAL = {
    "terminal empty-feed": "http-200-empty",
    "terminal no-matching-release": "http-200-no-match",
    "terminal release-found": "http-200-candidate",
    "terminal tls": "failed-tls",
    "terminal feed": "failed-invalid-feed",
}


def judge(messages):
    """messages: the text after the ActvUpdates tag, oldest first, of one run of the checker."""
    result = {"app": "unobserved", "feed": "unobserved", "trust": "none"}
    verified = None
    for message in messages:
        if re.match(r"(?:stock|fallback) request start$|activity (?:focus|result) ", message):
            result["app"] = "started"
        match = re.match(r"(stock|fallback) HTTP 200 feed verified$", message)
        if match:
            verified = match[1]
        if re.match(r"(?:stock|fallback) request start$", message):
            result.update(feed="pending", trust="none")
            verified = None
        if not message.startswith("terminal "):
            continue
        feed = TERMINAL.get(message)
        if feed is None:
            match = re.match(r"terminal io ((?:dns|tcp|tls|http|request) [a-z-]+)$", message)
            feed = "failed-" + match[1].replace(" ", "-") if match else "failed-unknown"
        if feed.startswith("http-200") and verified is None:
            feed = "unobserved"          # a result without the request it came from
        result.update(feed=feed, trust=verified or "none")
    return result
