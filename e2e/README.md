# e2e

End-to-end flows against the live Spotify web player API, run by hand when a change needs them. They need network
access and cost about 400 requests, most of them the player's script chunks. The public flows need no login. The
signed-in flows run only with `--session-cookie-file`. `BACKEND-API.md`
(Verification) says when a run is due.

- One flow is one journey through `CatalogueService`, start to finish, named `<journey>_flow.py`. No file per method
  or operation.
- A flow asserts facts about catalogue entries that do not move (an album's track count, a track's first artist) and
  shapes for the ones that do (a playlist's items).
- `session_flow.py` is the one flow that reaches below the service: it replaces the held session with a rejected
  token, a stale query hash and credentials about to expire, because Spotify produces those only after an hour or a
  player release.
- The signed-in flows change a real account and put it back: `library_flow.py` likes and unlikes one track,
  `playlist_editing_flow.py` creates one playlist named `spotify-web-player-api e2e` and deletes it, and first deletes
  any playlist of that name an interrupted run left behind. `player_flow.py`
  plays one track, seeks and pauses, and only when a device is already playing; otherwise it prints `SKIP`.
- Shared code lives in modules named by concern (`flow_report.py`, `eventually.py`), never copied between flows.
- A read after a write goes through `read_until`: Spotify's reads can lag a change by a few seconds.
- Each check prints one `PASS` or `FAIL` line. The exit code is 0 only when every check passed.
- A flow is never a CI or hook gate: it depends on Spotify answering.
- Do not loop the suite. A dozen runs in an hour were followed by 500s on public queries and by stale and partial
  answers after writes. One run per change is enough.

```sh
cd e2e
uv sync
uv run python run_flows.py
uv run python run_flows.py --session-cookie-file ~/.spotify-cookie
```

Keep run output outside the repository.
