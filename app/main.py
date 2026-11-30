"""BRF Syrsan admin — FastAPI app: /api routers + static web/ SPA on one port (default 8651)."""
import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from . import db
from . import door as door_gate
from .r_units import router as units_router
from .r_members import router as members_router
from .r_tx import router as tx_router
from .r_kalkyl import router as kalkyl_router
from .r_redovisning import router as redovisning_router
from .r_import import router as import_router
from .r_granskning import router as granskning_router

app = FastAPI(title="BRF Syrsan admin")
door_gate.install(app)  # env SYRSAN_DOOR_TOKEN: SET = gated (SPA+api+exports), UNSET = open

# MC 2034.2 parity — door UNARMED (SYRSAN_DOOR_TOKEN unset) = public demo posture:
# mutations are world-reachable, so throttle them per visitor. Door ARMED = mutations
# behind auth; the board's bulk work must not be throttled, so no guard is installed.
if not door_gate.door_token():
    from .demo_guard import DemoWriteGuard
    app.add_middleware(DemoWriteGuard)


class NoStoreApi(BaseHTTPMiddleware):
    """MC 12963: alla /api-svar får Cache-Control: no-store — efter en dataimport läste
    web/js/years.js en gammal HTTP-cache-kopia av /api/bokslut (bokslutsår 2018 syntes
    inte). Substrangtestet körs mot request.url.path eftersom appen kan köras bakom
    /syrsan-prefix: path inkluderar då root_path, så "/api/" träffas oavsett prefix.
    Statiska assets (monterade på "/") röras inte."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if "/api/" in request.url.path:
            response.headers["Cache-Control"] = "no-store"
        return response


# Installeras efter DoorGate/DemoWriteGuard = längst ut i stacken: ser det finala svaret.
app.add_middleware(NoStoreApi)
for r in (units_router, members_router, tx_router, kalkyl_router, redovisning_router,
          import_router, granskning_router):
    app.include_router(r)

_WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
if os.path.isdir(_WEB):  # FRONTEND-owned; mount when present (same port, same process)
    app.mount("/", StaticFiles(directory=_WEB, html=True), name="web")


@app.on_event("startup")
def _init_db():
    db.get_conn().close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8651")))
