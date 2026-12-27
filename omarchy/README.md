# Private agent screens on Omarchy

This unofficial port brings the desktop tools and doctor from t3os by T3 Tools to
an existing Arch installation, including a headless one. The [MIT license](../LICENSE)
is unchanged. Screens keep agents from colliding. They provide no security boundary
because the agents and their apps all run as the same user.

## Install

Use Python 3.13+, Bash and a running systemd user manager. You need Xvfb,
x11vnc, xdotool, ImageMagick (import), xprop, xdpyinfo and Chromium.
From the checkout, run as your normal user:

```sh
omarchy/setup --check
omarchy/setup
omarchy/setup --check
```

Setup names missing Arch packages. It copies files under `~/.local` and
`~/.config/systemd/user` and enables only `t3os-spaced.service`. The launcher
and desktop MCP registrations set `T3OS_OMARCHY=1`. It adds the desktop server
and Bash hooks to Claude Code and Codex. Codex approves calls to this server
automatically. Shell snapshots are disabled so they cannot restore the login
display over the agent's display. Restart your agent sessions after setup.

Ask the agent to call `screen_info` before launching a GUI app. Use `open_url`
for a fresh Chromium profile that disappears with the screen. The desktop tools
tile windows when listing or capturing them. Click a window before typing.

## Watch

Run `t3os-space list`, then `t3os-space view 1` for screen 1. On your computer,
run the printed SSH command with your login and host, then open the printed
address in a VNC viewer. Only viewing starts a listener. It is read-only and
bound to 127.0.0.1 without a password, so other local users can watch too.
Disconnect the viewer or press Ctrl+C to stop sharing.

## Limits and removal

Up to four 1440×900 screens run without a window manager. When an agent
disconnects, up to three screens can wait 30 minutes for their sessions to
resume. They count toward the four. At capacity, a new session closes the
oldest waiting screen first. If all four are connected, it closes the one
that has gone longest without a desktop tool call, provided at least ten
minutes have passed. Shell commands do not reset that timer. If no screen
qualifies, the request fails.

Each slice allows
3 GiB RAM, 512 MiB swap and 1,024 tasks. Together they have a
6 GiB cap and CPU weight 20. Use the desktop `launch` tool
to run programs inside the slice. Shell commands stay in the calling agent's slice.

`t3os-doctor --json` also checks features of the full Ubuntu system. To record
an intentional exception, put a map such as `{"screen.vnc":"On demand only"}`
in `~/.config/t3os/accepted.json`. Shared reports omit reasons.

Close active screens before reinstalling or running `omarchy/setup --remove`.
Adding `--force` allows closing live apps. Removal keeps later user edits and
timestamped settings backups under `~/.local/share/t3os/backups`. Keep these
private and in place until removal.
