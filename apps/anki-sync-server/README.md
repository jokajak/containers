# anki-sync-server

[Anki's own sync server](https://docs.ankiweb.net/sync-server.html), so the Anki apps can sync with a machine you run
instead of AnkiWeb. Anki's docs offer a Dockerfile but no ready image, so this one is compiled from Anki's release tag.

```sh
docker run -d -p 8080:8080 -v anki:/config -e SYNC_USER1=me:a-long-password \
  ghcr.io/jokajak/anki-sync-server:26.11
```

- **Accounts:** `SYNC_USER1` is `user:password` and is required. Add `SYNC_USER2` and so on for more people. The username
  is also that person's folder under `/config`.
- **Data:** `/config` has to be writable by 1000:1000. Run only one server on it at a time.
- **Encryption:** the server speaks plain HTTP on port 8080, so put an HTTPS proxy in front. AnkiMobile needs TLS 1.2 to
  be allowed there.
- **Health:** `/health` answers 200. There is no web page.
- **Version:** keep it at or above the newest Anki app in use. Anki warns that an app newer than the server can stop
  syncing.

The other settings are listed in [Anki's manual](https://docs.ankiweb.net/sync-server.html).
