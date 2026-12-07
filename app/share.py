"""The page a phone shows after it shares a picture."""

from html import escape


def share_message(result: dict) -> str:
    kind = result.get("kind") or "picture"
    count = result.get("fact_count")
    if count is None:
        count = len(result.get("facts") or [])
    title = result.get("title") or "Picture"
    if result.get("kind") == "photo" and not count:
        return f"{title} was saved. No text was found in it."
    noun = "field" if count == 1 else "fields"
    return f"Read {count} {noun} from {title}, filed as a {kind}."


def share_page(message: str, *, ok: bool, capture_id: int | None = None) -> str:
    title = "Pictures" if ok else "Pictures couldn't read that"
    link = ""
    if capture_id:
        link = f'<p><a href="/#picture/{capture_id}">Open what was read</a></p>'
    tone = "#1f7a45" if ok else "#b42318"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    body {{ margin: 0; padding: 24px; background: #e8eef6; color: #1c2430; font: 17px/1.4 system-ui, sans-serif; }}
    main {{ max-width: 32rem; margin: 0 auto; background: #fffdf8; border-radius: 18px; padding: 20px; }}
    h1 {{ margin: 0 0 12px; font-size: 1.4rem; }}
    p {{ margin: 0 0 12px; }}
    a {{ color: #1d4e89; font-weight: 700; }}
    .result {{ color: {tone}; font-weight: 700; }}
  </style>
</head>
<body>
  <main>
    <h1>Pictures</h1>
    <p class="result">{escape(message)}</p>
    {link}
  </main>
</body>
</html>
"""
