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

## Supported versions

Only the newest release gets fixes. Lin2Win never runs as root itself; privileged steps go
through udisks2 and polkit (decision D3), so their own security fixes come from your distro.
