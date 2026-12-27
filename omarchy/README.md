# Unofficial t3os screens for Omarchy

Give Claude Code and Codex their own private screens on your Omarchy computer.
They can open apps and browsers, click, type and take screenshots without
touching your desktop. This is an add-on: it does not replace your system or
erase anything. It is not the full [t3os](https://github.com/pingdotgg/t3os),
which installs Ubuntu on a spare PC.

Run as your normal user on Arch Linux with a running systemd user manager.

```sh
curl -fsSL https://raw.githubusercontent.com/murdawkmedia/t3os/omarchy/omarchy/install | bash
```

The installer checks the latest fork release against its SHA-256. It asks before
using sudo to install missing Arch packages. Everything else runs as you.
It installs tools under `~/.local`, sets up user services and adds desktop tools
and Bash hooks to Claude Code and Codex. Codex automatically approves desktop
calls. Setup turns off shell snapshots so they cannot restore the login display.
Restart your agent sessions. Put `~/.local/bin` on your PATH if needed.

Screens keep agents from colliding. They all run as you and provide no security
boundary. This unofficial port uses the same [MIT license](../LICENSE) as t3os.

## Update

```sh
t3os-omarchy status
t3os-omarchy update --check
t3os-omarchy update
```

Live screens postpone the update. After checking the checksum,
the updater installs the release, checks the setup, takes a picture of a new
screen and closes it. A failed check restores the old installation. The updater
keeps one previous version.

## Automatic updates

The installer asks whether to enable a daily user timer. It starts off.
Use `t3os-omarchy auto on` or `t3os-omarchy auto off` to change it.
For unattended installation, pipe to `bash -s -- --yes`. This accepts package
installation and leaves the timer setting alone.

## Remove

Close your screens, then run `t3os-omarchy remove`. Removal keeps later edits
and timestamped settings backups under `~/.local/share/t3os/backups`. Keep
these private and in place until removal. Packages stay installed.

## Limits

| RAM | Screens | Each | Total |
| --- | ---: | ---: | ---: |
| Under 7 GiB | 1 | 1G | 1G |
| 7 to under 14 GiB | 2 | 2G | 4G |
| 14 GiB or more | 4 | 3G | 6G |

To choose limits, end the install command with `| bash -s -- --screens 2 --memory 1536M`.
From a checkout use `omarchy/setup --screens 2 --memory 1536M`. Choose 1 to 40
screens and a per-screen size in M or G. The total allows two full screens
or one if you chose one. Reinstalls and updates keep these choices.

Each screen has 512 MiB swap and 1,024 tasks. Together they have CPU weight 20.
Use the desktop `launch` tool to run programs inside the slice. Shell commands
stay in the calling agent's slice.

Up to three disconnected screens wait 30 minutes for their sessions to resume.
They count toward the limit. At capacity, a new session closes the oldest
waiting screen first. Otherwise it can take the screen that has gone longest
without a desktop tool call, after at least ten minutes. Shell commands do
not reset that timer. If no screen qualifies, the request fails.

## How releases are chosen

Every six hours the fork checks the latest stable t3os release. After 24 hours it
merges that tag into the port, keeping the fork's workflows. A conflict or
failed Ubuntu or Arch test stops publication. A release such as
`v0.0.8-omarchy.2` is the second port release for that upstream version.

## Use a screen

Ask the agent to call `screen_info` before launching a GUI app. Use `open_url`
for a fresh Chromium profile that disappears with the screen. The desktop tools
tile windows when listing or capturing them. Click a window before typing.

## Watch

Run `t3os-space list`, then `t3os-space view 1` for screen 1. On your computer,
run the printed SSH command with your login and host, then open the printed
address in a VNC viewer. Only viewing starts a listener. It is read-only and
bound to 127.0.0.1 without a password, so other local users can watch too.
Disconnect the viewer or press Ctrl+C to stop sharing.

`t3os-doctor --json` also checks features of the full Ubuntu system. To record
an intentional exception, put a map such as `{"screen.vnc":"On demand only"}`
in `~/.config/t3os/accepted.json`. Shared reports omit reasons.
