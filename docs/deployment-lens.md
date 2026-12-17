# Artha Lens deployment wiring
* Vercel: project root `Admin-Dash-Board/Admin-Dash-Board`; Vite output is `dist/public`. The SPA rewrite enables direct navigation to frontend routes. Set the public, build-time `VITE_ARTHA_API_URL` to the verified HTTPS API origin and rebuild. It is not a place for secrets; local development defaults to localhost.
* Render candidate: repository root, install `requirements.txt`, start `uvicorn backend.api:app --host 0.0.0.0 --port "$PORT"`. Validate `/health` and real API responses from Vercel with a synthetic dataset before any public release.
* Full public deployment remains blocked. Upload currently replaces the shared SQLite data, while the existing frontend login does not enforce backend dataset ownership. Configure explicit authenticated upload and dataset isolation (or remove uploads and enforce a read-only synthetic demo on the server). Restrict CORS to the intended frontend origin; CORS is not an auth control. Do not use the Render default ephemeral disk for user data. Startup reseeds the table; review initialization and persistence before accepting writes. Some advanced Lens sections call an absent `/analysis` route, and the backend provider paths are not covered by this wiring change.
* References: https://vercel.com/docs/frameworks/frontend/vite and https://render.com/docs/deploy-fastapi.

## Dataset release gate

Leave `ARTHA_DATASET_MODE` unset on Render. The API exposes only its liveness endpoint and does not seed or serve the dataset. No hosted dataset mode is available.

Use disposable development data on a trusted machine only:

```sh
ARTHA_DATASET_MODE=local-development uvicorn backend.api:app --host 127.0.0.1 --no-proxy-headers --port 8000
```

Do not put local-development mode behind a proxy, tunnel, or hosted service. It offers no authorization or dataset ownership and may reseed at startup.
