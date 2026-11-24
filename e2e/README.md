# e2e

End-to-end flows against the live Spotify web player API, run by hand when a change needs them. They need network
access and no login, and cost about 190 requests, most of them the player's script chunks. `BACKEND-API.md`
(Verification) says when a run is due.

- One flow is one journey through `CatalogueService`, start to finish, named `<journey>_flow.py`. No file per method
  or operation.
- A flow asserts facts about catalogue entries that do not move (an album's track count, a track's first artist) and
  shapes for the ones that do (a playlist's items).
- `session_flow.py` is the one flow that reaches below the service: it replaces the held session with a rejected
  token, a stale query hash and credentials about to expire, because Spotify produces those only after an hour or a
  player release.
- Shared code lives in modules named by concern (`flow_report.py`), never copied between flows.
- Each check prints one `PASS` or `FAIL` line. The exit code is 0 only when every check passed.
- A flow is never a CI or hook gate: it depends on Spotify answering.

```sh
cd e2e
uv sync
uv run python run_flows.py
```

Keep run output outside the repository.
