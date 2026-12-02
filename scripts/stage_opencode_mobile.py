"""Stage the pinned OpenCode 2.4.3 CLI with default Mobile-use discovery."""

import argparse
import json
from pathlib import Path

from deb import inspect, members, sha256, tar_entries

BASE_PACKAGE_SHA256 = "a74eb17926f854bca1b9a48b3460849f2612cd001796b6d6989eb14165524914"
BASE_CLI_SHA256 = "da1c90f3b87ae21a207b809a5008238206211e1a2a114dba6a6e314259015282"
SOURCE_COMMIT = "8d0b5938cf38ba0e8f5957bc45ae925cbfea0d1c"
PREFIX = "var/jb/usr/lib/opencode/cli/"

# This is the insertion point in the pinned Vite bundle's ConfigSkillPlugin.
ANCHOR = (
    b'for(const Ja of qa)Ma(DirectorySource.make({type:"directory",'
    b'path:AbsolutePath$1.make(path__default$1.join(Ja,"skill"))}))'
)
IMPORTS = b"""import { existsSync as mobileUseExists } from "node:fs";
import { fileURLToPath as mobileUseFileURLToPath } from "node:url";
"""
DISCOVERY = b"""
if (process.env.OPENCODE_IOS === "1") {
  const directory = path__default$1.resolve(
    path__default$1.dirname(mobileUseFileURLToPath(import.meta.url)), "../skills/mobile-use");
  if (mobileUseExists(path__default$1.join(directory, "SKILL.md"))) {
    Ma(DirectorySource.make({ type: "directory", path: AbsolutePath$1.make(directory) }));
  }
}
"""


def stage(base_package, output):
    package = base_package.read_bytes()
    if sha256(package) != BASE_PACKAGE_SHA256:
        raise ValueError("expected the pinned OpenCode 2.4.3-1 package")
    control = inspect(package)
    if (control["Package"], control["Version"]) != ("opencode", "2.4.3-1"):
        raise ValueError("unexpected OpenCode package identity")

    files = {}
    for info, name, body in tar_entries(members(package)["data.tar.xz"]):
        if name.startswith(PREFIX) and not info.isdir():
            if not info.isfile():
                raise ValueError(f"expected a regular CLI file: {name}")
            files[name.removeprefix(PREFIX)] = body

    cli = files["opencode.mjs"]
    manifest = json.loads(files["bundle-manifest.json"])
    entry = manifest["bundle"]["opencode_mjs"]
    if (
        sha256(cli) != BASE_CLI_SHA256
        or entry["sha256"] != BASE_CLI_SHA256
        or manifest["variant"] != "node26"
        or cli.count(ANCHOR) != 1
        or not cli.startswith(b"#!")
    ):
        raise ValueError("unexpected CLI bundle identity or discovery insertion point")

    shebang, _, source = cli.partition(b"\n")
    cli = shebang + b"\n" + IMPORTS + source.replace(ANCHOR, DISCOVERY + ANCHOR, 1)
    entry.update(bytes=len(cli), sha256=sha256(cli))
    manifest["mobile_use"] = {
        "source_commit": SOURCE_COMMIT,
        "source_patch": "patches/opencode/0021-ios-bundled-mobile-use.patch",
        "base_package_sha256": BASE_PACKAGE_SHA256,
        "base_cli_sha256": BASE_CLI_SHA256,
    }
    files["opencode.mjs"] = cli
    files["bundle-manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    files["SHA256SUMS"] = "".join(
        f"{sha256(body)}  {name}\n" for name, body in sorted(files.items())
    ).encode()

    output.mkdir(parents=True, exist_ok=False)
    for name, body in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return entry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_package", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.base_package, args.output)))


if __name__ == "__main__":
    main()
