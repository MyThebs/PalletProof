# PalletProof 1.0.1 · Test scope

Version 1.0.0 could run on both Linux architectures, but failed the T02 check on its USTAR data archive. Version 1.0.1 uses GNU tar and rejects USTAR/PAX in a dedicated regression test. [Initial run](https://github.com/MyThebs/PalletProof/actions/runs/52717777075).

## Verified locally

- Local Go HTTP checks cover static resources, the health response, the help page, empty HEAD responses, address policy and read-only methods.
- The desktop browser acceptance test constructs synthetic source and backup folders with 51 files on each side. Their union contains 52 relative paths. Before byte checking the expected counts are one missing, one extra, one size mismatch and 49 unverified pairs. After checking, there are three changed pairs and 47 matching pairs. A difference at byte 0 and a difference at byte 1,048,576 cover both sides of the first chunk boundary. The fixture includes an empty file, nested Unicode names and a case-only path difference.
- The same test exercises swapping the roots, search, pagination, report export, saving an inventory and importing it again. Loading the inventory returns the 49 same-size pairs to unverified. Six invalid path or duplicate-list cases must preserve the previous selection.
- The test records network requests. Only the local static page, help and icon are allowed during this run. Both languages are checked for horizontal overflow at seven desktop viewport widths between 320 and 1440 CSS pixels. These are simulated sizes, not physical phone tests.
- The offline packager verifies architecture, paths, permissions, resource integrity and reproducibility. The packaging suite uses a mock service manager for lifecycle checks. The release binary includes the project license and Go dependency notices.

## Pending on TOS 7

Use a dedicated test volume with synthetic documents and isolated LAN access. Confirm that the app ID and port are free. Verify the matching Release checksum before installation. Do not use private data for feedback.

| Check | Expected result |
| --- | --- |
| Install and launch | Correct package and icon. TOS creates the app account. The service runs as that account. |
| Open the app | Web UI loads on the package port. The start page, help and language switch work. |
| Folder comparison | Two roots and one saved list reproduce the checks above. Modified files are never automatically overwritten. |
| Restart and stop | Restart restores access to a new blank session with the example. Stop releases the port. |
| Upgrade and removal | No other application, mount, user content or shared file changes. The service is no longer active after removal. |

TOS 7 AMD64 and ARM64 installation, the official self-test, store acceptance and update behavior are pending. This release does not claim compatibility beyond the tests above.

