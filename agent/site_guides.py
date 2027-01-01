"""Select the local skill references using the current draft's actual inputs."""
from pathlib import Path
from urllib.parse import urlsplit

SKILL = Path(__file__).with_name("skills") / "site-guides"
DEMO_HOSTS = ("vercel.app", "netlify.app", "pages.dev", "github.io", "onrender.com", "fly.dev")


def select(links, *, readme=False, demo=""):
    guides = ["linkedin"]
    if readme:
        guides.append("github")
    for url in links:
        try:
            parts = urlsplit(url)
            host = (parts.hostname or "").lower().rstrip(".")
        except ValueError:
            continue
        if parts.scheme not in {"https", "http"} or not host:
            continue
        if host in {"github.com", "www.github.com", "raw.githubusercontent.com"}:
            key = "github"
        elif host == "linkedin.com" or host.endswith(".linkedin.com"):
            key = "linkedin"
        elif host in {"coursera.org", "www.coursera.org", "udemy.com", "www.udemy.com", "credly.com", "www.credly.com"}:
            key = "credential"
        elif host == "devpost.com" or host.endswith(".devpost.com") or host in {"kaggle.com", "www.kaggle.com"}:
            key = "competition"
        elif url == demo or any(host == d or host.endswith("." + d) for d in DEMO_HOSTS):
            key = "deployment"
        else:
            key = "external"
        if key not in guides:
            guides.append(key)
    return guides


def prompt(keys):
    # The router supplies the references, so the model needs only the shared guidance.
    body = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[2]
    shared = body.partition("## Guide selection")[0].strip()
    guides = [(SKILL / "references" / f"{key}.md").read_text(encoding="utf-8").strip() for key in keys]
    return "\n\n".join([shared, *guides])
