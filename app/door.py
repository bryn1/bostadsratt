"""Door-gate: minimal access door for public serving (BRIEF-doorgate.md, MC 12918).

env `SYRSAN_DOOR_TOKEN` SET  → EVERY request (static SPA + /api/** + exports) must carry
cookie `syrsan_door` == token (hmac.compare_digest), else a minimal Swedish door page
(status 401, "Syrsadmin – åtkomstkrav"). The page POSTs (relative `./door`, so it works
under a /syrsan/ path prefix) back to this middleware; correct token → 303 redirect to
relative `./` + Set-Cookie (HttpOnly, SameSite=Lax, Path=/, no expiry); wrong token →
401 page again with "Felaktigt lösenord". The POST door itself is exempt from the gate.
env UNSET → app fully open (local/LAN dev mode, today's behavior). The token is never
echoed in any body or log line. `server.py` fail-closes the process on PUBLISH_MODE=1.
"""
import hmac
import os

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import HTMLResponse, RedirectResponse

COOKIE = "syrsan_door"
TOKEN_ENV = "SYRSAN_DOOR_TOKEN"
DOOR_SEGMENT = "door"  # POST .../door is the login endpoint (relative form action)

_PAGE = """<!doctype html>
<html lang="sv">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Syrsadmin – åtkomstkrav</title>
<style>
 body{{font-family:system-ui,sans-serif;background:#f5f4f0;color:#1c1b18;
      display:grid;place-items:center;min-height:100vh;margin:0}}
 main{{background:#fff;padding:2rem;border-radius:8px;max-width:22rem;width:90%}}
 h1{{font-size:1.25rem;margin:0 0 1rem}}
 label{{display:block;font-size:.9rem;margin-bottom:.35rem}}
 input{{width:100%;padding:.5rem;box-sizing:border-box;border:1px solid #b7b3a8;
       border-radius:4px}}
 button{{margin-top:.9rem;width:100%;padding:.55rem;background:#1c1b18;color:#fff;
        border:0;border-radius:4px;cursor:pointer}}
 .fel{{color:#a1260f;font-size:.9rem;margin:0 0 .75rem}}
</style>
<main>
 <h1>Syrsadmin – åtkomstkrav</h1>
 {fel}<form method="post" action="./door">
 <label for="password">Lösenord</label>
 <input id="password" name="password" type="password" autocomplete="current-password" autofocus>
 <button type="submit">Logga in</button>
</form>
</main>
</html>"""


def door_token() -> str:
    """Current door token, read per request (env unset/empty → '' = app open)."""
    return os.environ.get(TOKEN_ENV, "")


def _matches(candidate: str, token: str) -> bool:
    """Constant-time compare; bytes so non-ASCII tokens cannot raise."""
    return hmac.compare_digest(candidate.encode("utf-8", "surrogateescape"),
                               token.encode("utf-8"))


def door_page(felaktigt: bool = False) -> HTMLResponse:
    """The 401 door page. NEVER contains the token or the submitted guess."""
    fel = '<p class="fel">Felaktigt lösenord</p>\n ' if felaktigt else ""
    return HTMLResponse(_PAGE.format(fel=fel), status_code=401)


class DoorGate(BaseHTTPMiddleware):
    """Gates every route + the static mount. Unset token = pass-through (dev mode)."""

    async def dispatch(self, request, call_next):
        token = door_token()
        if not token:
            return await call_next(request)
        # Exempt login POST (works under any path prefix via relative action="./door").
        if (request.method == "POST"
                and request.url.path.rstrip("/").rsplit("/", 1)[-1] == DOOR_SEGMENT):
            guess = str((await request.form()).get("password", "") or "")
            if _matches(guess, token):
                resp = RedirectResponse(url="./", status_code=303)
                resp.set_cookie(COOKIE, token, path="/", httponly=True, samesite="lax")
                return resp
            return door_page(felaktigt=True)
        if _matches(request.cookies.get(COOKIE, ""), token):
            return await call_next(request)
        return door_page()


def install(app) -> None:
    """Wire-in from app/main.py (import time, before serving). Gate covers everything."""
    app.add_middleware(DoorGate)
