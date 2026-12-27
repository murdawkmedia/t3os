# Unofficial t3os screens for Omarchy

Give Claude Code and Codex their own private screens on your Omarchy computer.
They can open apps and browsers, click, type and take screenshots without
touching your desktop. This is an add-on: it does not replace your system or
erase anything. It is not the full [t3os](https://github.com/pingdotgg/t3os),
which installs Ubuntu on a spare PC.

## Install

Run this in a terminal as your normal user:

```sh
curl -fsSL https://raw.githubusercontent.com/murdawkmedia/t3os/omarchy/omarchy/install | bash
```

It asks before it installs missing Arch packages with sudo, and asks whether you
want automatic updates. Then restart your agent sessions and try:

> Open example.com on your private screen and show me a screenshot.

What the installer does:

- It downloads the latest release of this port and compares its SHA-256.
- It puts tools in `~/.local` and starts a user service for the screens.
- It adds the desktop tools and a Bash hook to Claude Code and Codex. Codex may
  use the desktop tools without asking you each time.
- It turns off Codex's shell snapshots. They would point agents back at your own desktop.

Other Arch systems work too if systemd runs for your user. There you may need to
add `~/.local/bin` to your PATH.

Screens stop agents from getting in each other's way. They are not a security
wall: everything still runs as you. This port has the same [MIT license](../LICENSE) as t3os.

## Update

```sh
t3os-omarchy status
t3os-omarchy update --check
t3os-omarchy update
```

An update waits while any screen is in use. It checks the download, installs it
and takes a picture of a new screen. If anything fails, the old version comes back.

Turn automatic updates on or off with `t3os-omarchy auto on` or
`t3os-omarchy auto off`. They check every hour, because agents can keep a screen
for up to an hour after they finish.

## Remove

```sh
t3os-omarchy remove
```

End your agent sessions first. A screen waits 30 minutes for its session to come
back, and removal stops while one is open. Add `--force` to close the screens now.

Your own agent settings stay, including later changes. The packages stay too, and
so do backups of your settings in `~/.local/share/t3os/backups`. Those can hold
private data. Delete them when you no longer need them.

## How many screens

Each agent session that uses a screen gets its own. The number depends on memory:

| RAM | Screens | Each | All together |
| --- | ---: | ---: | ---: |
| Under 7 GiB | 1 | 1G | 1G |
| 7 to under 14 GiB | 2 | 2G | 4G |
| 14 GiB or more | 4 | 3G | 6G |

So a computer with 4 GB lets one agent at a time use a screen. To choose for
yourself, end the install command with:

```sh
| bash -s -- --screens 2 --memory 1536M
```

You can choose 1 to 40 screens. All screens together can use as much as two full
ones. Updates keep your choice.

When all screens are taken, a new session gets the oldest screen that is waiting
for a closed session. If there is none, it gets the one that has been idle longest,
after at least ten minutes. Otherwise the agent is told that no screen is free.

## Watch an agent work

```sh
t3os-space list
t3os-space view 1
```

The second command shares screen 1 until you press Ctrl+C or close the viewer. Open
`127.0.0.1:5911` in a VNC viewer, for example `vncviewer 127.0.0.1:5911` from the
`tigervnc` package. From another computer, first run the SSH command it prints.
You can watch but not click. There is no password, so other users of this computer
can watch too while you share.

## Tips for agents

Call `screen_info` before you start an app from the shell. Prefer `launch` and
`open_url`: programs started there count toward the screen's memory limit. Shell
commands do not. Programs that only support Wayland cannot open on these screens.
Each screen has its own browser profile, which is deleted with the screen.

## Install without questions

```sh
curl -fsSL https://raw.githubusercontent.com/murdawkmedia/t3os/omarchy/omarchy/install | bash -s -- --yes
```

This accepts the packages and leaves automatic updates as they are, off at first.

## New versions

Every six hours GitHub looks for a new official t3os release. When it is 24 hours
old, it is merged into this port, tested on Ubuntu and Arch, and published. If a
test fails, nothing is published. `v0.0.8-omarchy.2` is the second version of this
port based on t3os v0.0.8.

## Health check

`t3os-doctor` is made for a PC that only agents use. On a normal Omarchy computer
many of its lines say FAIL, for example about disk encryption and Tailscale. That does
not mean the screens are broken: `t3os-omarchy status` tells you about those. To accept
a line on purpose, put a map such as `{"screen.vnc":"On demand only"}` in
`~/.config/t3os/accepted.json`.
