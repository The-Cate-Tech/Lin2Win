# Security

Lin2Win erases drives, so a bug that could make it write to the wrong one, or skip a check, is a
security problem.

## Reporting

Please report it privately through
[GitHub's private vulnerability reporting](https://github.com/The-Cate-Tech/Lin2Win/security/advisories/new),
not in a public issue. Say what happens, on which distro and version, and how to make it happen.
You'll get an answer within a week, and credit in the fix's release notes unless you'd rather not.

## What counts

- Lin2Win offering, or writing to, a drive it should hide (an internal disk, one holding the
  running system), or writing after the drive changed.
- An image changed on its way to the USB, or a verify that passes when the USB doesn't match.
- Anything that lets an image, a file name or a drive label run code or reach outside the stick.
- Downloads that don't match `SHA256SUMS`, or a build that pulls an unpinned input.

## How this is checked

**Every week**, an automatic scan looks for leaked secrets (gitleaks, the whole git
history) and dependencies with known vulnerabilities (pip-audit).
The results are public under [Actions](https://github.com/The-Cate-Tech/Lin2Win/actions/workflows/security-scan.yml).

**Every release** comes with `SHA256SUMS`, so you can check that your download arrived intact.

**Last review: 22 December 2026.**

- Source: the whole git history was searched for secrets and for the published markers of
  LeaderboardCoup, the fake AI agent skills campaign reported that week. None found.
- Release files: the AppImage, and the RPM and .deb where there is one, were
  compared with the published checksums, then unpacked and searched for the same markers.
  All matched, and none had markers.
- Dependencies: no known vulnerabilities.

This was not an antivirus scan, and it did not cover older releases or Flatpak contents. No scan
catches everything, so reports are welcome.

## Supported versions

Only the newest release gets fixes. Lin2Win never runs as root itself; privileged steps go
through udisks2 and polkit (decision D3), so their own security fixes come from your distro.
