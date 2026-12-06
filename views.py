from html import escape


def shell(title, body, user=None):
    nav = ""
    if user:
        admin = '<a href="/moderation">Moderation</a>' if user["role"] == "admin" else ""
        nav = f'''<nav><a href="/">Dashboard</a>{admin}<span>{escape(user["name"])}</span>
        <form action="/logout" method="post">{token(user)}<button class="link">Sign out</button></form></nav>'''
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{escape(title)} · Kudos</title><link rel="stylesheet" href="/style.css"></head>
    <body><header><a class="brand" href="/"><b aria-hidden="true">✳</b> Kudos</a>{nav}</header>
    <main>{body}</main></body></html>'''


def token(user):
    return f'<input type="hidden" name="csrf" value="{escape(user["csrf"])}">'


def alert(message):
    return f'<p role="alert" class="error">{escape(message)}</p>' if message else ""


def login(error=""):
    return shell("Sign in", f'''<section class="login"><p class="eyebrow">Employee portal</p>
    <h1>Sign in</h1>{alert(error)}<form method="post" action="/login" class="stack">
    <label>Username<input name="login" autocomplete="username" required></label>
    <label>Password<input type="password" name="password" autocomplete="current-password" required></label>
    <button>Sign in</button></form></section>''')


def post(item, controls=""):
    first = escape(item["sender"][:1].upper())
    return f'''<article class="post"><div class="posthead"><span class="avatar" aria-hidden="true">{first}</span>
    <div><strong>{escape(item["sender"])}</strong> <span>thanked</span> <strong>{escape(item["recipient"])}</strong>
    <time datetime="{escape(item["created_at"].replace(" ", "T"))}Z">{escape(item["created_at"][:16])} UTC</time></div></div>
    <p class="message">{escape(item["message"])}</p>{controls}</article>'''


def dashboard(user, people, feed, error="", recipient="", message=""):
    options = ['<option value="">Select a colleague</option>']
    for person in people:
        selected = " selected" if str(person["id"]) == recipient else ""
        options.append(f'<option value="{person["id"]}"{selected}>{escape(person["name"])}</option>')
    cards = "".join(post(item) for item in feed) or '<p class="empty">Your team’s first thank-you will appear here.</p>'
    body = f'''<p class="eyebrow">Employee portal</p><h1>Team recognition</h1><div class="columns">
    <section class="compose"><h2>Give kudos</h2>{alert(error)}
    <form class="stack" action="/kudos" method="post">{token(user)}
    <label>Colleague<select name="recipient" required>{"".join(options)}</select></label>
    <label>Message<textarea name="message" rows="5" required maxlength="280"
    placeholder="What did they do that made a difference?">{escape(message)}</textarea></label>
    <small>Up to 280 characters · Visible to your team</small><button>Send kudos</button></form></section>
    <section class="feed"><h2>Team feed</h2>{cards}</section></div>'''
    return shell("Team recognition", body, user)


def moderation(user, items):
    cards = []
    for item in items:
        base = f'/moderation/{item["id"]}'
        hide = (f'<form method="post" action="{base}/hide">{token(user)}'
                '<button class="small">Hide</button></form>') if item["is_visible"] else ""
        state = "Visible" if item["is_visible"] else "Hidden"
        controls = f'<div class="actions"><span>{state}</span>{hide}<a href="{base}/delete">Delete</a></div>'
        cards.append(post(item, controls))
    return shell("Moderation", '<section class="narrow"><p class="eyebrow">Administrator</p><h1>Moderation</h1>'
                 + ("".join(cards) or '<p class="empty">No messages to review.</p>') + '</section>', user)


def confirm_delete(user, item):
    return shell("Delete kudos", f'''<section class="narrow"><h1>Delete this kudos?</h1>
    {post(item)}<p>This message will be permanently removed.</p>
    <div class="actions"><form method="post" action="/moderation/{item["id"]}/delete">
    {token(user)}<input name="confirm" type="hidden" value="delete">
    <button class="danger">Delete permanently</button></form><a href="/moderation">Cancel</a></div></section>''', user)
