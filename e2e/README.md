# e2e

End-to-end flows against the live Spotify web player API, run by hand when a change needs them. They need network
access and cost about 400 requests, most of them the player's script chunks. The public flows need no login. The
signed-in flows run only with `--session-cookie-file`. [ARCHITECTURE.md](../ARCHITECTURE.md#checks) says
when a run is due.

- Every flow is a function in `run_flows.py`, and one flow is one journey through the services, start to finish.
  No flow per method or operation.
- A flow asserts facts about catalogue entries that do not move (an album's track count, a track's first artist) and
  shapes for the ones that do (a playlist's items).
- `run_session_flow` is the one flow that reaches below the service: it replaces the held session with a rejected
  token, a stale query hash and credentials about to expire, because Spotify produces those only after an hour or a
  player release.
- The signed-in flows change a real account. `run_library_flow` skips a track the account already likes and removes
  its own test like in a `finally` block. `run_playlist_editing_flow` removes only the playlist URI it created during
  that run. A playlist left by an interrupted run stays in the account. `run_player_flow` changes the track, seeks
  and pauses on a device that is already playing. It skips this check when no device is playing.
- A read after a write goes through `read_until`: Spotify's reads can lag a change by a few seconds.
- Each check prints one `PASS` or `FAIL` line. The exit code is 0 only when every check passed.
- CI runs `test_run_flows.py` with local fakes to check cleanup after errors. Live flows stay out of CI.
- Do not loop the suite. A dozen runs in an hour were followed by 500s on public queries and by stale and partial
  answers after writes. One run per change is enough.

```sh
cd e2e
uv sync
uv run python run_flows.py
uv run python run_flows.py --session-cookie-file ~/.spotify-cookie
```

Keep run output outside the repository.
