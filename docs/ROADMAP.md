# Roadmap

Ideas, not promises. Each gets a decision entry before it is built.

## Next (0.2)

- **Real-hardware report.** Write current Windows 10 and 11 ISOs (x64 and ARM64) and Fedora,
  Ubuntu, Debian, Rocky and Arch live ISOs to several sticks, on Rocky 10.3, Fedora, Debian and
  Arch, and boot each on a UEFI PC with Secure Boot on. Record results in the README.
- **wimlib tarball pin** beside the git commit pin (D4).
- **A drive's health, before erasing:** warn when a stick reports less space than its label, or
  when a read-back test of the whole stick (not just the image) is wanted, for fake-capacity
  sticks.
- **Flathub submission** once the above is done (D12).

## Later

- **Several sticks at once** for technicians imaging a batch, each verified separately.
- **Microsoft's two-partition layout** (FAT32 boot + NTFS data) as an option where `mkntfs`
  exists (D8).
- **Windows To Go and WinPE media** from Microsoft's ADK images, still without changing them.
- **A "what's on this stick?" view:** read an existing install USB and say what it is, which
  edition, and whether it still matches its ISO's checksum.
- **Signed releases** with a release key on a hardware token, as planned for Pt.

## Never

What D1 rules out: bypassing hardware checks, answer files, edition or key files, re-packing
images, or touching Secure Boot keys.
